package lime.system;

#if (lime_cffi && ((lime_opengl || lime_opengles) || lime_vulkan) && (cpp || hl) && !macro && !lime_doc_gen)

/**
	Start-up preference for window per-pixel transparency.

	Transparency is a **window-creation-time** decision (SDL creates the window
	once, and DWM composites alpha every frame from then on), so this preference
	must be known before the window exists - exactly like the render backend and
	render thread choices. It is a tiny standalone text file:

		<applicationStorageDirectory>/windowTransparent.txt    "on" or "off"

	`"on"` (or a missing/unreadable file) keeps the Project.xml value - which
	this project forces to transparent because the native frost backdrop needs
	per-pixel alpha. `"off"` creates an opaque window: DWM skips the per-frame
	alpha composite and the GL swap drops from ~2.5ms to the driver fast path,
	but the frost/blur feature cannot work in that session.

	Deliberately NOT a mirror of the runtime frost toggle (see HAXE5-PATCHES
	section 20d-REVERTED): the preference is constant for the whole process, the
	game writes it only when the user explicitly picks a mode, and the change
	takes effect on the next start.
**/
class WindowTransparencyPreference
{
	public static inline var ON:String = "on";
	public static inline var OFF:String = "off";

	/** Memoized after the first read. Null until then. **/
	private static var __cache:String = null;

	public static var path(get, never):String;

	public static var value(get, set):String;

	/** false only when the file says "off"; missing file = transparent (on). **/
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
		return directory + "windowTransparent.txt";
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
			Sys.println('[WindowTransparencyPreference] failed to write "' + path + '": ' + Std.string(e));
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
