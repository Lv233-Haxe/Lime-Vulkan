package lime.graphics.vulkan;

#if (lime_cffi && lime_vulkan && (cpp || hl) && !macro && !lime_doc_gen)

@:noCompletion
class VKRenderFrame
{
	public var pool(default, null):VKCommandPool;
	public var commandBuffer(default, null):VKCommandBuffer;
	public var fence(default, null):VKFence;
	public var acquireSemaphore:VKSemaphore;
	public var imageIndex:Int = -1;
	public var state:Int = 0;
	public var threadedRecorder:VKThreadedRecorder;
	public var threadedWorkers:Int = 0;

	public function new(pool:VKCommandPool, commandBuffer:VKCommandBuffer, fence:VKFence, acquireSemaphore:VKSemaphore)
	{
		this.pool = pool;
		this.commandBuffer = commandBuffer;
		this.fence = fence;
		this.acquireSemaphore = acquireSemaphore;
	}
}

#end
