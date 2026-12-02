package lime.graphics.vulkan;

#if (lime_cffi && lime_vulkan && (cpp || hl) && !macro && !lime_doc_gen)

import sys.thread.Semaphore;

@:noCompletion
class VKRenderSubmission
{
	public var commandBuffer(default, null):VKCommandBuffer;
	public var waitSemaphore(default, null):VKSemaphore;
	public var signalSemaphore(default, null):VKSemaphore;
	public var fence(default, null):VKFence;
	public var waitStageMask(default, null):Int;
	public var submitted(default, null):Bool;

	private var done:Semaphore;
	private var awaited:Bool = false;

	public function new(commandBuffer:VKCommandBuffer, waitSemaphore:VKSemaphore = null, signalSemaphore:VKSemaphore = null,
			fence:VKFence = null, waitStageMask:Int = VK.PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT)
	{
		this.commandBuffer = commandBuffer;
		this.waitSemaphore = waitSemaphore;
		this.signalSemaphore = signalSemaphore;
		this.fence = fence;
		this.waitStageMask = waitStageMask;
		done = new Semaphore(0);
	}

	public function waitSubmitted():Bool
	{
		if (!awaited)
		{
			done.acquire();
			awaited = true;
		}
		return submitted;
	}

	public function pollSubmitted():Int
	{
		if (awaited) return submitted ? 1 : 0;
		if (done.tryAcquire())
		{
			awaited = true;
			return submitted ? 1 : 0;
		}
		return -1;
	}

	public function complete(submitted:Bool):Void
	{
		this.submitted = submitted;
		done.release();
	}
}

#end
