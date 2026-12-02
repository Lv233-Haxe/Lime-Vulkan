package lime.graphics.vulkan;

#if (lime_cffi && lime_vulkan && (cpp || hl) && !macro && !lime_doc_gen)

import haxe.Int64;
import lime.graphics.render.RenderThreadPreference;
import sys.thread.Mutex;
import sys.thread.Semaphore;
import sys.thread.Thread;

/**
	Owns swapchain acquisition, queue submission and presentation for a Vulkan
	renderer. The game thread records into per-frame command buffers while this
	thread keeps up to three frames in flight.
**/
@:noCompletion
@:access(lime.graphics.vulkan.VKRenderer)
class VKRenderThread
{
	public static inline var SLOT_COUNT:Int = 3;

	private static inline var FREE:Int = 0;
	private static inline var ACQUIRING:Int = 1;
	private static inline var READY:Int = 2;
	private static inline var RECORDING:Int = 3;
	private static inline var QUEUED:Int = 4;
	private static inline var IN_FLIGHT:Int = 5;

	public static var current(default, null):VKRenderThread;
	public static var active(default, null):Bool;

	public static var statSubmitMs:Float = 0;
	public static var statPresentMs:Float = 0;
	public static var statAvgSubmitMs:Float = 0;
	public static var statAvgPresentMs:Float = 0;
	public static var statAcquireMs:Float = 0;
	public static var statQueueDepth:Int = 0;
	public static var statFramesSubmitted:Int = 0;
	public static var statFramesPresented:Int = 0;
	public static var statFramesRecycled:Int = 0;
	public static var statFramesInFlight:Int = 0;

	private var renderer:VKRenderer;
	private var slots:Array<VKRenderFrame>;
	private var retiredAcquireSemaphores:Array<VKSemaphore>;
	private var queue:Array<Dynamic>;
	private var queueLock:Mutex;
	private var swapchainOutOfDate:Bool;
	private var disposed:Bool;
	private var work:Semaphore;
	private var ready:Semaphore;
	private var thread:Thread;
	private var threadDone:Semaphore;
	private var startedSemaphore:Semaphore;
	private var running:Bool;
	private var started:Bool;
	private var failed:Bool;

	private function new(renderer:VKRenderer)
	{
		this.renderer = renderer;
		slots = [];
		retiredAcquireSemaphores = [];
		queue = [];
		queueLock = new Mutex();
		work = new Semaphore(0);
		ready = new Semaphore(0);
		threadDone = new Semaphore(0);
		startedSemaphore = new Semaphore(0);
		running = false;
		started = false;
		failed = false;
		swapchainOutOfDate = false;
		disposed = false;

		for (i in 0...SLOT_COUNT)
		{
			var pool = renderer.__device.createCommandPool(renderer.__queueFamily,
				VK.COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT | VK.COMMAND_POOL_CREATE_TRANSIENT_BIT);
			if (pool == null)
			{
				disposeResources();
				return;
			}

			var commandBuffer = pool.allocateCommandBuffer();
			var fence = renderer.__device.createFence(false);
			var acquireSemaphore = renderer.__device.createSemaphore();
			if (commandBuffer == null || fence == null || acquireSemaphore == null)
			{
				if (commandBuffer != null) commandBuffer.dispose();
				if (fence != null) fence.dispose();
				if (acquireSemaphore != null) acquireSemaphore.dispose();
				pool.dispose();
				disposeResources();
				return;
			}

			slots.push(new VKRenderFrame(pool, commandBuffer, fence, acquireSemaphore));
		}
	}

	public static function install(renderer:VKRenderer):Bool
	{
		if (renderer == null || renderer.__device == null || renderer.__swapchain == null) return false;
		if (current != null) return current.renderer == renderer;
		if (!RenderThreadPreference.enabled) return false;

		var instance = new VKRenderThread(renderer);
		if (instance.slots.length != SLOT_COUNT) return false;

		current = instance;
		instance.start();
		if (instance.failed)
		{
			instance.shutdown();
			instance.disposeResources();
			if (current == instance) current = null;
			return false;
		}

		active = true;
		trace("[VKRenderThread] installed (" + SLOT_COUNT + " frame slots)");
		return true;
	}

	public inline function isRunning():Bool
	{
		return running && !failed;
	}

	public inline function hasFailed():Bool
	{
		return failed;
	}

	private function start():Void
	{
		if (started) return;
		started = true;
		running = true;
		thread = Thread.create(run);
		startedSemaphore.acquire();
	}

	public function acquireFrame():VKRenderFrame
	{
		if (!running || failed) return null;

		while (running && !failed)
		{
			if (ready.tryAcquire(0.05))
			{
				queueLock.acquire();
				var frame:VKRenderFrame = null;
				for (slot in slots)
				{
					if (slot.state == READY)
					{
						frame = slot;
						slot.state = RECORDING;
						break;
					}
				}
				var outOfDate = swapchainOutOfDate;
				queueLock.release();

				if (frame != null) return frame;
				if (outOfDate) return null;
				continue;
			}

			queueLock.acquire();
			var outOfDate = swapchainOutOfDate;
			queueLock.release();
			if (outOfDate) return null;
		}

		return null;
	}

	public function cancelFrame(frame:VKRenderFrame):Void
	{
		if (frame == null) return;

		queueLock.acquire();
		if (frame.state != RECORDING)
		{
			queueLock.release();
			return;
		}
		frame.pool.reset();
		if (frame.threadedRecorder != null) frame.threadedRecorder.reset();
		frame.fence.reset();
		frame.imageIndex = -1;
		frame.state = FREE;
		replaceAcquireSemaphore(frame);
		queueLock.release();
	}

	private function replaceAcquireSemaphore(frame:VKRenderFrame):Void
	{
		if (frame.acquireSemaphore != null) retiredAcquireSemaphores.push(frame.acquireSemaphore);
		frame.acquireSemaphore = renderer.__device.createSemaphore();
	}

	public function submitFrame(frame:VKRenderFrame):Bool
	{
		if (frame == null) return false;

		queueLock.acquire();
		if (!running || failed || frame.state != RECORDING)
		{
			queueLock.release();
			return false;
		}

		frame.state = QUEUED;
		queue.push(frame);
		statFramesSubmitted++;
		statQueueDepth = queue.length;
		queueLock.release();
		work.release();
		return true;
	}

	public function submitExternal(commandBuffer:VKCommandBuffer, waitSemaphore:VKSemaphore = null, signalSemaphore:VKSemaphore = null,
			fence:VKFence = null, waitStageMask:Int = VK.PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT):VKRenderSubmission
	{
		var job = new VKRenderSubmission(commandBuffer, waitSemaphore, signalSemaphore, fence, waitStageMask);
		queueLock.acquire();
		if (!running || failed || commandBuffer == null)
		{
			queueLock.release();
			job.complete(false);
			return job;
		}

		queue.push(job);
		statQueueDepth = queue.length;
		queueLock.release();
		work.release();
		return job;
	}

	public function markSwapchainOutOfDate():Void
	{
		queueLock.acquire();
		swapchainOutOfDate = true;
		queueLock.release();
		ready.release();
	}

	public function consumeSwapchainOutOfDate():Bool
	{
		queueLock.acquire();
		var value = swapchainOutOfDate;
		swapchainOutOfDate = false;
		queueLock.release();
		return value;
	}

	public function shutdown():Void
	{
		if (!started)
		{
			running = false;
			if (current == this) current = null;
			active = false;
			return;
		}

		queueLock.acquire();
		running = false;
		queueLock.release();
		for (i in 0...SLOT_COUNT) ready.release();
		work.release();
		threadDone.acquire();
		if (current == this) current = null;
		active = false;
	}

	public function disposeResources():Void
	{
		if (disposed) return;
		disposed = true;

		for (frame in slots)
		{
			if (frame == null) continue;
			if (frame.threadedRecorder != null)
			{
				frame.threadedRecorder.dispose();
				frame.threadedRecorder = null;
				frame.threadedWorkers = 0;
			}
			if (frame.commandBuffer != null) frame.commandBuffer.dispose();
			if (frame.pool != null) frame.pool.dispose();
			if (frame.fence != null) frame.fence.dispose();
			if (frame.acquireSemaphore != null) frame.acquireSemaphore.dispose();
		}
		for (semaphore in retiredAcquireSemaphores)
		{
			if (semaphore != null) semaphore.dispose();
		}
		retiredAcquireSemaphores = [];
		slots = [];
		queue = [];
	}

	private function run():Void
	{
		startedSemaphore.release();

		try
		{
			while (running || hasQueuedWork())
			{
				processQueue();
				recycleFrames();

				var acquired = running && !hasReadyFrame() && acquireFreeFrame();

				// Timed wait doubles as the fence-poll interval when the queue is idle.
				while (work.tryAcquire(0)) {}
				if (running && !hasQueuedWork() && !acquired) work.tryAcquire(0.001);
			}
		}
		catch (e:Dynamic)
		{
			failed = true;
			running = false;
			active = false;
			queueLock.acquire();
			for (job in queue)
			{
				if (Std.isOfType(job, VKRenderSubmission)) (cast job:VKRenderSubmission).complete(false);
			}
			queue = [];
			statQueueDepth = 0;
			queueLock.release();
			for (i in 0...SLOT_COUNT) ready.release();
			trace("[VKRenderThread] stopped after error: " + Std.string(e));
		}

		threadDone.release();
	}

	private function processQueue():Void
	{
		while (true)
		{
			queueLock.acquire();
			var job:Dynamic = queue.length > 0 ? queue.shift() : null;
			statQueueDepth = queue.length;
			queueLock.release();
			if (job == null) break;

			if (Std.isOfType(job, VKRenderSubmission))
			{
				var submission:VKRenderSubmission = cast job;
				var submitted = false;
				try
				{
					submitted = renderer.__queue.submitSynced(submission.commandBuffer, submission.waitSemaphore,
						submission.signalSemaphore, submission.fence, submission.waitStageMask);
				}
				catch (e:Dynamic)
				{
					trace("[VKRenderThread] external submit threw: " + Std.string(e));
				}
				submission.complete(submitted);
				if (!submitted) trace("[VKRenderThread] external submit failed (" + VK.getLastError() + ")");
				continue;
			}

			var frame:VKRenderFrame = cast job;
			var submit0 = haxe.Timer.stamp();
			var signalSemaphore = renderer.__renderFinishedByImage != null
				&& frame.imageIndex >= 0 && frame.imageIndex < renderer.__renderFinishedByImage.length
					? renderer.__renderFinishedByImage[frame.imageIndex] : renderer.__renderFinished;
			var submitted = renderer.__queue.submitSynced(frame.commandBuffer, frame.acquireSemaphore, signalSemaphore, frame.fence);
			var submit1 = haxe.Timer.stamp();
			statSubmitMs = (submit1 - submit0) * 1000.0;
			statAvgSubmitMs = statAvgSubmitMs == 0 ? statSubmitMs : statAvgSubmitMs * 0.9 + statSubmitMs * 0.1;

			if (!submitted)
			{
				queueLock.acquire();
				frame.pool.reset();
				if (frame.threadedRecorder != null) frame.threadedRecorder.reset();
				frame.fence.reset();
				frame.imageIndex = -1;
				frame.state = FREE;
				replaceAcquireSemaphore(frame);
				queueLock.release();
				trace("[VKRenderThread] submit failed (" + VK.getLastError() + ")");
				continue;
			}

			frame.state = IN_FLIGHT;
			var present0 = haxe.Timer.stamp();
			var presentResult = renderer.__queue.present(renderer.__swapchain, frame.imageIndex, signalSemaphore);
			var present1 = haxe.Timer.stamp();
			statPresentMs = (present1 - present0) * 1000.0;
			statAvgPresentMs = statAvgPresentMs == 0 ? statPresentMs : statAvgPresentMs * 0.9 + statPresentMs * 0.1;
			statFramesPresented++;

			if (presentResult == VK.ERROR_OUT_OF_DATE_KHR || presentResult == VK.SUBOPTIMAL_KHR)
			{
				markSwapchainOutOfDate();
			}
		}
	}

	private function recycleFrames():Void
	{
		var inFlight = 0;
		for (frame in slots)
		{
			if (frame.state != IN_FLIGHT) continue;
			inFlight++;

			if (frame.fence.getStatus() != VK.SUCCESS) continue;

			frame.pool.reset();
			if (frame.threadedRecorder != null) frame.threadedRecorder.reset();
			frame.fence.reset();
			frame.state = FREE;
			frame.imageIndex = -1;
			statFramesRecycled++;
		}
		statFramesInFlight = inFlight;
	}

	private function hasQueuedWork():Bool
	{
		queueLock.acquire();
		var found = queue.length > 0;
		queueLock.release();
		return found;
	}

	private function hasReadyFrame():Bool
	{
		queueLock.acquire();
		var found = false;
		for (frame in slots)
		{
			if (frame.state == READY)
			{
				found = true;
				break;
			}
		}
		queueLock.release();
		return found;
	}

	private function acquireFreeFrame():Bool
	{
		var frame:VKRenderFrame = null;
		queueLock.acquire();
		for (slot in slots)
		{
			if (slot.state == FREE)
			{
				frame = slot;
				slot.state = ACQUIRING;
				break;
			}
		}
		queueLock.release();
		if (frame == null) return false;

		var acquire0 = haxe.Timer.stamp();
		var acquired = renderer.__swapchain.acquireNextImage(frame.acquireSemaphore, null, Int64.make(0, 2000000));
		var acquire1 = haxe.Timer.stamp();
		statAcquireMs = (acquire1 - acquire0) * 1000.0;

		if (acquired == null)
		{
			frame.state = FREE;
			return false;
		}

		if (acquired.result == VK.SUCCESS || acquired.result == VK.SUBOPTIMAL_KHR)
		{
			if (acquired.imageIndex < 0 || acquired.imageIndex >= renderer.__framebuffers.length)
			{
				queueLock.acquire();
				frame.state = FREE;
				replaceAcquireSemaphore(frame);
				queueLock.release();
				return false;
			}

			frame.imageIndex = acquired.imageIndex;
			frame.state = READY;
			if (acquired.result == VK.SUBOPTIMAL_KHR) markSwapchainOutOfDate();
			ready.release();
			return true;
		}

		frame.state = FREE;
		if (acquired.result == VK.ERROR_OUT_OF_DATE_KHR || acquired.result == VK.ERROR_SURFACE_LOST_KHR) markSwapchainOutOfDate();
		return false;
	}
}

#end
