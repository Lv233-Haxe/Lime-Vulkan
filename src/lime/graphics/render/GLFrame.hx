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
		swap = false;
		commands = 0;
		replayMs = 0;
		swapMs = 0;
	}
}

#end
