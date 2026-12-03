package lime.graphics.render;

#if (lime_cffi && (lime_opengl || lime_opengles) && (cpp || hl) && !macro && !lime_doc_gen)

/**
	One frame slot: the ordered list of recorded command buffers plus the
	bookkeeping the two threads need to share it.

	A frame normally has exactly one chunk (`chunks[0]`, the slot's own buffer,
	so a slot never allocates in steady state). `readPixels` drains the pipeline
	mid-frame: the already-recorded chunks are handed to the render thread, and
	recording continues in a **fresh** chunk borrowed from the pool, which is why
	`chunks` is a list and each chunk tracks its own length.

	Ownership: the game thread fills the frame; the render thread replays
	`chunks[replayedChunks ...]`. `replayedChunks` is only ever advanced by the
	render thread, and only while the game thread is blocked (sync drain) or
	after submit, so no locking is needed on the chunk list itself.
**/
@:noDebug
class GLFrame
{
	public var chunks:Array<GLCommandBuffer>;

	/** Number of chunks the render thread has already replayed. **/
	public var replayedChunks:Int;

	/**
		`GLObject` wrappers whose delete commands are queued in this frame. The
		pin keeps the wrapper reachable until the render thread has replayed the
		frame, so the Haxe GC finalizer (`gc_gl_object` -> `gc_gl_run`, executed
		inside every replayed `glClear`) cannot delete the GL name while earlier
		queued frames still reference it. Released by the render thread.
	**/
	public var retained:Array<Dynamic>;

	/** True when this submission ends with a swap (a real presented frame). **/
	public var swap:Bool;

	/** Total draw-state commands in the frame (diagnostics). **/
	public var commands:Int;

	/** Milliseconds the render thread spent replaying / swapping (diagnostics). **/
	public var replayMs:Float;
	public var swapMs:Float;

	public function new(slotBuffer:GLCommandBuffer)
	{
		chunks = [slotBuffer];
		replayedChunks = 0;
		retained = null;
		swap = false;
		commands = 0;
		replayMs = 0;
		swapMs = 0;
	}
}

#end
