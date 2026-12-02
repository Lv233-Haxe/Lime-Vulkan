package lime.graphics.render;

#if (lime_cffi && ((lime_opengl || lime_opengles) || lime_vulkan) && (cpp || hl) && !macro && !lime_doc_gen)

/**
	Start-up preference for the OpenGL or Vulkan render thread.

	Like the render backend choice, this must be known **before the window
	exists** - the recorder has to replace the GL context object while lime is
	creating the window, long before a game save could be read. It is therefore a
	tiny standalone text file next to the application storage directory:

		<applicationStorageDirectory>/renderThread.txt    containing "on" or "off"

	Fail-soft by design: a missing or unreadable file means "on" (the feature is
	opt-out), and any IO error is swallowed. Turn it off by writing "off" into the
	file, or from the game's options UI, which mirrors its save into this file.
**/
class RenderThreadPreference
{
	public static inline var ON:String = "on";
	public static inline var OFF:String = "off";

	/** Memoized after the first read. Null until then. **/
	private static var __cache:String = null;

	public static var path(get, never):String;

	public static var value(get, set):String;

	public static var enabled(get, never):Bool;

	public static function readFromDisk():String
	{
		#if (sys && !macro)
		try
		{
			if (path != "" && sys.FileSystem.exists(path))
			{
				var text = StringTools.trim(sys.io.File.getContent(path)).toLowerCase();
				if (text == OFF) return OFF;
				if (text == ON) return ON;
			}
		}
		catch (e:Dynamic) {}
		#end

		return ON;
	}

	// Getters & Setters

	@:noCompletion private static function get_path():String
	{
		#if (sys && !macro)
		var directory = lime.system.System.applicationStorageDirectory;
		if (directory == null || directory == "") return "";
		return directory + "renderThread.txt";
		#else
		return "";
		#end
	}

	@:noCompletion private static function get_value():String
	{
		if (__cache != null) return __cache;

		#if (sys && !macro)
		try
		{
			if (path != "" && sys.FileSystem.exists(path))
			{
				var text = StringTools.trim(sys.io.File.getContent(path)).toLowerCase();
				if (text == OFF) return __cache = OFF;
				if (text == ON) return __cache = ON;
			}
		}
		catch (e:Dynamic) {}
		#end

		return __cache = ON;
	}

	@:noCompletion private static function set_value(newValue:String):String
	{
		__cache = null;

		#if (sys && !macro)
		try
		{
			var directory = lime.system.System.applicationStorageDirectory;
			if (directory != null && directory != "" && !sys.FileSystem.exists(directory))
			{
				sys.FileSystem.createDirectory(directory);
			}

			if (path != "") sys.io.File.saveContent(path, (newValue == OFF) ? OFF : ON);
		}
		catch (e:Dynamic)
		{
			Sys.println('[RenderThreadPreference] failed to write "' + path + '": ' + Std.string(e));
		}
		#end

		return value;
	}

	@:noCompletion private static function get_enabled():Bool
	{
		return value != OFF;
	}
}

#end
