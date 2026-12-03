package lime.graphics.render;

#if (lime_cffi && (lime_opengl || lime_opengles) && (cpp || hl) && !macro && !lime_doc_gen)

import lime.graphics.opengl.GL;
import lime.graphics.RenderContext;
import lime.graphics.RenderContextType;
import lime.graphics.render.GLCommand.GLSyncOp;
import lime.ui.Window;
import lime.utils.Log;
import lime._internal.backend.native.NativeCFFI;
import lime._internal.backend.native.NativeOpenGLRenderContext;
import lime._internal.backend.native.NativeWindow;
import sys.thread.Mutex;
import sys.thread.Semaphore;
import sys.thread.Thread;

/**
	A dedicated render thread that owns the window's OpenGL context.

	```
 game thread                                  render thread
 ------------                                  -------------
 update (game logic)
 Stage render -> GLRecorder                    (idle, waiting)
   writes GLCommandBuffer + copies payloads
 submitFrame() ───────────── queue ───────────► replay commands
                                               swap buffers
 update (next frame) ...                       (replaying in parallel)
```

	While the render thread is busy submitting frame N to the driver, the game
	thread is already simulating and recording frame N+1. The GL driver time and
	the `SDL_GL_SwapWindow` wait - with vsync on, up to a full refresh interval -
	move off the game thread entirely.

	## Frame slots

	`SLOT_COUNT` frames may be alive at once (recorded, queued or replaying).
	`beginFrame` blocks when all slots are busy, which is the backpressure: the
	game thread can run at most `SLOT_COUNT - 1` frames ahead of the GPU. Three
	slots keep one frame recording, one replaying and one queued.

	## Synchronous calls

	GL calls that must return a value (`createTexture`, `getUniformLocation`,
	`texImage2D`, ...) round-trip to the render thread (`invokeSync`) and are
	executed between two queued work items, so they observe every command that
	was recorded before them. `readPixels` additionally drains the current frame
	first, because its result depends on pixels the queued commands produce.

	## Failure containment

	Nothing here can silently fall back once the context has moved - if the
	handoff fails the window would stay black - so every failure is logged loudly
	and the preference file (`RenderThreadPreference`) is the escape hatch: turn
	it off and the entire subsystem is never installed, leaving lime's original
	single-threaded path byte-for-byte intact.
**/
@:noDebug
@:access(lime._internal.backend.native.NativeCFFI)
class GLRenderThread
{
	private static inline var SLOT_COUNT:Int = 3;

	/** The (single) render thread serving the primary window. **/
	public static var current(default, null):GLRenderThread;

	/** True between `start()` and `shutdown()`; the recorder checks this cheaply. **/
	public static var active(default, null):Bool;

	// --- diagnostics, read by the game's debug panels (racy by design) ---------
	public static var statReplayMs:Float = 0;
	public static var statSwapMs:Float = 0;
	public static var statAvgReplayMs:Float = 0;
	public static var statQueueDepth:Int = 0;
	public static var statCommands:Int = 0;
	public static var statFramesSubmitted:Int = 0;
	public static var statFramesReplayed:Int = 0;
	public static var statSyncCalls:Int = 0;
	public static var statFlushes:Int = 0;

	// --- immutable wiring ------------------------------------------------------
	private var recorder:GLRecorder;
	private var realGL:NativeOpenGLRenderContext;
	private var replayer:GLReplayer;
	private var windowHandle:Dynamic;

	/** The lime window whose RENDER events this thread serves. **/
	private var window:Window;

	// --- frame slots -----------------------------------------------------------
	private var slots:Array<GLFrame>;
	private var slotBusy:Array<Bool>;
	private var slotCursor:Int = 0;
	private var freeSlots:Semaphore;
	private var currentFrame:GLFrame;

	// --- spare chunks for mid-frame drains -------------------------------------
	private var chunkPool:Array<GLCommandBuffer>;

	// --- work queue ------------------------------------------------------------
	private var queue:Array<Dynamic>;
	private var priority:Array<Dynamic>;
	private var queueLock:Mutex;
	private var work:Semaphore;

	// --- thread state ----------------------------------------------------------
	private var running:Bool = false;
	private var started:Bool = false;
	private var thread:Thread;
	private var startedSemaphore:Semaphore;
	private var threadDone:Semaphore;

	/** The single reusable sync request (the game thread blocks while in flight). **/
	public var request:GLSyncRequest;

	/** Chunk count sealed by the last `prepareFlush` (for READ_PIXELS). **/
	private var pendingFlushChunks:Int = 0;

	// -------------------------------------------------------------------------
	// installation
	// -------------------------------------------------------------------------

	/**
		Installs the recorder as the game thread's GL context. Must run while the
		window is being created, before OpenFL constructs its `Context3D` (which
		caches `context.webgl` forever).
	**/
	public static function install(window:Window, context:RenderContext, handle:Dynamic):Void
	{
		if (current != null) return;
		if (!RenderThreadPreference.enabled) return;
		if (context == null || context.webgl == null) return;

		var realGLDynamic:Dynamic = context.webgl;
		var realGL:NativeOpenGLRenderContext = realGLDynamic;
		if (realGL == null) return;

		var recorder:GLRecorder = new GLRecorder(realGL);

		// The GL properties of RenderContext are read-only from here, hence the
		// dedicated setter (defined inside RenderContext).
		context.__setGLContext(recorder, realGL.type == RenderContextType.OPENGLES && realGL.version >= 3);

		if (GL.context != null)
		{
			GL.__setGLContext(recorder);
		}

		current = new GLRenderThread(recorder, realGL, window, handle);

		// No explicit PosInfos: the default one names this class already.
		Log.info("Render thread installed (recording starts after the context handoff)");
	}

	/**
		True while this thread is (or is about to be) serving the given window,
		i.e. the game thread must *not* call `NativeWindow.render()` /
		`contextFlip()` on it. The first frame that gets here is what starts the
		thread (`beginFrame` -> `start`), so "installed but not started yet"
		counts as true. False after `shutdown()` and for any other window.
	**/
	public static function drives(window:Window):Bool
	{
		var thread:GLRenderThread = current;
		if (thread == null || thread.window != window) return false;

		return !thread.started || thread.running;
	}

	private function new(recorder:GLRecorder, realGL:NativeOpenGLRenderContext, window:Window, handle:Dynamic)
	{
		this.recorder = recorder;
		this.realGL = realGL;
		this.recorder.thread = this;
		this.windowHandle = handle;
		this.window = window;
		this.replayer = new GLReplayer(realGL);

		slots = [];
		slotBusy = [];
		for (i in 0...SLOT_COUNT)
		{
			slots.push(new GLFrame(new GLCommandBuffer()));
			slotBusy.push(false);
		}
		freeSlots = new Semaphore(SLOT_COUNT);
		chunkPool = [];

		queue = [];
		priority = [];
		queueLock = new Mutex();
		work = new Semaphore(0);

		request = new GLSyncRequest();
		startedSemaphore = new Semaphore(0);
		threadDone = new Semaphore(0);
	}

	// -------------------------------------------------------------------------
	// frame loop (called from lime's RENDER event on the game thread)
	// -------------------------------------------------------------------------

	/** Opens the frame the following `onRender` dispatch records into. **/
	public static function beginFrame():Void
	{
		var thread:GLRenderThread = current;
		if (thread == null) return;

		if (!thread.started)
		{
			thread.start();
		}

		thread.beginFrameInternal();
	}

	/**
		Closes the frame. `swap` is true for a presented frame; OpenFL's canceled
		render (`window.onRender.cancel()`) submits without swapping, exactly like
		lime's original path executed the commands but skipped `contextFlip`.
	**/
	public static function submitFrame(swap:Bool):Void
	{
		var thread:GLRenderThread = current;
		if (thread == null) return;

		thread.submitCurrent(swap);
	}

	private function beginFrameInternal():Void
	{
		if (currentFrame == null)
		{
			acquireNewFrame();
		}
		else
		{
			// Commands recorded outside a frame (render-on-demand from a timer or
			// an event handler) continue into this frame instead of being dropped.
			recorder.chunk = currentFrame.chunks[currentFrame.chunks.length - 1];
		}
	}

	private function acquireNewFrame():Void
	{
		freeSlots.acquire();

		var frame:GLFrame = null;

		queueLock.acquire();
		for (i in 0...SLOT_COUNT)
		{
			slotCursor = (slotCursor + 1) % SLOT_COUNT;
			if (!slotBusy[slotCursor])
			{
				frame = slots[slotCursor];
				slotBusy[slotCursor] = true;
				break;
			}
		}
		queueLock.release();

		// Defensive: return spares the render thread should already have returned.
		while (frame.chunks.length > 1)
		{
			var spare:GLCommandBuffer = frame.chunks.pop();
			spare.reset();
			chunkPool.push(spare);
		}

		frame.chunks[0].reset();
		frame.replayedChunks = 0;
		frame.retained = null;
		frame.swap = false;
		frame.commands = 0;

		currentFrame = frame;
		recorder.chunk = frame.chunks[0];
	}

	private function submitCurrent(swap:Bool):Void
	{
		var frame:GLFrame = currentFrame;
		currentFrame = null;
		recorder.chunk = null;

		if (frame == null) return;

		if (frame.chunks.length == 1 && frame.chunks[0].isEmpty())
		{
			// Nothing was recorded (OpenFL kept the display list clean).
			freeSlot(frame);
			return;
		}

		frame.swap = swap;

		var commands:Int = 0;
		for (chunk in frame.chunks)
		{
			commands += chunk.commandCount;
		}
		frame.commands = commands;

		queueLock.acquire();
		queue.push(frame);
		statQueueDepth = queue.length;
		queueLock.release();

		statFramesSubmitted++;
		work.release();
	}

	private function freeSlot(frame:GLFrame):Void
	{
		queueLock.acquire();
		for (i in 0...SLOT_COUNT)
		{
			if (slots[i] == frame)
			{
				slotBusy[i] = false;
				break;
			}
		}
		queueLock.release();

		freeSlots.release();
	}

	// -------------------------------------------------------------------------
	// out-of-frame recording / mid-frame drains (game thread)
	// -------------------------------------------------------------------------

	/** Gives out-of-frame GL calls somewhere to record. Called by `GLRecorder.__begin`. **/
	public function ensureChunk():GLCommandBuffer
	{
		if (currentFrame == null)
		{
			acquireNewFrame();
		}

		var chunk:GLCommandBuffer = currentFrame.chunks[currentFrame.chunks.length - 1];
		recorder.chunk = chunk;
		return chunk;
	}

	/**
		Pins a `GLObject` wrapper until the frame that carries its `DELETE_*_CMD`
		has been replayed. Called by `GLRecorder.__delete` right after the delete
		command is recorded.

		Without the pin the wrapper can be collected as soon as the game drops it
		(e.g. `BitmapData.dispose`), and the GC finalizer queues the GL name for
		`gc_gl_run` - which runs inside every replayed `glClear`, on the render
		thread - so the name could be deleted while 1-3 already-recorded frames
		still bind it: missing or translucent draws. The pin makes the wrapper
		unreachable only after the stream has passed the delete.
	**/
	public function retainUntilReplay(object:Dynamic):Void
	{
		var frame:GLFrame = currentFrame;
		if (frame == null) return;

		if (frame.retained == null) frame.retained = [];
		frame.retained.push(object);
	}

	/**
		Seals everything recorded so far so a `readPixels` can drain it: the
		sealed chunks go to the render thread, recording continues in a fresh
		chunk. Returns the frame, or null when nothing is being recorded.
	**/
	public function prepareFlush():GLFrame
	{
		if (currentFrame == null || recorder.chunk == null) return null;

		var frame:GLFrame = currentFrame;

		// The chunk being recorded is sealed by handing the frame a new one.
		var fresh:GLCommandBuffer = acquireSpareChunk();
		fresh.reset();
		frame.chunks.push(fresh);
		recorder.chunk = fresh;

		pendingFlushChunks = frame.chunks.length - 1;
		statFlushes++;

		return frame;
	}

	private function acquireSpareChunk():GLCommandBuffer
	{
		if (chunkPool.length > 0)
		{
			return chunkPool.pop();
		}

		return new GLCommandBuffer();
	}

	// -------------------------------------------------------------------------
	// synchronous execution (game thread -> render thread -> game thread)
	// -------------------------------------------------------------------------

	/**
		Submits a request and blocks until the render thread has executed it.
		Requests that do not depend on the queued frames (queries, object creation,
		program builds, uploads, VSync) jump ahead of them through the priority
		lane; lifetime changes and readbacks stay behind the frames in FIFO order.
		`READ_PIXELS` additionally replays the sealed chunks of the current frame.
	**/
	public function invokeSync(request:GLSyncRequest):Void
	{
		if (!running)
		{
			// The thread is gone (shutdown); return without results rather than
			// hanging the game thread during teardown.
			return;
		}

		if (request.flushFrame != null)
		{
			request.flushChunkCount = pendingFlushChunks;
		}

		statSyncCalls++;

		queueLock.acquire();
		if (isOrderSensitive(request.op))
		{
			queue.push(request);
		}
		else
		{
			priority.push(request);
		}
		statQueueDepth = queue.length;
		queueLock.release();

		work.release();

		request.done.acquire();
	}

	private static function isOrderSensitive(op:Int):Bool
	{
		// NOTE: deletes are stream commands now (GLCommand.DELETE_*_CMD), pinned
		// by GLFrame.retained; they never reach this switch.
		return switch (op)
		{
			case GLSyncOp.READ_PIXELS, GLSyncOp.GET_BUFFER_SUB_DATA, GLSyncOp.DRAW_BUFFERS,
				GLSyncOp.FRAMEBUFFER_RENDERBUFFER, GLSyncOp.FRAMEBUFFER_TEXTURE_2D, GLSyncOp.RENDERBUFFER_STORAGE:
				true;
			default:
				false;
		}
	}

	/** VSync changes must run where the context is current (the render thread). **/
	public function invokeSetVSync(mode:Int, applicationHandle:Dynamic):Void
	{
		if (!running)
		{
			NativeCFFI.lime_application_set_vsync_mode(applicationHandle, mode);
			return;
		}

		var request:GLSyncRequest = this.request;
		request.reset();
		request.op = GLSyncOp.SET_VSYNC;
		request.i0 = mode;
		request.o0 = applicationHandle;
		invokeSync(request);
	}

	// -------------------------------------------------------------------------
	// lifecycle
	// -------------------------------------------------------------------------

	/**
		Moves the GL context to the render thread. Called on the first frame,
		after OpenFL has built its renderer and compiled its first shaders with
		the context still current on the main thread.
	**/
	private function start():Void
	{
		if (started) return;
		started = true;
		running = true;

		// Release the context here so the render thread can make it current.
		NativeCFFI.lime_window_context_release(windowHandle);
		NativeWindow.__currentContextHandle = null;

		thread = Thread.create(run);

		// Wait until the render thread owns the context.
		startedSemaphore.acquire();

		active = true;
		recorder.recording = true;
	}

	/** Stops the thread and waits (bounded) for it to finish its current frame. **/
	public static function shutdown():Void
	{
		var thread:GLRenderThread = current;
		if (thread == null) return;
		if (!thread.started)
		{
			current = null;
			return;
		}

		thread.running = false;
		active = false;
		thread.recorder.recording = false;

		// Wake the render thread so it sees `running == false` and exits.
		thread.work.release();

		// Bounded wait; on timeout the process is exiting anyway.
		if (thread.threadDone.tryAcquire(2.0))
		{
			current = null;
		}

		Log.info("Render thread stopped");
	}

	/** Called before a window (and with it the GL context) is destroyed. **/
	public static function beforeWindowClose(handle:Dynamic):Void
	{
		var thread:GLRenderThread = current;
		if (thread == null) return;
		if (thread.windowHandle != handle) return;

		shutdown();
	}

	// -------------------------------------------------------------------------
	// render thread
	// -------------------------------------------------------------------------

	private function run():Void
	{
		try
		{
			NativeCFFI.lime_window_context_make_current(windowHandle);
		}
		catch (e:Dynamic)
		{
			Log.error("Render thread could not make the GL context current: " + Std.string(e));
		}

		startedSemaphore.release();

		while (running)
		{
			work.acquire();

			if (!running) break;

			var item:Dynamic = pop();

			if (item == null) continue;

			// A dummy allocation per work item gives the hxcpp collector a safe
			// point on this thread, so a stop-the-world collect on the game
			// thread cannot wait a whole frame for us.
			var gcTick:Array<Int> = [0];

			if (Std.isOfType(item, GLFrame))
			{
				replaySubmittedFrame(item);
			}
			else if (Std.isOfType(item, GLSyncRequest))
			{
				executeRequest(item);
			}
		}

		// Make the context non-current on this thread so destroying the window
		// from the main thread is well-defined.
		try
		{
			NativeCFFI.lime_window_context_release(windowHandle);
		}
		catch (e:Dynamic) {}

		threadDone.release();
	}

	private function pop():Dynamic
	{
		queueLock.acquire();
		var item:Dynamic = priority.length > 0 ? priority.shift() : (queue.length > 0 ? queue.shift() : null);
		statQueueDepth = queue.length;
		queueLock.release();
		return item;
	}

	private function replaySubmittedFrame(frame:GLFrame):Void
	{
		var time0:Float = Sys.time();

		var from:Int = frame.replayedChunks;
		var to:Int = frame.chunks.length;

		var commands:Int = 0;
		for (i in from...to)
		{
			commands += replayer.replay(frame.chunks[i]);
		}
		frame.replayedChunks = to;

		// Every DELETE_*_CMD in this frame has now run; the pinned wrappers can
		// be collected safely (their GL names are gone and the stream has passed
		// every reference).
		frame.retained = null;

		var time1:Float = Sys.time();

		if (frame.swap)
		{
			try
			{
				NativeCFFI.lime_window_context_flip(windowHandle);
			}
			catch (e:Dynamic)
			{
				Log.error("Render thread swap failed: " + Std.string(e));
			}
		}

		var time2:Float = Sys.time();

		frame.replayMs = (time1 - time0) * 1000.0;
		frame.swapMs = (time2 - time1) * 1000.0;

		statReplayMs = frame.replayMs;
		statSwapMs = frame.swapMs;
		statAvgReplayMs = statAvgReplayMs == 0 ? frame.replayMs : (statAvgReplayMs * 0.9 + frame.replayMs * 0.1);
		statCommands = frame.commands;
		statFramesReplayed++;

		// Return borrowed chunks, then the slot itself.
		while (frame.chunks.length > 1)
		{
			var spare:GLCommandBuffer = frame.chunks.pop();
			spare.reset();
			chunkPool.push(spare);
		}

		freeSlot(frame);
	}

	private function executeRequest(request:GLSyncRequest):Void
	{
		if (request.flushFrame != null)
		{
			var frame:GLFrame = request.flushFrame;
			var from:Int = frame.replayedChunks;
			var to:Int = request.flushChunkCount;

			for (i in from...to)
			{
				replayer.replay(frame.chunks[i]);
			}
			frame.replayedChunks = to;

			request.flushFrame = null;
		}

		try
		{
			replayer.executeSync(request);
		}
		catch (e:Dynamic)
		{
			Log.error("Render thread sync call failed: " + Std.string(e));
		}

		request.done.release();
	}
}

#end
