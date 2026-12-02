package lime.graphics.vulkan;

#if (cpp || neko || (haxe4 && hl))
#if haxe4
import sys.thread.Deque;
import sys.thread.Thread;
#if (cpp || hl)
import sys.thread.Semaphore;
#end
#elseif cpp
import cpp.vm.Deque;
import cpp.vm.Thread;
#elseif neko
import neko.vm.Deque;
import neko.vm.Thread;
#end
#end

/**
	Records several command buffers in parallel, then gathers them into one
	primary buffer for submission.

	Vulkan allows recording from several threads only when each thread owns its
	own command pool. This class enforces that: one pool and one command buffer
	per worker, created up front on the calling thread. The native CFFI layer
	serializes queue submission and protects its shared caches, so the only
	external contract left is: **do not use a worker's command buffer from
	another worker**.

	For render-pass work the workers record secondary buffers with proper
	`VkCommandBufferInheritanceInfo`; call `gather()` from the primary buffer
	while its render pass is open. Outside a render pass, construct with
	`level = VK.COMMAND_BUFFER_LEVEL_PRIMARY` and submit the buffers yourself
	(e.g. via `VKQueue.submit2Ex()`).
**/
class VKThreadedRecorder
{
	public var commandBuffers(default, null):Array<VKCommandBuffer>;
	public var device(default, null):VKDevice;
	public var level(default, null):Int;
	public var pools(default, null):Array<VKCommandPool>;
	public var workerCount(default, null):Int;

	private var __framebuffer:VKFramebuffer;
	private var __renderPass:VKRenderPass;
	private var __subpass:Int;
	private var __usageFlags:Int;

	#if (haxe4 && (cpp || hl))
	private var __work:Array<Semaphore>;
	private var __done:Semaphore;
	private var __stopped:Semaphore;
	private var __threads:Array<Thread>;
	private var __assign:Array<Int->VKCommandBuffer->Void>;
	private var __ok:Array<Bool>;
	private var __stopping:Bool;
	#end

	public function new(device:VKDevice, queueFamily:VKQueueFamilyInfo, workerCount:Int,
			level:Int = VK.COMMAND_BUFFER_LEVEL_SECONDARY, renderPass:VKRenderPass = null, framebuffer:VKFramebuffer = null,
			subpass:Int = 0, usageFlags:Int = VK.COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT)
	{
		this.device = device;
		this.level = level;
		this.workerCount = workerCount < 1 ? 1 : workerCount;
		this.__renderPass = renderPass;
		this.__framebuffer = framebuffer;
		this.__subpass = subpass;
		this.__usageFlags = usageFlags;

		pools = [];
		commandBuffers = [];

		var flags = VK.COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT | VK.COMMAND_POOL_CREATE_TRANSIENT_BIT;
		for (i in 0...this.workerCount)
		{
			var pool = device.createCommandPool(queueFamily, flags);
			if (pool == null) break;
			var buffer = pool.allocateCommandBuffer(level);
			if (buffer == null)
			{
				pool.dispose();
				break;
			}
			pools.push(pool);
			commandBuffers.push(buffer);
		}

		#if (haxe4 && (cpp || hl))
		__startWorkers();
		#end
	}

	/**
		Updates the render-pass inheritance used by secondary workers. Call this
		each frame after acquiring the swapchain image: the framebuffer changes
		per image, and `beginSecondary()` must see the current one.
	**/
	public function configure(renderPass:VKRenderPass, framebuffer:VKFramebuffer, subpass:Int = 0):Void
	{
		__renderPass = renderPass;
		__framebuffer = framebuffer;
		__subpass = subpass;
	}

	/**
		True when every worker owns a usable pool and command buffer.
	**/
	public inline function isValid():Bool
	{
		return device != null && device.isValid() && pools.length == workerCount && commandBuffers.length == workerCount;
	}

	#if (haxe4 && (cpp || hl))
	private function __startWorkers():Void
	{
		if (commandBuffers.length == 0) return;
		__work = [];
		__threads = [];
		__assign = [];
		__ok = [];
		__done = new Semaphore(0);
		__stopped = new Semaphore(0);
		__stopping = false;

		for (i in 0...commandBuffers.length)
		{
			__work.push(new Semaphore(0));
			__assign.push(null);
			__ok.push(false);
			__threads.push(Thread.create(__workerMain.bind(i)));
		}
	}

	private function __workerMain(index:Int):Void
	{
		while (true)
		{
			__work[index].acquire();
			if (__stopping) break;

			var ok = false;
			try
			{
				var cb = commandBuffers[index];
				if (level == VK.COMMAND_BUFFER_LEVEL_SECONDARY)
				{
					var secondaryFlags = __renderPass != null
						? VK.COMMAND_BUFFER_USAGE_RENDER_PASS_CONTINUE_BIT : __usageFlags;
					ok = cb.beginSecondary(secondaryFlags, __renderPass, __framebuffer, __subpass);
				}
				else
				{
					ok = cb.begin(__usageFlags);
				}
				if (ok)
				{
					__assign[index](index, cb);
					ok = cb.end();
				}
			}
			catch (e:Dynamic)
			{
				ok = false;
			}

			__ok[index] = ok;
			__done.release();
		}
		__stopped.release();
	}

	private function __stopWorkers():Void
	{
		if (__threads == null) return;
		__stopping = true;
		for (semaphore in __work) semaphore.release();
		for (i in 0...__threads.length) __stopped.acquire();
		__threads = null;
		__work = null;
		__assign = null;
		__ok = null;
	}
	#end

	/**
		Records one command buffer per worker, in parallel on native targets.
		Returns only after every worker has finished (successfully or not).

		The callback receives the worker index and that worker's command buffer,
		already begun. It must not end the buffer and must not touch another
		worker's buffer.
	**/
	public function record(assign:Int->VKCommandBuffer->Void):Bool
	{
		if (!isValid() || assign == null) return false;

		#if (cpp || neko || (haxe4 && hl))
		#if (haxe4 && (cpp || hl))
		if (__threads != null)
		{
			for (i in 0...workerCount)
			{
				__assign[i] = assign;
				__ok[i] = false;
				__work[i].release();
			}

			var allOk = true;
			for (i in 0...workerCount)
			{
				__done.acquire();
				if (!__ok[i]) allOk = false;
			}
			for (i in 0...workerCount) __assign[i] = null;
			return allOk;
		}
		#end

		var done = new Deque<Dynamic>();
		var threads = [];
		for (i in 0...workerCount)
		{
			var index = i;
			var cb = commandBuffers[i];
			threads.push(Thread.create(function()
			{
				var ok = false;
				try
				{
					if (level == VK.COMMAND_BUFFER_LEVEL_SECONDARY)
					{
						var secondaryFlags = __renderPass != null
							? VK.COMMAND_BUFFER_USAGE_RENDER_PASS_CONTINUE_BIT : __usageFlags;
						ok = cb.beginSecondary(secondaryFlags, __renderPass, __framebuffer, __subpass);
					}
					else
					{
						ok = cb.begin(__usageFlags);
					}
					if (ok)
					{
						assign(index, cb);
						ok = cb.end();
					}
				}
				catch (e:Dynamic)
				{
					ok = false;
				}
				done.add(ok);
			}));
		}

		var allOk = true;
		for (i in 0...workerCount)
		{
			if (done.pop(true) != true) allOk = false;
		}
		return allOk;
		#else
		// Targets without native threads: record sequentially on the calling thread.
		for (i in 0...workerCount)
		{
			var cb = commandBuffers[i];
			var secondaryFlags = __renderPass != null ? VK.COMMAND_BUFFER_USAGE_RENDER_PASS_CONTINUE_BIT : __usageFlags;
			var ok = level == VK.COMMAND_BUFFER_LEVEL_SECONDARY
				? cb.beginSecondary(secondaryFlags, __renderPass, __framebuffer, __subpass)
				: cb.begin(__usageFlags);
			if (!ok) return false;
			assign(i, cb);
			if (!cb.end()) return false;
		}
		return true;
		#end
	}

	/**
		Executes every worker's buffer into `primary`. Call while the primary's
		render pass is open when recording secondary buffers.
	**/
	public inline function gather(primary:VKCommandBuffer):Bool
	{
		if (!isValid() || primary == null || !primary.isValid()) return false;
		return primary.executeCommands(commandBuffers);
	}

	/**
		Resets all pools so the same buffers can be recorded again next frame.
		Only call after the previous submission's fence has signaled.
	**/
	public function reset():Bool
	{
		if (!isValid()) return false;
		for (pool in pools)
		{
			if (!pool.reset()) return false;
		}
		return true;
	}

	public function dispose():Void
	{
		#if (haxe4 && (cpp || hl))
		__stopWorkers();
		#end

		for (buffer in commandBuffers)
		{
			if (buffer != null) buffer.dispose();
		}
		for (pool in pools)
		{
			if (pool != null) pool.dispose();
		}
		commandBuffers = [];
		pools = [];
	}
}
