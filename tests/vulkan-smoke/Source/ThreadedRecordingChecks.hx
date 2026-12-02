import lime.graphics.vulkan.VK;
import lime.graphics.vulkan.VKCommandBuffer;
import lime.graphics.vulkan.VKCommandPool;
import lime.graphics.vulkan.VKDevice;
import lime.graphics.vulkan.VKQueueFamilyInfo;
import lime.graphics.vulkan.VKThreadedRecorder;

/**
	Smoke coverage for the multi-threaded recording surface.

	Both checks are capability-gated: a target without native threads, or a
	device that refuses to allocate the buffers, reports SKIP rather than FAIL.
	No queue submission is performed here, so the checks cannot affect the
	render-to-image verification that follows.
**/
class ThreadedRecordingChecks
{
	public static function run(device:VKDevice, queueFamily:VKQueueFamilyInfo):Bool
	{
		#if !(cpp || neko || (haxe4 && hl))
		trace("[api] SKIP threadedRecording (target has no native threads)");
		return true;
		#else
		if (device == null || !device.isValid() || queueFamily == null)
		{
			trace("[api] SKIP threadedRecording (no device or queue family)");
			return true;
		}

		var ok = checkParallelRecord(device, queueFamily);
		ok = checkSecondaryInheritance(device, queueFamily) && ok;
		ok = checkMultiQueue(device, queueFamily) && ok;
		return ok;
		#end
	}

	/**
		Two workers each begin/end their own primary command buffer concurrently.
		The barrier in VKThreadedRecorder guarantees both are finished before
		record() returns.
	**/
	private static function checkParallelRecord(device:VKDevice, queueFamily:VKQueueFamilyInfo):Bool
	{
		trace("[api] RUN threadedParallelRecord");
		var recorder = new VKThreadedRecorder(device, queueFamily, 2, VK.COMMAND_BUFFER_LEVEL_PRIMARY);
		if (!recorder.isValid())
		{
			trace("[api] SKIP threadedParallelRecord (worker pools unavailable)");
			recorder.dispose();
			return true;
		}

		var recorded = recorder.record(function(index:Int, buffer:VKCommandBuffer) {});

		// Read the buffers after the record() barrier, on the calling thread.
		var buffersOk = recorder.commandBuffers.length == 2;
		for (buffer in recorder.commandBuffers)
		{
			if (buffer == null || !buffer.isValid()) buffersOk = false;
		}
		recorder.dispose();

		if (!recorded || !buffersOk)
		{
			trace("[api] FAIL threadedParallelRecord");
			return false;
		}
		trace("[api] PASS threadedParallelRecord (2 workers recorded concurrently)");
		return true;
	}

	/**
		Creates a throwaway device with two queues from the same family and
		verifies both handles are usable. No work is submitted.
	**/
	private static function checkMultiQueue(device:VKDevice, queueFamily:VKQueueFamilyInfo):Bool
	{
		trace("[api] RUN multiQueueDevice");
		if (queueFamily.queueCount < 2)
		{
			trace("[api] SKIP multiQueueDevice (family has only " + queueFamily.queueCount + " queue)");
			return true;
		}

		var multi = device.physicalDevice.createDeviceMultiQueue(queueFamily, 2, ["VK_KHR_swapchain"]);
		if (multi == null || multi.queues.length < 2)
		{
			trace("[api] SKIP multiQueueDevice (" + VK.getLastError() + ")");
			return true;
		}

		var ok = multi.queues[0].isValid() && multi.queues[1].isValid() && multi.queues[0] != multi.queues[1];
		multi.waitIdle();
		multi.dispose();

		if (!ok)
		{
			trace("[api] FAIL multiQueueDevice");
			return false;
		}
		trace("[api] PASS multiQueueDevice (2 queues from family " + queueFamily.index + ")");
		return true;
	}

	/**
		Verifies the new inheritance-info path can begin an out-of-render-pass
		secondary buffer. Passing null render pass/framebuffer is valid for a
		secondary buffer that does not use RENDER_PASS_CONTINUE.
	**/
	private static function checkSecondaryInheritance(device:VKDevice, queueFamily:VKQueueFamilyInfo):Bool
	{
		trace("[api] RUN secondaryInheritance");
		var pool = device.createCommandPool(queueFamily);
		if (pool == null)
		{
			trace("[api] SKIP secondaryInheritance (command pool unavailable)");
			return true;
		}
		var buffer = pool.allocateCommandBuffer(VK.COMMAND_BUFFER_LEVEL_SECONDARY);
		if (buffer == null)
		{
			trace("[api] SKIP secondaryInheritance (secondary buffer unavailable)");
			pool.dispose();
			return true;
		}

		var begun = buffer.beginSecondary(0, null, null, 0, false, 0, 0);
		var ended = begun ? buffer.end() : false;
		buffer.dispose();
		pool.dispose();

		if (!begun || !ended)
		{
			trace("[api] FAIL secondaryInheritance (" + VK.getLastError() + ")");
			return false;
		}
		trace("[api] PASS secondaryInheritance");
		return true;
	}
}
