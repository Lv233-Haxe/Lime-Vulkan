package lime.graphics.render;

#if (lime_cffi && (lime_opengl || lime_opengles) && (cpp || hl) && !macro && !lime_doc_gen)

import sys.thread.Semaphore;
import lime.utils.DataPointer;

/**
	One synchronous request to the render thread.

	Exactly one request object exists per `GLRenderThread` (the game thread
	blocks while it is in flight, so requests never overlap). The recorder fills
	it, `GLRenderThread.invokeSync` submits and waits on `done`, and the caller
	reads the `result*` fields afterwards.

	The `bind*` fields restore the bindings that GL functions like
	`texImage2D` / `framebufferTexture2D` implicitly operate on. The recorder
	fills them from its shadow state so the request stays correct even while the
	corresponding `bindTexture` / `bindFramebuffer` command is still queued for
	replay. `-1` means "leave the binding alone".

	`flushFrame` is set only by `readPixels`: the render thread must replay
	everything recorded so far before executing the request, because the result
	depends on pixels the queued commands produce.
**/
@:noDebug
class GLSyncRequest
{
	public var op:Int;

	// raw arguments
	public var i0:Int;
	public var i1:Int;
	public var i2:Int;
	public var i3:Int;
	public var i4:Int;
	public var i5:Int;
	public var i6:Int;
	public var i7:Int;
	public var f0:Float;
	public var s0:String;
	public var p0:DataPointer;
	public var p1:DataPointer;
	public var arr0:Array<Int>;
	public var o0:Dynamic;

	// shadow state to apply before running (target = -1 means skip)
	public var activeTexture:Int;
	public var bindTextureTarget:Int;
	public var bindTextureId:Int;
	public var bindFramebufferTarget:Int;
	public var bindFramebufferId:Int;
	public var bindRenderbufferTarget:Int;
	public var bindRenderbufferId:Int;
	// getBufferParameter / getBufferSubData act on the buffer bound to their
	// target on the recording thread, not on whatever is bound on the replayer.
	public var bindBufferTarget:Int;
	public var bindBufferId:Int;
	public var unpackAlignment:Int;
	public var packAlignment:Int;

	// results
	public var resultI:Int;
	public var resultF:Float;
	public var resultS:String;
	public var resultV:Dynamic;
	public var resultO:Dynamic;

	/** Set for readback: replay `flushFrame` before executing this request. **/
	public var flushFrame:GLFrame;

	/** How many chunks of `flushFrame` are sealed (the rest is still recording). **/
	public var flushChunkCount:Int;

	/** Signalled by the render thread when the request has been executed. **/
	public var done:Semaphore;

	public function new()
	{
		done = new Semaphore(0);
		reset();
	}

	public function reset():Void
	{
		op = 0;

		i0 = 0;
		i1 = 0;
		i2 = 0;
		i3 = 0;
		i4 = 0;
		i5 = 0;
		i6 = 0;
		i7 = 0;
		f0 = 0;
		s0 = null;
		p0 = DataPointer.fromAddress(0);
		p1 = DataPointer.fromAddress(0);
		arr0 = null;
		o0 = null;

		activeTexture = -1;
		bindTextureTarget = -1;
		bindTextureId = 0;
		bindFramebufferTarget = -1;
		bindFramebufferId = 0;
		bindRenderbufferTarget = -1;
		bindRenderbufferId = 0;
		bindBufferTarget = -1;
		bindBufferId = 0;
		unpackAlignment = -1;
		packAlignment = -1;

		resultI = 0;
		resultF = 0;
		resultS = null;
		resultV = null;
		resultO = null;

		flushFrame = null;
		flushChunkCount = 0;
	}
}

#end
