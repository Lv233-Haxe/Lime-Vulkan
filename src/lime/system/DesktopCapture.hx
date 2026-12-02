package lime.system;

import lime._internal.backend.native.NativeCFFI;

/**
 * Windows Desktop Duplication capture for GPU-driven glass shaders.
 *
 * The caller owns the byte buffer. `capture()` writes two little-endian
 * ints (source width, source height) followed by maxW*maxH RGBA pixels.
 * Returns false when the desktop is unchanged, capture is unavailable, or
 * the buffer is too small; in that case the caller should keep the previous
 * texture instead of clearing it.
 */
@:access(lime._internal.backend.native.NativeCFFI)
class DesktopCapture
{
	public static function init(title:String):Bool
	{
		#if windows
		return NativeCFFI.lime_desktop_capture_init(title);
		#else
		return false;
		#end
	}

	public static function capture(buffer:Dynamic, maxWidth:Int, maxHeight:Int):Bool
	{
		#if windows
		return NativeCFFI.lime_desktop_capture_frame(buffer, maxWidth, maxHeight);
		#else
		return false;
		#end
	}

	public static function close():Bool
	{
		#if windows
		return NativeCFFI.lime_desktop_capture_close();
		#else
		return true;
		#end
	}
}
