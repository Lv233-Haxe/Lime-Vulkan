#include <system/CFFI.h>
#include <system/CFFIPointer.h>
#include <system/System.h>
#include <graphics/ImageBuffer.h>
#include <ui/Window.h>
#include <ui/Gamepad.h>


/*

	SDL3 new-feature bindings for Lime (SDL3 upgrade).

	Exposes capabilities that SDL2 did not have:

	- Taskbar/dock progress bar   (SDL_SetWindowProgressState / SDL_SetWindowProgressValue, SDL 3.2.8+)
	- Window safe area            (SDL_GetWindowSafeArea)
	- Gamepad trigger rumble      (SDL_RumbleGamepadTriggers)
	- Gamepad LED control         (SDL_SetGamepadLED)
	- System theme                (SDL_GetSystemTheme, SDL 3.2+)
	- Tablet detection            (SDL_IsTablet, SDL 3.2+)
	- Cursor confinement          (SDL_SetWindowMouseRect, SDL 3.2+)
	- Custom color cursor         (SDL_CreateColorCursor)

*/


namespace lime {


	// Window progress state


	void lime_window_set_progress_state (value window, int state) {

		Window* targetWindow = (Window*)val_data (window);
		targetWindow->SetProgressState (state);

	}


	HL_PRIM void HL_NAME(hl_window_set_progress_state) (HL_CFFIPointer* window, int state) {

		Window* targetWindow = (Window*)window->ptr;
		targetWindow->SetProgressState (state);

	}


	void lime_window_set_progress_value (value window, double value) {

		Window* targetWindow = (Window*)val_data (window);
		targetWindow->SetProgressValue ((float)value);

	}


	HL_PRIM void HL_NAME(hl_window_set_progress_value) (HL_CFFIPointer* window, double value) {

		Window* targetWindow = (Window*)window->ptr;
		targetWindow->SetProgressValue ((float)value);

	}


	int lime_window_get_progress_state (value window) {

		Window* targetWindow = (Window*)val_data (window);
		return targetWindow->GetProgressState ();

	}


	HL_PRIM int HL_NAME(hl_window_get_progress_state) (HL_CFFIPointer* window) {

		Window* targetWindow = (Window*)window->ptr;
		return targetWindow->GetProgressState ();

	}


	double lime_window_get_progress_value (value window) {

		Window* targetWindow = (Window*)val_data (window);
		return targetWindow->GetProgressValue ();

	}


	HL_PRIM double HL_NAME(hl_window_get_progress_value) (HL_CFFIPointer* window) {

		Window* targetWindow = (Window*)window->ptr;
		return targetWindow->GetProgressValue ();

	}


	// Window safe area


	value lime_window_get_safe_area (value window) {

		Window* targetWindow = (Window*)val_data (window);
		Rectangle safeArea;

		if (!targetWindow->GetSafeArea (&safeArea)) {

			safeArea = Rectangle (0, 0, targetWindow->GetWidth (), targetWindow->GetHeight ());

		}

		value result = alloc_empty_object ();
		alloc_field (result, val_id ("x"), alloc_int (safeArea.x));
		alloc_field (result, val_id ("y"), alloc_int (safeArea.y));
		alloc_field (result, val_id ("width"), alloc_int (safeArea.width));
		alloc_field (result, val_id ("height"), alloc_int (safeArea.height));
		return result;

	}


	HL_PRIM vdynamic* HL_NAME(hl_window_get_safe_area) (HL_CFFIPointer* window) {

		Window* targetWindow = (Window*)window->ptr;
		Rectangle safeArea;

		if (!targetWindow->GetSafeArea (&safeArea)) {

			safeArea = Rectangle (0, 0, targetWindow->GetWidth (), targetWindow->GetHeight ());

		}

		const int id_x = hl_hash_utf8 ("x");
		const int id_y = hl_hash_utf8 ("y");
		const int id_width = hl_hash_utf8 ("width");
		const int id_height = hl_hash_utf8 ("height");

		vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
		hl_dyn_seti (result, id_x, &hlt_i32, safeArea.x);
		hl_dyn_seti (result, id_y, &hlt_i32, safeArea.y);
		hl_dyn_seti (result, id_width, &hlt_i32, safeArea.width);
		hl_dyn_seti (result, id_height, &hlt_i32, safeArea.height);
		return result;

	}


	// Gamepad trigger rumble and LED


	void lime_gamepad_rumble_triggers (int id, double leftTrigger, double rightTrigger, int duration) {

		Gamepad::RumbleTriggers (id, leftTrigger, rightTrigger, duration);

	}

	HL_PRIM void HL_NAME(hl_gamepad_rumble_triggers) (int id, double leftTrigger, double rightTrigger, int duration) {

		Gamepad::RumbleTriggers (id, leftTrigger, rightTrigger, duration);

	}


	void lime_gamepad_set_led (int id, int red, int green, int blue) {

		Gamepad::SetLED (id, red, green, blue);

	}


	HL_PRIM void HL_NAME(hl_gamepad_set_led) (int id, int red, int green, int blue) {

		Gamepad::SetLED (id, red, green, blue);

	}


	// System theme and tablet detection (SDL 3.2+)


	int lime_system_get_theme () {

		return System::GetSystemTheme ();

	}


	HL_PRIM int HL_NAME(hl_system_get_theme) () {

		return System::GetSystemTheme ();

	}


	bool lime_system_is_tablet () {

		return System::IsTablet ();

	}


	HL_PRIM bool HL_NAME(hl_system_is_tablet) () {

		return System::IsTablet ();

	}


	// Cursor confinement (SDL_SetWindowMouseRect)


	void lime_window_set_mouse_rect (value window, value rect) {

		Window* targetWindow = (Window*)val_data (window);

		if (val_is_null (rect)) {

			targetWindow->SetMouseRect (0);
			return;

		}

		Rectangle _rect = Rectangle (rect);
		targetWindow->SetMouseRect (&_rect);

	}


	HL_PRIM void HL_NAME(hl_window_set_mouse_rect) (HL_CFFIPointer* window, Rectangle* rect) {

		Window* targetWindow = (Window*)window->ptr;
		targetWindow->SetMouseRect (rect);

	}


	// Custom color cursor (SDL_CreateColorCursor)


	void lime_window_set_cursor_image (value window, value buffer) {

		Window* targetWindow = (Window*)val_data (window);

		if (val_is_null (buffer)) {

			targetWindow->SetCursorImage (0);
			return;

		}

		ImageBuffer imageBuffer = ImageBuffer (buffer);
		targetWindow->SetCursorImage (&imageBuffer);

	}


	HL_PRIM void HL_NAME(hl_window_set_cursor_image) (HL_CFFIPointer* window, ImageBuffer* buffer) {

		Window* targetWindow = (Window*)window->ptr;
		targetWindow->SetCursorImage (buffer);

	}


	// Window backdrop blur / acrylic (SetWindowCompositionAttribute, Windows)


	void lime_window_set_blur (value window, int mode, int tint) {

		Window* targetWindow = (Window*)val_data (window);
		targetWindow->SetBlurMode (mode, tint);

	}


	HL_PRIM void HL_NAME(hl_window_set_blur) (HL_CFFIPointer* window, int mode, int tint) {

		Window* targetWindow = (Window*)window->ptr;
		targetWindow->SetBlurMode (mode, tint);

	}


	// HL signature type codes (mirrors ExternalInterface.cpp)
	#define _TCFFIPOINTER _DYN
	#define _TBYTES "B"
	#define _TRECTANGLE _OBJ (_F64 _F64 _F64 _F64)
	#define _TARRAYBUFFER _TBYTES
	#define _TARRAYBUFFERVIEW _OBJ (_I32 _TARRAYBUFFER _I32 _I32 _I32 _I32)
	#define _TIMAGEBUFFER _OBJ (_I32 _TARRAYBUFFERVIEW _I32 _I32 _BOOL _BOOL _I32 _DYN _DYN _DYN _DYN _DYN _DYN)

	DEFINE_PRIME2v (lime_window_set_progress_state);
	DEFINE_PRIME2v (lime_window_set_progress_value);
	DEFINE_PRIME1 (lime_window_get_progress_state);
	DEFINE_PRIME1 (lime_window_get_progress_value);
	DEFINE_PRIME1 (lime_window_get_safe_area);
	DEFINE_PRIME4v (lime_gamepad_rumble_triggers);
	DEFINE_PRIME4v (lime_gamepad_set_led);
	DEFINE_PRIME0 (lime_system_get_theme);
	DEFINE_PRIME0 (lime_system_is_tablet);
	DEFINE_PRIME2v (lime_window_set_mouse_rect);
	DEFINE_PRIME2v (lime_window_set_cursor_image);
	DEFINE_PRIME3v (lime_window_set_blur);

	DEFINE_HL_PRIM (_VOID, hl_window_set_progress_state, _TCFFIPOINTER _I32);
	DEFINE_HL_PRIM (_VOID, hl_window_set_progress_value, _TCFFIPOINTER _F64);
	DEFINE_HL_PRIM (_I32, hl_window_get_progress_state, _TCFFIPOINTER);
	DEFINE_HL_PRIM (_F64, hl_window_get_progress_value, _TCFFIPOINTER);
	DEFINE_HL_PRIM (_DYN, hl_window_get_safe_area, _TCFFIPOINTER);
	DEFINE_HL_PRIM (_VOID, hl_gamepad_rumble_triggers, _I32 _F64 _F64 _I32);
	DEFINE_HL_PRIM (_VOID, hl_gamepad_set_led, _I32 _I32 _I32 _I32);
	DEFINE_HL_PRIM (_I32, hl_system_get_theme, _NO_ARG);
	DEFINE_HL_PRIM (_BOOL, hl_system_is_tablet, _NO_ARG);
	DEFINE_HL_PRIM (_VOID, hl_window_set_mouse_rect, _TCFFIPOINTER _TRECTANGLE);
	DEFINE_HL_PRIM (_VOID, hl_window_set_cursor_image, _TCFFIPOINTER _TIMAGEBUFFER);
	DEFINE_HL_PRIM (_VOID, hl_window_set_blur, _TCFFIPOINTER _I32 _I32);


}
