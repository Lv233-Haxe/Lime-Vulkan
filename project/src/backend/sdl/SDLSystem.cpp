#include <graphics/PixelFormat.h>
#include <math/Rectangle.h>
#include <system/Clipboard.h>
#include <system/Display.h>
#include <system/DisplayMode.h>
#include <system/JNI.h>
#include <system/System.h>

#ifdef HX_MACOS
#include <CoreFoundation/CoreFoundation.h>
#endif

#ifdef HX_WINDOWS
#include <shlobj.h>
#include <stdio.h>
#ifdef __MINGW32__
#ifndef CSIDL_MYDOCUMENTS
#define CSIDL_MYDOCUMENTS CSIDL_PERSONAL
#endif
#ifndef SHGFP_TYPE_CURRENT
#define SHGFP_TYPE_CURRENT 0
#endif
#endif
#if UNICODE
#define WIN_StringToUTF8(S) SDL_iconv_string("UTF-8", "UTF-16LE", (char *)(S), (SDL_wcslen(S)+1)*sizeof(WCHAR))
#define WIN_UTF8ToString(S) (WCHAR *)SDL_iconv_string("UTF-16LE", "UTF-8", (char *)(S), SDL_strlen(S)+1)
#else
#define WIN_StringToUTF8(S) SDL_iconv_string("UTF-8", "ASCII", (char *)(S), (SDL_strlen(S)+1))
#define WIN_UTF8ToString(S) SDL_iconv_string("ASCII", "UTF-8", (char *)(S), SDL_strlen(S)+1)
#endif
#endif

#ifdef ANDROID
#include <android/asset_manager_jni.h>
#endif

#include <SDL3/SDL.h>
#include <string>

#include <locale>
#include <codecvt>

using wstring_convert = std::wstring_convert<std::codecvt_utf8<wchar_t>>;


namespace lime {


	static int id_bounds;
	static int id_currentMode;
	static int id_dpi;
	static int id_height;
	static int id_name;
	static int id_orientation;
	static int id_pixelFormat;
	static int id_refreshRate;
	static int id_supportedModes;
	static int id_width;
	static int id_safeArea;
	static int id_usableBounds;
	static bool init = false;


	static void FillDisplayMode (DisplayMode& mode, const SDL_DisplayMode& displayMode) {

		mode.height = displayMode.h;

		switch (displayMode.format) {

			case SDL_PIXELFORMAT_ARGB8888:

				mode.pixelFormat = ARGB32;
				break;

			case SDL_PIXELFORMAT_BGRA8888:
			case SDL_PIXELFORMAT_BGRX8888:

				mode.pixelFormat = BGRA32;
				break;

			default:

				mode.pixelFormat = RGBA32;

		}

		mode.refreshRate = displayMode.refresh_rate;
		mode.width = displayMode.w;

	}



	const char* Clipboard::GetText () {

		return SDL_GetClipboardText ();

	}


	bool Clipboard::HasText () {

		return SDL_HasClipboardText ();

	}


	bool Clipboard::SetText (const char* text) {

		return SDL_SetClipboardText (text);

	}


	void *JNI::GetEnv () {

		#ifdef ANDROID
		// SDL_AndroidGetJNIEnv was renamed in SDL3
		return SDL_GetAndroidJNIEnv ();
		#else
		return 0;
		#endif

	}


	bool System::GetAllowScreenTimeout () {

		// SDL_IsScreenSaverEnabled was renamed in SDL3
		return SDL_ScreenSaverEnabled ();

	}


	std::wstring* System::GetDirectory (SystemDirectory type, const char* company, const char* title) {

		std::wstring* result = 0;
		System::GCEnterBlocking ();

		switch (type) {

			case APPLICATION: {

				const char* path = SDL_GetBasePath ();

				if (path != nullptr) {

					wstring_convert converter;
					result = new std::wstring (converter.from_bytes(path));

				}

				break;

			}

			case APPLICATION_STORAGE: {

				char* path = SDL_GetPrefPath (company, title);

				if (path != nullptr) {

					wstring_convert converter;
					result = new std::wstring (converter.from_bytes(path));

				}

				break;

			}

			case DESKTOP: {

				#if defined (HX_WINRT)

				Windows::Storage::StorageFolder^ folder = Windows::Storage::KnownFolders::HomeGroup;
				result = new std::wstring (folder->Path->Data ());

				#elif defined (HX_WINDOWS)

				WCHAR folderPath[MAX_PATH] = L"";
				SHGetFolderPathW (NULL, CSIDL_DESKTOPDIRECTORY, NULL, SHGFP_TYPE_CURRENT, folderPath);
				result = new std::wstring (folderPath);

				#elif defined (IPHONE)

				result = System::GetIOSDirectory (type);

				#elif !defined (ANDROID)

				char const* home = getenv ("HOME");

				if (home != NULL) {

					std::string path = std::string (home) + std::string ("/Desktop");
					wstring_convert converter;
					result = new std::wstring (converter.from_bytes(path));

				}

				#endif
				break;

			}

			case DOCUMENTS: {

				#if defined (HX_WINRT)

				Windows::Storage::StorageFolder^ folder = Windows::Storage::KnownFolders::DocumentsLibrary;
				result = new std::wstring (folder->Path->Data ());

				#elif defined (HX_WINDOWS)

				WCHAR folderPath[MAX_PATH] = L"";
				SHGetFolderPathW (NULL, CSIDL_MYDOCUMENTS, NULL, SHGFP_TYPE_CURRENT, folderPath);
				result = new std::wstring (folderPath);

				#elif defined (IPHONE)

				result = System::GetIOSDirectory (type);

				#elif defined (ANDROID)

				result = new std::wstring (L"/mnt/sdcard/Documents");

				#else

				char const* home = getenv ("HOME");

				if (home != NULL) {

					std::string path = std::string (home) + std::string ("/Documents");
					wstring_convert converter;
					result = new std::wstring (converter.from_bytes(path));

				}

				#endif
				break;

			}

			case FONTS: {

				#if defined (HX_WINRT)

				// TODO

				#elif defined (HX_WINDOWS)

				WCHAR folderPath[MAX_PATH] = L"";
				SHGetFolderPathW (NULL, CSIDL_FONTS, NULL, SHGFP_TYPE_CURRENT, folderPath);
				result = new std::wstring (folderPath);

				#elif defined (HX_MACOS)

				result = new std::wstring (L"/Library/Fonts");

				#elif defined (IPHONE)

				result = new std::wstring (L"/System/Library/Fonts");

				#elif defined (ANDROID)

				result = new std::wstring (L"/system/fonts");

				#elif defined (BLACKBERRY)

				result = new std::wstring (L"/usr/fonts/font_repository/monotype");

				#else

				result = new std::wstring (L"/usr/share/fonts/truetype");

				#endif
				break;

			}

			case USER: {

				#if defined (HX_WINRT)

				Windows::Storage::StorageFolder^ folder = Windows::Storage::ApplicationData::Current->RoamingFolder;
				result = new std::wstring (folder->Path->Data ());

				#elif defined (HX_WINDOWS)

				WCHAR folderPath[MAX_PATH] = L"";
				SHGetFolderPathW (NULL, CSIDL_PROFILE, NULL, SHGFP_TYPE_CURRENT, folderPath);
				result = new std::wstring (folderPath);

				#elif defined (IPHONE)

				result = System::GetIOSDirectory (type);

				#elif defined (ANDROID)

				result = new std::wstring (L"/mnt/sdcard");

				#else

				char const* home = getenv ("HOME");

				if (home != NULL) {

					std::string path = std::string (home);
					wstring_convert converter;
					result = new std::wstring (converter.from_bytes(path));

				}

				#endif
				break;

			}

		}

		System::GCExitBlocking ();
		return result;

	}


	void* System::GetDisplay (bool useCFFIValue, int id) {

		// SDL3 replaced display indexes with opaque SDL_DisplayID values and
		// removed SDL_GetDisplayDPI in favor of content scales, so translate
		// the Lime display index into a display ID first
		int numDisplays = 0;
		SDL_DisplayID* displays = SDL_GetDisplays (&numDisplays);

		if (!displays || id < 0 || id >= numDisplays) {

			if (displays) {

				SDL_free (displays);

			}

			if (useCFFIValue) {

				return alloc_null ();

			}

			return 0;

		}

		SDL_DisplayID displayID = displays[id];
		SDL_free (displays);

		if (useCFFIValue) {

			if (!init) {

				id_bounds = val_id ("bounds");
				id_currentMode = val_id ("currentMode");
				id_dpi = val_id ("dpi");
				id_height = val_id ("height");
				id_name = val_id ("name");
				id_orientation = val_id ("orientation");
				id_pixelFormat = val_id ("pixelFormat");
				id_refreshRate = val_id ("refreshRate");
				id_supportedModes = val_id ("supportedModes");
				id_width = val_id ("width");
				id_safeArea = val_id ("safeArea");
				id_usableBounds = val_id ("usableBounds");
				init = true;

			}

			value display = alloc_empty_object ();
			alloc_field (display, id_name, alloc_string (SDL_GetDisplayName (displayID)));

			SDL_Rect bounds = { 0, 0, 0, 0 };
			SDL_GetDisplayBounds (displayID, &bounds);
			alloc_field (display, id_bounds, Rectangle (bounds.x, bounds.y, bounds.w, bounds.h).Value ());

			// SDL 3.2+ usable bounds (the desktop work area, excluding
			// taskbars / docks / menu bars)
			SDL_Rect usableBounds = { 0, 0, 0, 0 };
			SDL_GetDisplayUsableBounds (displayID, &usableBounds);
			alloc_field (display, id_usableBounds, Rectangle (usableBounds.x, usableBounds.y, usableBounds.w, usableBounds.h).Value ());

			Rectangle safeAreaInsets;
			Display::GetSafeAreaInsets(id, &safeAreaInsets);
			alloc_field (display, id_safeArea,
				Rectangle (bounds.x + safeAreaInsets.x,
					bounds.y + safeAreaInsets.y,
					bounds.w - safeAreaInsets.x - safeAreaInsets.width,
					bounds.h - safeAreaInsets.y - safeAreaInsets.height).Value ());

			// SDL_GetDisplayDPI was removed; derive DPI from the content scale
			// (1.0 scale == 96 DPI on desktop platforms)
			float contentScale = SDL_GetDisplayContentScale (displayID);

			if (contentScale <= 0.0f) {

				contentScale = 1.0f;

			}

			float dpi = contentScale * 96.0f;
			alloc_field (display, id_dpi, alloc_float (dpi));

			SDL_DisplayOrientation orientation = SDL_GetCurrentDisplayOrientation (displayID);
			alloc_field (display, id_orientation, alloc_int (orientation));

			DisplayMode mode;
			const SDL_DisplayMode* desktopMode = SDL_GetDesktopDisplayMode (displayID);

			if (desktopMode) {

				FillDisplayMode (mode, *desktopMode);
				alloc_field (display, id_currentMode, (value)mode.Value ());

			}

			int numDisplayModes = 0;
			SDL_DisplayMode** displayModes = SDL_GetFullscreenDisplayModes (displayID, &numDisplayModes);
			value supportedModes = alloc_array (numDisplayModes > 0 ? numDisplayModes : 0);

			if (displayModes) {

				for (int i = 0; i < numDisplayModes; i++) {

					FillDisplayMode (mode, *displayModes[i]);
					val_array_set_i (supportedModes, i, (value)mode.Value ());

				}

				SDL_free (displayModes);

			}

			alloc_field (display, id_supportedModes, supportedModes);
			return display;

		} else {

			const int id_bounds = hl_hash_utf8 ("bounds");
			const int id_currentMode = hl_hash_utf8 ("currentMode");
			const int id_dpi = hl_hash_utf8 ("dpi");
			const int id_height = hl_hash_utf8 ("height");
			const int id_name = hl_hash_utf8 ("name");
			const int id_orientation = hl_hash_utf8 ("orientation");
			const int id_pixelFormat = hl_hash_utf8 ("pixelFormat");
			const int id_refreshRate = hl_hash_utf8 ("refreshRate");
			const int id_supportedModes = hl_hash_utf8 ("supportedModes");
			const int id_width = hl_hash_utf8 ("width");
			const int id_safeArea = hl_hash_utf8 ("safeArea");
			const int id_usableBounds = hl_hash_utf8 ("usableBounds");
			const int id_x = hl_hash_utf8 ("x");
			const int id_y = hl_hash_utf8 ("y");

			vdynamic* display = (vdynamic*)hl_alloc_dynobj ();

			const char* displayName = SDL_GetDisplayName (displayID);
			char* _displayName = (char*)malloc(strlen(displayName) + 1);
			strcpy (_displayName, displayName);
			hl_dyn_setp (display, id_name, &hlt_bytes, _displayName);

			SDL_Rect bounds = { 0, 0, 0, 0 };
			SDL_GetDisplayBounds (displayID, &bounds);

			vdynamic* _bounds = (vdynamic*)hl_alloc_dynobj ();
			hl_dyn_seti (_bounds, id_x, &hlt_i32, bounds.x);
			hl_dyn_seti (_bounds, id_y, &hlt_i32, bounds.y);
			hl_dyn_seti (_bounds, id_width, &hlt_i32, bounds.w);
			hl_dyn_seti (_bounds, id_height, &hlt_i32, bounds.h);

			hl_dyn_setp (display, id_bounds, &hlt_dynobj, _bounds);

			// SDL 3.2+ usable bounds (desktop work area)
			SDL_Rect usableBounds = { 0, 0, 0, 0 };
			SDL_GetDisplayUsableBounds (displayID, &usableBounds);

			vdynamic* _usableBounds = (vdynamic*)hl_alloc_dynobj ();
			hl_dyn_seti (_usableBounds, id_x, &hlt_i32, usableBounds.x);
			hl_dyn_seti (_usableBounds, id_y, &hlt_i32, usableBounds.y);
			hl_dyn_seti (_usableBounds, id_width, &hlt_i32, usableBounds.w);
			hl_dyn_seti (_usableBounds, id_height, &hlt_i32, usableBounds.h);

			hl_dyn_setp (display, id_usableBounds, &hlt_dynobj, _usableBounds);

			Rectangle safeAreaInsets;
			Display::GetSafeAreaInsets(id, &safeAreaInsets);
			vdynamic* _safeArea = (vdynamic*)hl_alloc_dynobj ();
			hl_dyn_seti (_safeArea, id_x, &hlt_i32, bounds.x + safeAreaInsets.x);
			hl_dyn_seti (_safeArea, id_y, &hlt_i32, bounds.y + safeAreaInsets.y);
			hl_dyn_seti (_safeArea, id_width, &hlt_i32, bounds.w - safeAreaInsets.x - safeAreaInsets.width);
			hl_dyn_seti (_safeArea, id_height, &hlt_i32, bounds.h - safeAreaInsets.y - safeAreaInsets.height);

			hl_dyn_setp (display, id_safeArea, &hlt_dynobj, _safeArea);

			float contentScale = SDL_GetDisplayContentScale (displayID);

			if (contentScale <= 0.0f) {

				contentScale = 1.0f;

			}

			float dpi = contentScale * 96.0f;
			hl_dyn_setf (display, id_dpi, dpi);

			SDL_DisplayOrientation orientation = SDL_GetCurrentDisplayOrientation (displayID);
			hl_dyn_seti (display, id_orientation, &hlt_i32, orientation);

			DisplayMode mode;
			const SDL_DisplayMode* desktopMode = SDL_GetDesktopDisplayMode (displayID);

			vdynamic* _displayMode = (vdynamic*)hl_alloc_dynobj ();

			if (desktopMode) {

				FillDisplayMode (mode, *desktopMode);
				hl_dyn_seti (_displayMode, id_height, &hlt_i32, mode.height);
				hl_dyn_seti (_displayMode, id_pixelFormat, &hlt_i32, mode.pixelFormat);
				hl_dyn_seti (_displayMode, id_refreshRate, &hlt_i32, mode.refreshRate);
				hl_dyn_seti (_displayMode, id_width, &hlt_i32, mode.width);

			}

			hl_dyn_setp (display, id_currentMode, &hlt_dynobj, _displayMode);

			int numDisplayModes = 0;
			SDL_DisplayMode** displayModes = SDL_GetFullscreenDisplayModes (displayID, &numDisplayModes);

			hl_varray* supportedModes = (hl_varray*)hl_alloc_array (&hlt_dynobj, numDisplayModes > 0 ? numDisplayModes : 0);
			vdynamic** supportedModesData = hl_aptr (supportedModes, vdynamic*);

			if (displayModes) {

				for (int i = 0; i < numDisplayModes; i++) {

					FillDisplayMode (mode, *displayModes[i]);

					vdynamic* _mode = (vdynamic*)hl_alloc_dynobj ();
					hl_dyn_seti (_mode, id_height, &hlt_i32, mode.height);
					hl_dyn_seti (_mode, id_pixelFormat, &hlt_i32, mode.pixelFormat);
					hl_dyn_seti (_mode, id_refreshRate, &hlt_i32, mode.refreshRate);
					hl_dyn_seti (_mode, id_width, &hlt_i32, mode.width);

					*supportedModesData++ = _mode;

				}

				SDL_free (displayModes);

			}

			hl_dyn_setp (display, id_supportedModes, &hlt_array, supportedModes);
			return display;

		}

	}


	int System::GetNumDisplays () {

		// SDL_GetNumVideoDisplays was replaced by SDL_GetDisplays
		int count = 0;
		SDL_DisplayID* displays = SDL_GetDisplays (&count);

		if (displays) {

			SDL_free (displays);

		}

		return count;

	}


	double System::GetTimer () {

		return (double)SDL_GetTicks ();

	}


	int System::GetSystemTheme () {

		// SDL 3.2+ system theme (light / dark), see lime.system.SystemTheme
		return (int)SDL_GetSystemTheme ();

	}


	bool System::IsTablet () {

		return SDL_IsTablet ();

	}


	bool System::SetAllowScreenTimeout (bool allow) {

		if (allow) {

			SDL_EnableScreenSaver ();

		} else {

			SDL_DisableScreenSaver ();

		}

		return allow;

	}


	FILE* FILE_HANDLE::getFile () {

		#ifdef ANDROID

		// content:// and asset streams are SDL_IOStream backed; a stdio FILE*
		// only exists when SDL opened the stream through the C runtime
		return (FILE*)SDL_GetPointerProperty (SDL_GetIOProperties ((SDL_IOStream*)handle),
			SDL_PROP_IOSTREAM_STDIO_FILE_POINTER, NULL);

		#else

		return (FILE*)handle;

		#endif

	}


	int FILE_HANDLE::getLength () {

		#ifdef ANDROID

		System::GCEnterBlocking ();
		Sint64 size = SDL_GetIOSize ((SDL_IOStream*)handle);
		System::GCExitBlocking ();
		return (int)size;

		#else

		return 0;

		#endif

	}


	bool FILE_HANDLE::isFile () {

		#ifdef ANDROID

		return SDL_GetPointerProperty (SDL_GetIOProperties ((SDL_IOStream*)handle),
			SDL_PROP_IOSTREAM_STDIO_FILE_POINTER, NULL) != NULL;

		#else

		return true;

		#endif

	}


	int fclose (FILE_HANDLE *stream) {

		#ifdef ANDROID

		if (stream) {

			System::GCEnterBlocking ();
			int code = SDL_CloseIO ((SDL_IOStream*)stream->handle) ? 0 : -1;
			delete stream;
			System::GCExitBlocking ();
			return code;

		}

		return 0;

		#else

		if (stream) {

			System::GCEnterBlocking ();
			int code = ::fclose ((FILE*)stream->handle);
			delete stream;
			System::GCExitBlocking ();
			return code;

		}

		return 0;

		#endif

	}


	FILE_HANDLE *fdopen (int fd, const char *mode) {

		System::GCEnterBlocking ();
		FILE* result = ::fdopen (fd, mode);
		System::GCExitBlocking ();

		if (result) {

			return new FILE_HANDLE (result);

		}

		return NULL;

	}


	FILE_HANDLE *fopen (const char *filename, const char *mode) {

		#ifdef ANDROID

		SDL_IOStream *result;

		System::GCEnterBlocking ();
		result = SDL_IOFromFile (filename, mode);
		System::GCExitBlocking ();

		if (result) {

			return new FILE_HANDLE (result);

		}

		return NULL;

		#else

		#if defined (HX_MACOS)

		FILE* result = NULL;

		System::GCEnterBlocking ();
		result = ::fopen (filename, mode);

		if (!result) {

			CFStringRef str = CFStringCreateWithCString (NULL, filename, kCFStringEncodingUTF8);
			CFURLRef path = CFBundleCopyResourceURL (CFBundleGetMainBundle (), str, NULL, NULL);
			CFRelease (str);

			if (path) {

				CFStringRef filePath = CFURLCopyFileSystemPath (path, kCFURLPOSIXPathStyle);
				CFIndex maxSize = CFStringGetMaximumSizeForEncoding (CFStringGetLength (filePath), kCFStringEncodingUTF8);
				char *buffer = (char *)malloc (maxSize);

				if (CFStringGetCString (filePath, buffer, maxSize, kCFStringEncodingUTF8)) {

					result = ::fopen (buffer, mode);

				}

				free (buffer);
				CFRelease (filePath);
				CFRelease (path);

			}

		}
		System::GCExitBlocking ();

		if (result) {

			return new FILE_HANDLE (result);

		}

		return NULL;

		#else

		FILE* result;

		System::GCEnterBlocking ();
		result = ::fopen (filename, mode);
		System::GCExitBlocking ();

		if (result) {

			return new FILE_HANDLE (result);

		}

		return NULL;

		#endif

		#endif

	}


	size_t fread (void *ptr, size_t size, size_t count, FILE_HANDLE *stream) {

		size_t nmem;
		System::GCEnterBlocking ();

		#ifdef ANDROID

		if (size > 0) {

			size_t bytes = SDL_ReadIO (stream ? (SDL_IOStream*)stream->handle : NULL, ptr, size * count);
			nmem = bytes / size;

		} else {

			nmem = 0;

		}

		#else

		nmem = ::fread (ptr, size, count, stream ? (FILE*)stream->handle : NULL);

		#endif

		System::GCExitBlocking ();
		return nmem;

	}


	int fseek (FILE_HANDLE *stream, long int offset, int origin) {

		int success;
		System::GCEnterBlocking ();

		#ifdef ANDROID

		Sint64 result = SDL_SeekIO (stream ? (SDL_IOStream*)stream->handle : NULL, offset, (SDL_IOWhence)origin);
		success = (result >= 0) ? 0 : -1;

		#else

		success = ::fseek (stream ? (FILE*)stream->handle : NULL, offset, origin);

		#endif

		System::GCExitBlocking ();
		return success;

	}


	long int ftell (FILE_HANDLE *stream) {

		long int pos;
		System::GCEnterBlocking ();

		#ifdef ANDROID

		pos = (long int)SDL_TellIO (stream ? (SDL_IOStream*)stream->handle : NULL);

		#else

		pos = ::ftell (stream ? (FILE*)stream->handle : NULL);

		#endif

		System::GCExitBlocking ();
		return pos;

	}


	size_t fwrite (const void *ptr, size_t size, size_t count, FILE_HANDLE *stream) {

		size_t nmem;
		System::GCEnterBlocking ();

		#ifdef ANDROID

		if (size > 0) {

			size_t bytes = SDL_WriteIO (stream ? (SDL_IOStream*)stream->handle : NULL, ptr, size * count);
			nmem = bytes / size;

		} else {

			nmem = 0;

		}

		#else

		nmem = ::fwrite (ptr, size, count, stream ? (FILE*)stream->handle : NULL);

		#endif

		System::GCExitBlocking ();
		return nmem;

	}


}
