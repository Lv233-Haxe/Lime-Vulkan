#include "SDLWindow.h"
#include "SDLCursor.h"
#include "SDLApplication.h"
#include "../../graphics/opengl/OpenGL.h"
#include "../../graphics/opengl/OpenGLBindings.h"
// fabs() in the fullscreen-mode matcher below; MSVC got it transitively,
// android/clang++ does not
#include <math.h>

#ifdef HX_WINDOWS
#include <windows.h>
#undef CreateWindow
#endif


namespace lime {


	static Cursor currentCursor = DEFAULT;

	SDL_Cursor* SDLCursor::arrowCursor = 0;
	SDL_Cursor* SDLCursor::crosshairCursor = 0;
	SDL_Cursor* SDLCursor::moveCursor = 0;
	SDL_Cursor* SDLCursor::pointerCursor = 0;
	SDL_Cursor* SDLCursor::resizeNESWCursor = 0;
	SDL_Cursor* SDLCursor::resizeNSCursor = 0;
	SDL_Cursor* SDLCursor::resizeNWSECursor = 0;
	SDL_Cursor* SDLCursor::resizeWECursor = 0;
	SDL_Cursor* SDLCursor::textCursor = 0;
	SDL_Cursor* SDLCursor::waitCursor = 0;
	SDL_Cursor* SDLCursor::waitArrowCursor = 0;

	static bool displayModeSet = false;

#if defined (HX_WINDOWS) && !defined (HX_WINRT)
	static const wchar_t* LIME_SDL_WINDOW_ID_PROP = L"LimeSDL.WindowID";
	static const wchar_t* LIME_SDL_LAST_RESIZE_WIDTH_PROP = L"LimeSDL.LastResizeWidth";
	static const wchar_t* LIME_SDL_LAST_RESIZE_HEIGHT_PROP = L"LimeSDL.LastResizeHeight";
	static const wchar_t* LIME_SDL_LAST_RESIZE_TICK_PROP = L"LimeSDL.LastResizeTick";
	static const Uint64 LIME_SDL_MIN_RESIZE_PUSH_INTERVAL_MS = 8;

	static HWND GetHWND (SDL_Window* sdlWindow) {

		if (!sdlWindow) return NULL;
		return (HWND)SDL_GetPointerProperty (SDL_GetWindowProperties (sdlWindow),
			SDL_PROP_WINDOW_WIN32_HWND_POINTER, NULL);

	}

	// ---- IME policy -------------------------------------------------------
	// SDL3 only manages the IME association for the first "main" window and
	// skips its own attach/detach until IME messages arrive, which leaves the
	// OS IME attached to the window and "sticks" game keys inside the
	// composition window. Lime therefore enforces the policy itself: the IME
	// is detached from every window unless text input is enabled, so typing
	// always reaches SDL as raw (English) key events, and enabling text input
	// (a focused text field) restores the user's default IME.

	typedef void* (WINAPI *ImmAssociateContextFunc) (HWND hwnd, void* himc);
	typedef void* (WINAPI *ImmGetContextFunc) (HWND hwnd);

	static HMODULE imeImm32Module = NULL;
	static ImmAssociateContextFunc imeAssociateContext = NULL;
	static ImmGetContextFunc imeGetContext = NULL;
	static bool imeImm32Failed = false;

	static bool LoadImm32 () {

		if (imeAssociateContext) return true;
		if (imeImm32Failed) return false;

		imeImm32Module = LoadLibraryW (L"imm32.dll");

		if (!imeImm32Module) {

			imeImm32Failed = true;
			return false;

		}

		imeAssociateContext = (ImmAssociateContextFunc)GetProcAddress (imeImm32Module, "ImmAssociateContext");
		imeGetContext = (ImmGetContextFunc)GetProcAddress (imeImm32Module, "ImmGetContext");

		if (!imeAssociateContext || !imeGetContext) {

			imeImm32Failed = true;
			return false;

		}

		return true;

	}

	static void* AssociateIMEContext (HWND hwnd, void* context) {

		if (!hwnd || !LoadImm32 ()) return NULL;
		return imeAssociateContext (hwnd, context);

	}

	void SDLWindow::UpdateIMEState () {

		HWND hwnd = GetHWND (sdlWindow);

		// re-enforce the detach after focus changes / window re-creation; the
		// attached (text input) state is managed by SDL3
		if (!hwnd || imeAttached) return;

		AssociateIMEContext (hwnd, NULL);

	}

	static bool ShouldQueueLiveResizeEvent (HWND hwnd, int width, int height, bool throttled) {

		if (width < 1 || height < 1) return false;

		int lastWidth = (int)(INT_PTR)GetPropW (hwnd, LIME_SDL_LAST_RESIZE_WIDTH_PROP);
		int lastHeight = (int)(INT_PTR)GetPropW (hwnd, LIME_SDL_LAST_RESIZE_HEIGHT_PROP);
		if (width == lastWidth && height == lastHeight) return false;

		Uint64 now = SDL_GetTicks ();
		if (throttled) {

			Uint64 lastTick = (Uint64)(UINT_PTR)GetPropW (hwnd, LIME_SDL_LAST_RESIZE_TICK_PROP);
			if (lastTick != 0 && (now - lastTick) < LIME_SDL_MIN_RESIZE_PUSH_INTERVAL_MS) {

				return false;

			}

		}

		SetPropW (hwnd, LIME_SDL_LAST_RESIZE_WIDTH_PROP, (HANDLE)(INT_PTR)width);
		SetPropW (hwnd, LIME_SDL_LAST_RESIZE_HEIGHT_PROP, (HANDLE)(INT_PTR)height);
		SetPropW (hwnd, LIME_SDL_LAST_RESIZE_TICK_PROP, (HANDLE)(UINT_PTR)now);
		return true;

	}

	void SDLWindow::PushLiveResizeEvent (HWND hwnd, int width, int height, bool throttled) {

		if (!ShouldQueueLiveResizeEvent (hwnd, width, height, throttled)) return;

		Uint32 windowID = (Uint32)(UINT_PTR)GetPropW (hwnd, LIME_SDL_WINDOW_ID_PROP);
		if (!windowID) return;

		SDL_Event event;
		SDL_zero (event);
		// SDL3: window size changes are first-class events, no SDL_WINDOWEVENT wrapper
		event.type = SDL_EVENT_WINDOW_RESIZED;
		event.window.windowID = windowID;
		event.window.data1 = width;
		event.window.data2 = height;
		SDL_PushEvent (&event);

	}

	void SDLWindow::PushLiveResizeEventFromRect (HWND hwnd, const RECT* windowRect) {

		if (!windowRect) return;

		RECT currentWindowRect;
		RECT currentClientRect;
		if (!GetWindowRect (hwnd, &currentWindowRect)) return;
		if (!GetClientRect (hwnd, &currentClientRect)) return;

		POINT currentClientTopLeft = { currentClientRect.left, currentClientRect.top };
		POINT currentClientBottomRight = { currentClientRect.right, currentClientRect.bottom };
		if (!ClientToScreen (hwnd, &currentClientTopLeft) || !ClientToScreen (hwnd, &currentClientBottomRight)) return;

		int nonClientWidth = (currentWindowRect.right - currentWindowRect.left) - (currentClientBottomRight.x - currentClientTopLeft.x);
		int nonClientHeight = (currentWindowRect.bottom - currentWindowRect.top) - (currentClientBottomRight.y - currentClientTopLeft.y);
		if (nonClientWidth < 0) nonClientWidth = 0;
		if (nonClientHeight < 0) nonClientHeight = 0;

		int width = (windowRect->right - windowRect->left) - nonClientWidth;
		int height = (windowRect->bottom - windowRect->top) - nonClientHeight;
		PushLiveResizeEvent (hwnd, width, height, true);

	}

	static void TrackWindowProperties (SDL_Window* sdlWindow) {

		HWND hwnd = GetHWND (sdlWindow);
		if (!hwnd) return;
		if (GetPropW (hwnd, LIME_SDL_WINDOW_ID_PROP)) return;

		SetPropW (hwnd, LIME_SDL_WINDOW_ID_PROP, (HANDLE)(UINT_PTR)SDL_GetWindowID (sdlWindow));

	}

	static void ClearWindowProperties (SDL_Window* sdlWindow) {

		HWND hwnd = GetHWND (sdlWindow);
		if (!hwnd) return;

		RemovePropW (hwnd, LIME_SDL_WINDOW_ID_PROP);
		RemovePropW (hwnd, LIME_SDL_LAST_RESIZE_WIDTH_PROP);
		RemovePropW (hwnd, LIME_SDL_LAST_RESIZE_HEIGHT_PROP);
		RemovePropW (hwnd, LIME_SDL_LAST_RESIZE_TICK_PROP);

	}

	static bool EnableTransparentWindow (SDL_Window* sdlWindow) {

		HWND hwnd = GetHWND (sdlWindow);
		if (!hwnd) return false;

		// Per-pixel alpha for this window is already established by the time
		// this runs: SDL_WINDOW_TRANSPARENT made the SDL Windows backend call
		// DwmEnableBlurBehindWindow(hwnd, empty region) at window creation, and
		// SetBlurMode's ACCENT_ENABLE_BLURBEHIND is what makes DWM actually
		// honour the frame's alpha channel.
		//
		// Do NOT call DwmSetWindowAttribute(DWMWA_NCRENDERING_POLICY) here.
		// DWMNCRENDERINGPOLICY is { USEWINDOWSTYLE = 0, DISABLED = 1,
		// ENABLED = 2 } and the obvious-looking 1 is DISABLED: it stops DWM
		// from drawing the non-client area, which turns a bordered window's
		// title bar into the Windows 7 "Basic" classic style. It has nothing
		// to do with per-pixel alpha.
		//
		// The old implementation called DwmExtendFrameIntoClientArea with
		// margins of -1 ("sheet of glass"); that is a Vista/7 technique whose
		// blur effect stopped applying in Windows 8, and whose negative
		// margins also interfere with the alpha path. Removed for the same
		// reason - there is nothing left to set up here.
		return true;

	}
#endif

	static void SetPixelFormatAttributes (int flags, bool useVulkan) {

		if (!useVulkan) {

			#if defined (RASPBERRYPI)
			SDL_GL_SetAttribute (SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_ES);
			SDL_GL_SetAttribute (SDL_GL_CONTEXT_MAJOR_VERSION, 2);
			SDL_GL_SetAttribute (SDL_GL_CONTEXT_MINOR_VERSION, 0);
			SDL_SetHint (SDL_HINT_RENDER_DRIVER, "opengles2");
			#endif

			#if defined (IPHONE) || defined (APPLETV)
			SDL_GL_SetAttribute (SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_ES);
			SDL_GL_SetAttribute (SDL_GL_CONTEXT_MAJOR_VERSION, 3);
			#endif

			if (flags & WINDOW_FLAG_DEPTH_BUFFER) {

				SDL_GL_SetAttribute (SDL_GL_DEPTH_SIZE, 32 - (flags & WINDOW_FLAG_STENCIL_BUFFER) ? 8 : 0);

			}

			if (flags & WINDOW_FLAG_STENCIL_BUFFER) {

				SDL_GL_SetAttribute (SDL_GL_STENCIL_SIZE, 8);

			}

			if (flags & (WINDOW_FLAG_HW_AA_HIRES)) {

				SDL_GL_SetAttribute (SDL_GL_MULTISAMPLEBUFFERS, 1);
				SDL_GL_SetAttribute (SDL_GL_MULTISAMPLESAMPLES, 4);

			} else if (flags & WINDOW_FLAG_HW_AA) {

				SDL_GL_SetAttribute (SDL_GL_MULTISAMPLEBUFFERS, 1);
				SDL_GL_SetAttribute (SDL_GL_MULTISAMPLESAMPLES, 2);

			}

			if (flags & (WINDOW_FLAG_COLOR_DEPTH_32_BIT | WINDOW_FLAG_TRANSPARENT)) {

				SDL_GL_SetAttribute (SDL_GL_RED_SIZE, 8);
				SDL_GL_SetAttribute (SDL_GL_GREEN_SIZE, 8);
				SDL_GL_SetAttribute (SDL_GL_BLUE_SIZE, 8);
				SDL_GL_SetAttribute (SDL_GL_ALPHA_SIZE, 8);

			} else {

				SDL_GL_SetAttribute (SDL_GL_RED_SIZE, 5);
				SDL_GL_SetAttribute (SDL_GL_GREEN_SIZE, 6);
				SDL_GL_SetAttribute (SDL_GL_BLUE_SIZE, 5);

			}

		}

	}

	static SDL_Window* CreateSDLWindow (const char* title, int width, int height, Uint64 sdlWindowFlags) {

		// SDL3: SDL_CreateWindow lost its position arguments, so use the
		// properties API to keep the old "let the WM decide" placement.
		SDL_PropertiesID props = SDL_CreateProperties ();
		SDL_SetStringProperty (props, SDL_PROP_WINDOW_CREATE_TITLE_STRING, title);
		SDL_SetNumberProperty (props, SDL_PROP_WINDOW_CREATE_X_NUMBER, SDL_WINDOWPOS_UNDEFINED);
		SDL_SetNumberProperty (props, SDL_PROP_WINDOW_CREATE_Y_NUMBER, SDL_WINDOWPOS_UNDEFINED);
		SDL_SetNumberProperty (props, SDL_PROP_WINDOW_CREATE_WIDTH_NUMBER, width);
		SDL_SetNumberProperty (props, SDL_PROP_WINDOW_CREATE_HEIGHT_NUMBER, height);
		SDL_SetNumberProperty (props, SDL_PROP_WINDOW_CREATE_FLAGS_NUMBER, sdlWindowFlags);
		SDL_Window* window = SDL_CreateWindowWithProperties (props);
		SDL_DestroyProperties (props);
		return window;

	}


	SDLWindow::SDLWindow (Application* application, int width, int height, int flags, const char* title) {

		activeSwapInterval = 0;
		requestedVSyncMode = (flags & WINDOW_FLAG_VSYNC) ? 1 : 0;
		sdlTexture = 0;
		sdlRenderer = 0;
		context = 0;
		useVulkan = (flags & WINDOW_FLAG_VULKAN) != 0;
		customColorCursor = 0;
		blurMode = 0;
		blurTint = 0;

		#if defined (HX_WINDOWS) && !defined (HX_WINRT)
		imeAttached = false;
		#endif

		contextWidth = 0;
		contextHeight = 0;

		currentApplication = application;
		this->flags = flags;

		Uint64 sdlWindowFlags = 0;

		if (flags & WINDOW_FLAG_FULLSCREEN) sdlWindowFlags |= SDL_WINDOW_FULLSCREEN;
		if (flags & WINDOW_FLAG_RESIZABLE) sdlWindowFlags |= SDL_WINDOW_RESIZABLE;
		if (flags & WINDOW_FLAG_BORDERLESS) sdlWindowFlags |= SDL_WINDOW_BORDERLESS;
		if (flags & WINDOW_FLAG_HIDDEN) sdlWindowFlags |= SDL_WINDOW_HIDDEN;
		if (flags & WINDOW_FLAG_MINIMIZED) sdlWindowFlags |= SDL_WINDOW_MINIMIZED;
		if (flags & WINDOW_FLAG_MAXIMIZED) sdlWindowFlags |= SDL_WINDOW_MAXIMIZED;

		#ifndef EMSCRIPTEN
		if (flags & WINDOW_FLAG_ALWAYS_ON_TOP) sdlWindowFlags |= SDL_WINDOW_ALWAYS_ON_TOP;
		#endif

		if (flags & WINDOW_FLAG_TRANSPARENT) sdlWindowFlags |= SDL_WINDOW_TRANSPARENT;

		#if !defined(EMSCRIPTEN) && !defined(LIME_SWITCH)
		SDL_SetHint (SDL_HINT_ANDROID_TRAP_BACK_BUTTON, "0");
		SDL_SetHint (SDL_HINT_MOUSE_FOCUS_CLICKTHROUGH, "1");
		SDL_SetHint (SDL_HINT_MOUSE_TOUCH_EVENTS, "0");
		SDL_SetHint (SDL_HINT_TOUCH_MOUSE_EVENTS, "1");
		#endif

		if (flags & WINDOW_FLAG_HARDWARE) {

			if (useVulkan) {

				sdlWindowFlags |= SDL_WINDOW_VULKAN;

			} else {

				sdlWindowFlags |= SDL_WINDOW_OPENGL;

			}

			if (flags & WINDOW_FLAG_ALLOW_HIGHDPI) {

				// SDL3 renamed SDL_WINDOW_ALLOW_HIGHDPI
				sdlWindowFlags |= SDL_WINDOW_HIGH_PIXEL_DENSITY;

			}

			SetPixelFormatAttributes (flags, useVulkan);

		}

		sdlWindow = CreateSDLWindow (title, width, height, sdlWindowFlags);

		#if defined (IPHONE) || defined (APPLETV)
		if (!useVulkan && sdlWindow && !SDL_GL_CreateContext (sdlWindow)) {

			SDL_DestroyWindow (sdlWindow);
			SDL_GL_SetAttribute (SDL_GL_CONTEXT_MAJOR_VERSION, 2);

			sdlWindow = CreateSDLWindow (title, width, height, sdlWindowFlags);

		}
		#endif

		if (!sdlWindow) {

			printf ("Could not create SDL window: %s.\n", SDL_GetError ());
			return;

		}

		#if defined (HX_WINDOWS) && !defined (HX_WINRT)
		TrackWindowProperties (sdlWindow);

		if ((flags & WINDOW_FLAG_TRANSPARENT) && !useVulkan) {

			EnableTransparentWindow (sdlWindow);

		}

		HINSTANCE handle = ::GetModuleHandle (nullptr);
		HICON icon = ::LoadIcon (handle, MAKEINTRESOURCE (1));

		if (icon != nullptr) {

			HWND hwnd = GetHWND (sdlWindow);

			if (hwnd) {

				#ifdef _WIN64
				::SetClassLongPtr (hwnd, GCLP_HICON, reinterpret_cast<LONG_PTR>(icon));
				#else
				::SetClassLong (hwnd, GCL_HICON, reinterpret_cast<LONG>(icon));
				#endif

			}

		}
		#endif

	if (!useVulkan) {

		// TPS/FPS split / async asset upload support: request GL object sharing.
		//
		// This defaults to 0, meaning any context created on another thread shares
		// nothing with the main one — so a worker can decode pixels but every texture
		// upload has to be handed back to the main thread. Requesting sharing lets a
		// context created while THIS one is current share textures/buffers with it.
		//
		// Harmless here: for the first context there is no current context to share
		// with, and SDL documents the attribute as a request drivers may ignore.
		// A worker still needs its own (second) context — see HAXE5-PATCHES.
		SDL_GL_SetAttribute (SDL_GL_SHARE_WITH_CURRENT_CONTEXT, 1);

		context = SDL_GL_CreateContext (sdlWindow);

			if (context && SDL_GL_MakeCurrent (sdlWindow, context)) {

				SetVSyncMode (requestedVSyncMode);

				OpenGLBindings::Init ();

				#ifndef LIME_GLES

				int version = 0;
				glGetIntegerv (GL_MAJOR_VERSION, &version);

				if (version == 0) {

					float versionScan = 0;
					sscanf ((const char*)glGetString (GL_VERSION), "%f", &versionScan);
					version = versionScan;

				}

				if (version < 2 && !strstr ((const char*)glGetString (GL_VERSION), "OpenGL ES")) {

					SDL_GL_DestroyContext (context);
					context = 0;

				}

				#elif defined(IPHONE) || defined(APPLETV)

				glGetIntegerv (GL_FRAMEBUFFER_BINDING, &OpenGLBindings::defaultFramebuffer);
				glGetIntegerv (GL_RENDERBUFFER_BINDING, &OpenGLBindings::defaultRenderbuffer);

				#endif

			} else {

				if (context) {

					SDL_GL_DestroyContext (context);

				}

				context = 0;

			}

		}

		if (!context && !useVulkan) {

			// software renderer fallback (SDL3 takes a renderer name instead of flags)
			sdlRenderer = SDL_CreateRenderer (sdlWindow, "software");

		}

		if (context || sdlRenderer || useVulkan) {

			((SDLApplication*)currentApplication)->RegisterWindow (this);

		} else {

			printf ("Could not create SDL renderer: %s.\n", SDL_GetError ());

		}

	}


	SDLWindow::~SDLWindow () {

		if (currentApplication) {

			((SDLApplication*)currentApplication)->UnregisterWindow (this);

		}

		if (customColorCursor) {

			SDL_DestroyCursor (customColorCursor);
			customColorCursor = 0;

		}

		if (sdlRenderer) {

			SDL_DestroyRenderer (sdlRenderer);
			sdlRenderer = 0;

		} else if (context) {

			if (SDL_GL_GetCurrentContext () == context) {

				SDL_GL_MakeCurrent (sdlWindow, NULL);

			}

			SDL_GL_DestroyContext (context);
			context = 0;

		}

		if (sdlWindow) {

			#if defined (HX_WINDOWS) && !defined (HX_WINRT)
			ClearWindowProperties (sdlWindow);
			#endif

			SDL_DestroyWindow (sdlWindow);
			sdlWindow = 0;

		}

	}


	void SDLWindow::Alert (const char* message, const char* title) {

		#if defined (HX_WINDOWS) && !defined (HX_WINRT)

		int count = 0;
		int speed = 0;
		bool stopOnForeground = true;

		HWND hwnd = GetHWND (sdlWindow);

		if (hwnd) {

			FLASHWINFO fi;
			fi.cbSize = sizeof (FLASHWINFO);
			fi.hwnd = hwnd;
			fi.dwFlags = stopOnForeground ? FLASHW_ALL | FLASHW_TIMERNOFG : FLASHW_ALL | FLASHW_TIMER;
			fi.uCount = count;
			fi.dwTimeout = speed;
			FlashWindowEx (&fi);

		}

		#endif

		if (message) {

			SDL_ShowSimpleMessageBox (SDL_MESSAGEBOX_INFORMATION, title, message, sdlWindow);

		}

	}


	void SDLWindow::Close () {

		if (sdlWindow) {

			if (currentApplication) {

				((SDLApplication*)currentApplication)->UnregisterWindow (this);

			}

			#if defined (HX_WINDOWS) && !defined (HX_WINRT)
			ClearWindowProperties (sdlWindow);
			#endif

			if (sdlRenderer) {

				SDL_DestroyRenderer (sdlRenderer);
				sdlRenderer = 0;

			} else if (context) {

				if (SDL_GL_GetCurrentContext () == context) {

					SDL_GL_MakeCurrent (sdlWindow, NULL);

				}

				SDL_GL_DestroyContext (context);
				context = 0;

			}

			SDL_DestroyWindow (sdlWindow);
			sdlWindow = 0;

		}

	}


	bool SDLWindow::SetVisible (bool visible) {

		if (visible) {

			SDL_ShowWindow (sdlWindow);

		} else {

			SDL_HideWindow (sdlWindow);

		}

		return !(SDL_GetWindowFlags (sdlWindow) & SDL_WINDOW_HIDDEN);

	}


	void SDLWindow::ContextFlip () {

		if (useVulkan) {

			return;

		}

		if (context && !sdlRenderer) {

			SDL_GL_SwapWindow (sdlWindow);

		} else if (sdlRenderer) {

			SDL_RenderPresent (sdlRenderer);

		}

	}


	int SDLWindow::GetVSyncInterval () const {

		return activeSwapInterval;

	}


	int SDLWindow::GetRequestedVSyncMode () const {

		return requestedVSyncMode;

	}


	double SDLWindow::GetRefreshRate () const {

		if (!sdlWindow) {

			return 60.0;

		}

		// windowed windows have no fullscreen mode; fall back to the desktop
		// mode of the display the window is on
		const SDL_DisplayMode* displayMode = SDL_GetWindowFullscreenMode (sdlWindow);

		if (displayMode && displayMode->refresh_rate > 0) {

			return displayMode->refresh_rate;

		}

		SDL_DisplayID displayID = SDL_GetDisplayForWindow (sdlWindow);

		if (displayID) {

			displayMode = SDL_GetDesktopDisplayMode (displayID);

			if (displayMode && displayMode->refresh_rate > 0) {

				return displayMode->refresh_rate;

			}

		}

		return 60.0;

	}


	uint64_t SDLWindow::CreateVulkanSurface (uintptr_t instance) {

		if (!useVulkan || !instance) {

			return 0;

		}

		VkSurfaceKHR surface = 0;
		// SDL3 adds an allocation-callbacks parameter and returns bool
		if (!SDL_Vulkan_CreateSurface (sdlWindow, (VkInstance)instance, NULL, &surface)) {

			return 0;

		}

		#if defined(__LP64__) || defined(_WIN64) || defined(__x86_64__) || defined(_M_X64) || defined(__ia64) || defined (_M_IA64) || defined(__aarch64__) || defined(__powerpc64__)
		return (uint64_t)(uintptr_t)surface;
		#else
		return (uint64_t)surface;
		#endif

	}


	void SDLWindow::GetVulkanDrawableSize (int* width, int* height) {

		if (!useVulkan) {

			if (width) *width = 0;
			if (height) *height = 0;
			return;

		}

		// SDL_Vulkan_GetDrawableSize was removed; pixel size is universal now
		SDL_GetWindowSizeInPixels (sdlWindow, width, height);

	}


	bool SDLWindow::GetVulkanInstanceExtensions (unsigned int* count, const char** names) {

		if (!useVulkan) {

			if (count) *count = 0;
			return false;

		}

		// SDL 3.4 returns a NULL-terminated list owned by SDL (do not free); keep the
		// two-call Lime ABI (query count first, then fill the caller buffer)
		Uint32 extensionCount = 0;
		const char* const* extensions = SDL_Vulkan_GetInstanceExtensions (&extensionCount);

		if (!extensions) {

			if (count) *count = 0;
			return false;

		}

		if (count) *count = extensionCount;

		if (names) {

			for (Uint32 i = 0; i < extensionCount; i++) {

				((const char**)names)[i] = extensions[i];

			}

		}

		return true;

	}


	void* SDLWindow::GetVulkanInstanceProcAddr () {

		if (!useVulkan) {

			return 0;

		}

		return (void*)SDL_Vulkan_GetVkGetInstanceProcAddr ();

	}


	bool SDLWindow::GetSafeArea (Rectangle* safeArea) {

		// SDL 3.2+ window safe area (display cutouts / rounded corners)
		if (!sdlWindow || !safeArea) {

			return false;

		}

		SDL_Rect rect;

		if (SDL_GetWindowSafeArea (sdlWindow, &rect)) {

			*safeArea = Rectangle (rect.x, rect.y, rect.w, rect.h);
			return true;

		}

		return false;

	}


	void SDLWindow::SetProgressState (int state) {

		// SDL 3.2.8+ taskbar/dock progress bar
		if (sdlWindow) {

			SDL_SetWindowProgressState (sdlWindow, (SDL_ProgressState)state);

		}

	}


	void SDLWindow::SetProgressValue (float value) {

		if (sdlWindow) {

			SDL_SetWindowProgressValue (sdlWindow, value);

		}

	}


	int SDLWindow::GetProgressState () const {

		if (sdlWindow) {

			return (int)SDL_GetWindowProgressState (sdlWindow);

		}

		return (int)SDL_PROGRESS_STATE_NONE;

	}


	float SDLWindow::GetProgressValue () const {

		if (sdlWindow) {

			return SDL_GetWindowProgressValue (sdlWindow);

		}

		return 0.0f;

	}


	void* SDLWindow::ContextLock (bool useCFFIValue) {

		if (sdlRenderer) {

			int width;
			int height;

			SDL_GetCurrentRenderOutputSize (sdlRenderer, &width, &height);

			if (width != contextWidth || height != contextHeight) {

				if (sdlTexture) {

					SDL_DestroyTexture (sdlTexture);

				}

				sdlTexture = SDL_CreateTexture (sdlRenderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STREAMING, width, height);

				contextWidth = width;
				contextHeight = height;

			}

			void *pixels;
			int pitch;

			if (useCFFIValue) {

				if (SDL_LockTexture (sdlTexture, NULL, &pixels, &pitch)) {

					value result = alloc_empty_object ();
					alloc_field (result, val_id ("width"), alloc_int (contextWidth));
					alloc_field (result, val_id ("height"), alloc_int (contextHeight));
					alloc_field (result, val_id ("pixels"), alloc_float ((uintptr_t)pixels));
					alloc_field (result, val_id ("pitch"), alloc_int (pitch));
					return result;

				} else {

					return alloc_null ();

				}

			} else {

				const int id_width = hl_hash_utf8 ("width");
				const int id_height = hl_hash_utf8 ("height");
				const int id_pixels = hl_hash_utf8 ("pixels");
				const int id_pitch = hl_hash_utf8 ("pitch");

				if (SDL_LockTexture (sdlTexture, NULL, &pixels, &pitch)) {

					vdynamic* result = (vdynamic*)hl_alloc_dynobj();
					hl_dyn_seti (result, id_width, &hlt_i32, contextWidth);
					hl_dyn_seti (result, id_height, &hlt_i32, contextHeight);
					hl_dyn_setd (result, id_pixels, (uintptr_t)pixels);
					hl_dyn_seti (result, id_pitch, &hlt_i32, pitch);
					return result;

				} else {

					return 0;

				}

			}

		} else {

			if (useCFFIValue) {

				return alloc_null ();

			} else {

				return 0;

			}

		}

	}


	void SDLWindow::ContextMakeCurrent () {

		if (useVulkan) {

			return;

		}

		if (sdlWindow && context) {

			SDL_GL_MakeCurrent (sdlWindow, context);

		}

	}


	void SDLWindow::ContextRelease () {

		if (useVulkan) {

			return;

		}

		// Drops the GL context on the *calling* thread only, so the render
		// thread can make it current there (lime.graphics.render.GLRenderThread).
		if (sdlWindow && context) {

			SDL_GL_MakeCurrent (sdlWindow, NULL);

		}

	}


	void SDLWindow::ContextUnlock () {

		if (sdlTexture) {

			SDL_UnlockTexture (sdlTexture);
			SDL_RenderClear (sdlRenderer);
			// SDL_RenderCopy was replaced by SDL_RenderTexture (float rects)
			SDL_RenderTexture (sdlRenderer, sdlTexture, NULL, NULL);

		}

	}


	void SDLWindow::Focus () {

		SDL_RaiseWindow (sdlWindow);

	}


	void* SDLWindow::GetContext () {

		if (useVulkan) {

			return sdlWindow;

		}

		return context;

	}


	const char* SDLWindow::GetContextType () {

		if (useVulkan) {

			return "vulkan";

		}

		if (context) {

			return "opengl";

		} else if (sdlRenderer) {

			const char* name = SDL_GetRendererName (sdlRenderer);

			if (name && strstr (name, "software")) {

				return "software";

			} else {

				return "opengl";

			}

		}

		return "none";

	}


	int SDLWindow::GetDisplay () {

		// SDL3 uses opaque display IDs; Lime exposes display indexes
		SDL_DisplayID displayID = SDL_GetDisplayForWindow (sdlWindow);
		int count = 0;
		SDL_DisplayID* displays = SDL_GetDisplays (&count);

		if (displays) {

			for (int i = 0; i < count; i++) {

				if (displays[i] == displayID) {

					SDL_free (displays);
					return i;

				}

			}

			SDL_free (displays);

		}

		return 0;

	}


	void SDLWindow::GetDisplayMode (DisplayMode* displayMode) {

		const SDL_DisplayMode* mode = SDL_GetWindowFullscreenMode (sdlWindow);

		if (!mode) {

			SDL_DisplayID displayID = SDL_GetDisplayForWindow (sdlWindow);

			if (displayID) {

				mode = SDL_GetDesktopDisplayMode (displayID);

			}

		}

		if (!mode) {

			return;

		}

		displayMode->width = mode->w;
		displayMode->height = mode->h;

		switch (mode->format) {

			case SDL_PIXELFORMAT_ARGB8888:

				displayMode->pixelFormat = ARGB32;
				break;

			case SDL_PIXELFORMAT_BGRA8888:
			case SDL_PIXELFORMAT_BGRX8888:

				displayMode->pixelFormat = BGRA32;
				break;

			default:

				displayMode->pixelFormat = RGBA32;

		}

		displayMode->refreshRate = mode->refresh_rate;

	}


	int SDLWindow::GetHeight () {

		int width;
		int height;

		SDL_GetWindowSize (sdlWindow, &width, &height);

		return height;

	}


	uint32_t SDLWindow::GetID () {

		return (uint32_t)SDL_GetWindowID (sdlWindow);

	}


	bool SDLWindow::GetMouseLock () {

		// SDL3 makes relative mouse mode per-window
		return SDL_GetWindowRelativeMouseMode (sdlWindow);

	}


	float SDLWindow::GetOpacity () {

		float opacity = SDL_GetWindowOpacity (sdlWindow);

		if (opacity < 0.0f) {

			return 1.0f;

		}

		return opacity;

	}


	double SDLWindow::GetScale () {

		// SDL3 pixel density works for GL, renderer and Vulkan alike
		float density = SDL_GetWindowPixelDensity (sdlWindow);

		if (density > 0.0f) {

			return density;

		}

		return 1;

	}


	bool SDLWindow::GetTextInputEnabled () {

		return SDL_TextInputActive (sdlWindow);

	}


	int SDLWindow::GetWidth () {

		int width;
		int height;

		SDL_GetWindowSize (sdlWindow, &width, &height);

		return width;

	}


	int SDLWindow::GetX () {

		int x;
		int y;

		SDL_GetWindowPosition (sdlWindow, &x, &y);

		return x;

	}


	int SDLWindow::GetY () {

		int x;
		int y;

		SDL_GetWindowPosition (sdlWindow, &x, &y);

		return y;

	}


	void SDLWindow::Move (int x, int y) {

		SDL_SetWindowPosition (sdlWindow, x, y);

	}


	void SDLWindow::ReadPixels (ImageBuffer *buffer, Rectangle *rect) {

		if (sdlRenderer) {

			SDL_Rect bounds = { 0, 0, 0, 0 };

			if (rect) {

				bounds.x = rect->x;
				bounds.y = rect->y;
				bounds.w = rect->width;
				bounds.h = rect->height;

			} else {

				SDL_GetWindowSize (sdlWindow, &bounds.w, &bounds.h);

			}

			buffer->Resize (bounds.w, bounds.h, 32);

			// SDL3: SDL_RenderReadPixels returns an SDL_Surface in the
			// renderer's native format, convert to the layout Lime expects
			SDL_Surface* surface = SDL_RenderReadPixels (sdlRenderer, &bounds);

			if (surface) {

				SDL_Surface* converted = surface;

				if (surface->format != SDL_PIXELFORMAT_ABGR8888) {

					converted = SDL_ConvertSurface (surface, SDL_PIXELFORMAT_ABGR8888);

				}

				if (converted) {

					int bytesPerRow = bounds.w * 4;
					int copyStride = converted->pitch < bytesPerRow ? converted->pitch : bytesPerRow;

					for (int y = 0; y < bounds.h; y++) {

						memcpy (buffer->data->buffer->b + (y * bytesPerRow), (Uint8*)converted->pixels + (y * converted->pitch), copyStride);

					}

					if (converted != surface) {

						SDL_DestroySurface (converted);

					}

				}

				SDL_DestroySurface (surface);

			}

		} else if (context) {

			// TODO

		}

	}


	void SDLWindow::Resize (int width, int height) {

		SDL_SetWindowSize (sdlWindow, width, height);

	}


	void SDLWindow::SetMinimumSize (int width, int height) {

		SDL_SetWindowMinimumSize (sdlWindow, width, height);

	}


	void SDLWindow::SetMaximumSize (int width, int height) {

		SDL_SetWindowMaximumSize (sdlWindow, width, height);

	}


	bool SDLWindow::SetBorderless (bool borderless) {

		SDL_SetWindowBordered (sdlWindow, !borderless);
		return borderless;

	}


	void SDLWindow::SetCursor (Cursor cursor) {

		if (cursor != currentCursor) {

			if (currentCursor == HIDDEN) {

				SDL_ShowCursor ();

			}

			switch (cursor) {

				case HIDDEN:

					SDL_HideCursor ();

				case CROSSHAIR:

					if (!SDLCursor::crosshairCursor) {

						SDLCursor::crosshairCursor = SDL_CreateSystemCursor (SDL_SYSTEM_CURSOR_CROSSHAIR);

					}

					SDL_SetCursor (SDLCursor::crosshairCursor);
					break;

				case MOVE:

					if (!SDLCursor::moveCursor) {

						// SDL2's SIZEALL is SDL_SYSTEM_CURSOR_MOVE in SDL3
						SDLCursor::moveCursor = SDL_CreateSystemCursor (SDL_SYSTEM_CURSOR_MOVE);

					}

					SDL_SetCursor (SDLCursor::moveCursor);
					break;

				case POINTER:

					if (!SDLCursor::pointerCursor) {

						// SDL2's HAND is SDL_SYSTEM_CURSOR_POINTER in SDL3
						SDLCursor::pointerCursor = SDL_CreateSystemCursor (SDL_SYSTEM_CURSOR_POINTER);

					}

					SDL_SetCursor (SDLCursor::pointerCursor);
					break;

				case RESIZE_NESW:

					if (!SDLCursor::resizeNESWCursor) {

						SDLCursor::resizeNESWCursor = SDL_CreateSystemCursor (SDL_SYSTEM_CURSOR_NESW_RESIZE);

					}

					SDL_SetCursor (SDLCursor::resizeNESWCursor);
					break;

				case RESIZE_NS:

					if (!SDLCursor::resizeNSCursor) {

						SDLCursor::resizeNSCursor = SDL_CreateSystemCursor (SDL_SYSTEM_CURSOR_NS_RESIZE);

					}

					SDL_SetCursor (SDLCursor::resizeNSCursor);
					break;

				case RESIZE_NWSE:

					if (!SDLCursor::resizeNWSECursor) {

						SDLCursor::resizeNWSECursor = SDL_CreateSystemCursor (SDL_SYSTEM_CURSOR_NWSE_RESIZE);

					}

					SDL_SetCursor (SDLCursor::resizeNWSECursor);
					break;

				case RESIZE_WE:

					if (!SDLCursor::resizeWECursor) {

						SDLCursor::resizeWECursor = SDL_CreateSystemCursor (SDL_SYSTEM_CURSOR_EW_RESIZE);

					}

					SDL_SetCursor (SDLCursor::resizeWECursor);
					break;

				case TEXT:

					if (!SDLCursor::textCursor) {

						// SDL2's IBEAM is SDL_SYSTEM_CURSOR_TEXT in SDL3
						SDLCursor::textCursor = SDL_CreateSystemCursor (SDL_SYSTEM_CURSOR_TEXT);

					}

					SDL_SetCursor (SDLCursor::textCursor);
					break;

				case WAIT:

					if (!SDLCursor::waitCursor) {

						SDLCursor::waitCursor = SDL_CreateSystemCursor (SDL_SYSTEM_CURSOR_WAIT);

					}

					SDL_SetCursor (SDLCursor::waitCursor);
					break;

				case WAIT_ARROW:

					if (!SDLCursor::waitArrowCursor) {

						// SDL2's WAITARROW is SDL_SYSTEM_CURSOR_PROGRESS in SDL3
						SDLCursor::waitArrowCursor = SDL_CreateSystemCursor (SDL_SYSTEM_CURSOR_PROGRESS);

					}

					SDL_SetCursor (SDLCursor::waitArrowCursor);
					break;

				case CUSTOM:

					// full-color cursor image set through SetCursorImage
					// (SDL_CreateColorCursor); fall back to nothing when no
					// image has been provided yet
					if (customColorCursor) {

						SDL_SetCursor (customColorCursor);

					}

					break;

				default:

					if (!SDLCursor::arrowCursor) {

						// SDL2's ARROW is SDL_SYSTEM_CURSOR_DEFAULT in SDL3
						SDLCursor::arrowCursor = SDL_CreateSystemCursor (SDL_SYSTEM_CURSOR_DEFAULT);

					}

					SDL_SetCursor (SDLCursor::arrowCursor);
					break;

			}

			currentCursor = cursor;

		}

	}


	void SDLWindow::SetCursorImage (ImageBuffer* imageBuffer) {

		if (customColorCursor) {

			SDL_DestroyCursor (customColorCursor);
			customColorCursor = 0;

		}

		if (imageBuffer && imageBuffer->data && imageBuffer->data->buffer) {

			// SDL_CreateColorCursor copies the pixels, so the ImageBuffer can
			// be released right after this call
			SDL_Surface* surface = SDL_CreateSurfaceFrom (imageBuffer->width, imageBuffer->height,
				SDL_PIXELFORMAT_RGBA8888, imageBuffer->data->buffer->b, imageBuffer->Stride ());

			if (surface) {

				customColorCursor = SDL_CreateColorCursor (surface, imageBuffer->width / 2, imageBuffer->height / 2);
				SDL_DestroySurface (surface);

				if (customColorCursor) {

					SDL_SetCursor (customColorCursor);
					currentCursor = CUSTOM;

				}

			}

		} else if (currentCursor == CUSTOM) {

			if (!SDLCursor::arrowCursor) {

				SDLCursor::arrowCursor = SDL_CreateSystemCursor (SDL_SYSTEM_CURSOR_DEFAULT);

			}

			SDL_SetCursor (SDLCursor::arrowCursor);
			currentCursor = DEFAULT;

		}

	}


	void SDLWindow::SetMouseRect (Rectangle* rect) {

		// SDL 3.2+ cursor confinement within window coordinates
		if (rect) {

			SDL_Rect bounds = { (int)rect->x, (int)rect->y, (int)rect->width, (int)rect->height };
			SDL_SetWindowMouseRect (sdlWindow, &bounds);

		} else {

			SDL_SetWindowMouseRect (sdlWindow, NULL);

		}

	}


	#if defined (HX_WINDOWS) && !defined (HX_WINRT)

	// undocumented but stable since Windows 10; loaded dynamically so no
	// import library is required
	typedef enum _ACCENT_STATE {
		ACCENT_DISABLED = 0,
		ACCENT_ENABLE_BLURBEHIND = 3,
		ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
	} ACCENT_STATE;

	typedef struct _ACCENT_POLICY {
		ACCENT_STATE AccentState;
		int AccentFlags;
		unsigned int GradientColor;
		int AnimationId;
	} ACCENT_POLICY;

	typedef struct _WINDOW_COMPOSITION_ATTRIBUTE_DATA {
		int Attrib;
		void* pvData;
		SIZE_T cbData;
	} WINDOW_COMPOSITION_ATTRIBUTE_DATA;

	typedef BOOL (WINAPI *SetWindowCompositionAttributeFunc) (HWND, const WINDOW_COMPOSITION_ATTRIBUTE_DATA*);

	static SetWindowCompositionAttributeFunc GetSetWindowCompositionAttribute () {

		static SetWindowCompositionAttributeFunc func = NULL;
		static bool failed = false;

		if (!func && !failed) {

			HMODULE user32 = GetModuleHandleW (L"user32.dll");
			func = user32 ? (SetWindowCompositionAttributeFunc)GetProcAddress (user32, "SetWindowCompositionAttribute") : NULL;

			if (!func) {

				failed = true;

			}

		}

		return func;

	}

	// REMOVED: the DwmExtendFrameIntoClientArea helper used to live here and
	// was called from SetBlurMode with margins of -1 across the board. That is
	// the Vista/7 "sheet of glass" technique; per the Windows docs it stopped
	// applying its blur effect in Windows 8, and its negative margins retag the
	// window as a DWM frame-extension window, which breaks the per-pixel alpha
	// compositing that SetWindowCompositionAttribute enables. Do not bring it
	// back for frost. The whole recipe on Windows 10/11 is the accent policy
	// alone: ACCENT_ENABLE_BLURBEHIND + AccentFlags 2 + a non-zero
	// GradientColor (0x01000000 baseline).
	// Do not add DwmSetWindowAttribute(DWMWA_NCRENDERING_POLICY) either - see
	// the note in EnableTransparentWindow. DWMNCRP_DISABLED (= 1) gives the
	// window a Windows 7 "Basic" frame.

	#endif

	void SDLWindow::SetBlurMode (int mode, int tint) {

		blurMode = mode;
		blurTint = tint;

		#if defined (HX_WINDOWS) && !defined (HX_WINRT)

		HWND hwnd = GetHWND (sdlWindow);

		if (!hwnd) return;

		SetWindowCompositionAttributeFunc setAttrib = GetSetWindowCompositionAttribute ();

		if (!setAttrib) {

			printf ("[lime-blur] SetWindowCompositionAttribute is unavailable on this system\n");
			return;

		}

		ACCENT_POLICY policy;
		memset (&policy, 0, sizeof (policy));

		// Do NOT touch DWMWA_NCRENDERING_POLICY here. DWMNCRENDERINGPOLICY is
		// { USEWINDOWSTYLE = 0, DISABLED = 1, ENABLED = 2 } and the value is a
		// trap: 1 (DISABLED) makes DWM stop drawing the non-client area, so a
		// bordered window gets the Windows 7 "Basic" classic frame - not what
		// anyone wants, and it does nothing for per-pixel alpha. There is no
		// evidence the policy is a precondition for DWM reading the window's
		// alpha either; the alpha path is opened by ACCENT_ENABLE_BLURBEHIND
		// below plus DwmEnableBlurBehindWindow at window creation.

		switch (blurMode) {

			case 1:
				policy.AccentState = ACCENT_ENABLE_BLURBEHIND;
				break;

			case 2:
				policy.AccentState = ACCENT_ENABLE_ACRYLICBLURBEHIND;
				break;

			default:
				policy.AccentState = ACCENT_DISABLED;
				break;

		}

		if (blurMode != 0) {

			// Lime tint is 0xAARRGGBB; the accent gradient color is 0xAABBGGRR
			unsigned int a = (blurTint >> 24) & 0xFF;
			unsigned int r = (blurTint >> 16) & 0xFF;
			unsigned int g = (blurTint >> 8) & 0xFF;
			unsigned int b = blurTint & 0xFF;

			// A fully zero GradientColor (alpha 0) makes the accent layer
			// degenerate and it can be dropped during composition. Avalonia's
			// Win10 path uses 0x01000000 - alpha 1, i.e. the faintest possible
			// tint - as the baseline, and so does this. A caller-supplied tint
			// is untouched: it only kicks in when it is non-zero.
			policy.GradientColor = (a << 24) | (b << 16) | (g << 8) | r;

			if (policy.GradientColor == 0) {

				policy.GradientColor = 0x01000000;

			}

			policy.AccentFlags = 2;

			// NOTE: do NOT call ExtendFrameIntoClientArea(-1,-1,-1,-1) here.
			// That is the Vista/7 "sheet of glass" recipe and the Windows docs
			// state it stops applying its blur effect from Windows 8 on; worse,
			// the negative margins retag the window as a DWM frame-extension
			// window and break the per-pixel alpha path that
			// SetWindowCompositionAttribute just enabled. The alpha channel is
			// switched on by the accent policy below (ACCENT_ENABLE_BLURBEHIND
			// is exactly "make DWM read this window's alpha channel"), and the
			// window was already flagged via DwmEnableBlurBehindWindow at
			// creation time by SDL_WINDOW_TRANSPARENT. Neither Avalonia nor the
			// X.Org XWin server - both known-good references - call
			// DwmExtendFrameIntoClientArea for this.

			if (context) {

				int alphaSize = 0;
				SDL_GL_GetAttribute (SDL_GL_ALPHA_SIZE, &alphaSize);

				if (alphaSize == 0) {

					printf ("[lime-blur] warning: the GL pixel format has no alpha channel; "
						"create the window with transparent=true for the blur to show\n");

				}

			}

		} else {

			// nothing to undo: the accent policy below switches to
			// ACCENT_DISABLED, which is the off switch for this mechanism

		}

		WINDOW_COMPOSITION_ATTRIBUTE_DATA data;
		memset (&data, 0, sizeof (data));
		data.Attrib = 19; // WCA_ACCENT_POLICY
		data.pvData = &policy;
		data.cbData = sizeof (policy);

		BOOL result = setAttrib (hwnd, &data);

		if (getenv ("LIME_DEBUG") != NULL) {

			printf ("[lime-blur] SetBlurMode(%d, 0x%08X): accent=%d result=%d\n", blurMode, blurTint, (int)policy.AccentState, (int)result);

		}

		#endif

	}


	void SDLWindow::SetDisplayMode (DisplayMode* displayMode) {

		// SDL3 requires a mode from SDL_GetFullscreenDisplayModes, so pick the
		// closest match for the requested size and refresh rate
		SDL_DisplayID displayID = SDL_GetDisplayForWindow (sdlWindow);
		int count = 0;
		SDL_DisplayMode** modes = SDL_GetFullscreenDisplayModes (displayID, &count);

		if (modes && count > 0) {

			const SDL_DisplayMode* best = modes[0];
			double bestScore = -1.0;

			for (int i = 0; i < count; i++) {

				const SDL_DisplayMode* mode = modes[i];
				double sizeDelta = fabs ((double)(mode->w - displayMode->width)) + fabs ((double)(mode->h - displayMode->height));
				double rateDelta = fabs ((double)mode->refresh_rate - displayMode->refreshRate);
				double score = 1000000.0 - sizeDelta * 100.0 - rateDelta;

				if (score > bestScore) {

					bestScore = score;
					best = mode;

				}

			}

			if (SDL_SetWindowFullscreenMode (sdlWindow, best)) {

				displayModeSet = true;

				if (SDL_GetWindowFlags (sdlWindow) & SDL_WINDOW_FULLSCREEN) {

					SDL_SetWindowFullscreen (sdlWindow, true);

				}

			}

			SDL_free (modes);

		}

	}


	bool SDLWindow::SetFullscreen (bool fullscreen) {

		// SDL3 merges the FULLSCREEN / FULLSCREEN_DESKTOP distinction into a
		// bool; the exclusive mode chosen via SetDisplayMode is kept for the
		// next time the window goes fullscreen
		SDL_SetWindowFullscreen (sdlWindow, fullscreen);
		return fullscreen;

	}


	void SDLWindow::SetIcon (ImageBuffer *imageBuffer) {

		// RGBA bytes + alpha in the top byte matches SDL_PIXELFORMAT_RGBA8888
		SDL_Surface *surface = SDL_CreateSurfaceFrom (imageBuffer->width, imageBuffer->height, SDL_PIXELFORMAT_RGBA8888, imageBuffer->data->buffer->b, imageBuffer->Stride ());

		if (surface) {

			SDL_SetWindowIcon (sdlWindow, surface);
			SDL_DestroySurface (surface);

		}

	}


	bool SDLWindow::SetMaximized (bool maximized) {

		if (maximized) {

			SDL_MaximizeWindow (sdlWindow);

		} else {

			SDL_RestoreWindow (sdlWindow);

		}

		return maximized;

	}


	bool SDLWindow::SetMinimized (bool minimized) {

		if (minimized) {

			SDL_MinimizeWindow (sdlWindow);

		} else {

			SDL_RestoreWindow (sdlWindow);

		}

		return minimized;

	}


	void SDLWindow::SetMouseLock (bool mouseLock) {

		SDL_SetWindowRelativeMouseMode (sdlWindow, mouseLock);

	}


	void SDLWindow::SetOpacity (float opacity) {

		SDL_SetWindowOpacity (sdlWindow, opacity);

	}


	bool SDLWindow::SetResizable (bool resizable) {

		#ifndef EMSCRIPTEN

		SDL_SetWindowResizable (sdlWindow, resizable);

		return (SDL_GetWindowFlags (sdlWindow) & SDL_WINDOW_RESIZABLE);

		#else

		return resizable;

		#endif

	}


	void SDLWindow::SetTextInputEnabled (bool enabled) {

		if (enabled) {

			SDL_StartTextInput (sdlWindow);

		} else {

			SDL_StopTextInput (sdlWindow);

		}

		#if defined (HX_WINDOWS) && !defined (HX_WINRT)

		// IME policy ("stuck IME" fix): SDL3 detaches the OS IME when a window
		// is created and re-attaches it in SDL_StartTextInput, but its
		// IME_Enable/IME_Disable are skipped for any window that is not the
		// first "main" window and until IME messages arrive, so the detach is
		// not always enforced. Lime re-enforces the DETACH here, so with text
		// input off the IME can never swallow game keys into a composition
		// window. Attaching is left to SDL3, which captured the window's
		// original IME context at creation (ImmAssociateContext(hwnd, NULL)
		// before that point would only see NULL and break text input).
		HWND hwnd = GetHWND (sdlWindow);

		if (hwnd && LoadImm32 ()) {

			imeAttached = enabled;

			if (!enabled) {

				AssociateIMEContext (hwnd, NULL);

			}

		}

		if (getenv ("LIME_DEBUG_IME") != NULL) {

			printf ("[lime-ime] setTextInputEnabled(%d): attached=%d context=0x%p\n",
				enabled ? 1 : 0, imeAttached ? 1 : 0, hwnd ? imeGetContext (hwnd) : NULL);

		}

		#endif

	}


	void SDLWindow::SetTextInputRect (Rectangle * rect) {

		SDL_Rect bounds = { 0, 0, 0, 0 };

		if (rect) {

			bounds.x = rect->x;
			bounds.y = rect->y;
			bounds.w = rect->width;
			bounds.h = rect->height;

		}

		// SDL_SetTextInputRect became window-scoped SDL_SetTextInputArea
		SDL_SetTextInputArea (sdlWindow, &bounds, 0);

	}


	void SDLWindow::SetVSyncMode (int vsyncMode) {

		requestedVSyncMode = vsyncMode;
		activeSwapInterval = 0;

		if (useVulkan) {

			switch (vsyncMode) {

				case 1:
					activeSwapInterval = 1;
					flags |= WINDOW_FLAG_VSYNC;
					break;

				case 2:
					activeSwapInterval = -1;
					flags |= WINDOW_FLAG_VSYNC;
					break;

				case 3:
					activeSwapInterval = 1;
					flags |= WINDOW_FLAG_VSYNC;
					break;

				default:
					flags &= ~WINDOW_FLAG_VSYNC;
					break;

			}

			return;

		}

		if (!sdlWindow || !context || sdlRenderer) {

			flags &= ~WINDOW_FLAG_VSYNC;
			return;

		}

		SDL_Window* oldWindow = SDL_GL_GetCurrentWindow ();
		SDL_GLContext oldContext = SDL_GL_GetCurrentContext ();
		bool restoreContext = (oldWindow != sdlWindow || oldContext != context);

		if (restoreContext) {

			SDL_GL_MakeCurrent (sdlWindow, context);

		}

		switch (vsyncMode) {

			case 1:

				if (SDL_GL_SetSwapInterval (1)) {

					activeSwapInterval = 1;

				}

				break;

			case 2:
			case 3:

				if (SDL_GL_SetSwapInterval (-1)) {

					activeSwapInterval = -1;

				} else if (SDL_GL_SetSwapInterval (1)) {

					activeSwapInterval = 1;

				}

				break;

			default:

				SDL_GL_SetSwapInterval (0);
				activeSwapInterval = 0;
				break;

		}

		if (activeSwapInterval == 0) {

			SDL_GL_SetSwapInterval (0);
			flags &= ~WINDOW_FLAG_VSYNC;

		} else {

			flags |= WINDOW_FLAG_VSYNC;

		}

		if (restoreContext && oldWindow && oldContext) {

			SDL_GL_MakeCurrent (oldWindow, oldContext);

		}

	}


	const char* SDLWindow::SetTitle (const char* title) {

		SDL_SetWindowTitle (sdlWindow, title);

		return title;

	}


	bool SDLWindow::SetAlwaysOnTop (bool alwaysOnTop) {

		SDL_SetWindowAlwaysOnTop (sdlWindow, alwaysOnTop);
		return alwaysOnTop;

	}


	void SDLWindow::WarpMouse (int x, int y) {

		SDL_WarpMouseInWindow (sdlWindow, x, y);

	}


	Window* CreateWindow (Application* application, int width, int height, int flags, const char* title) {

		SDLWindow* window = new SDLWindow (application, width, height, flags, title);

		if (!window->sdlWindow) {

			delete window;
			return 0;

		}

		return window;

	}


}
