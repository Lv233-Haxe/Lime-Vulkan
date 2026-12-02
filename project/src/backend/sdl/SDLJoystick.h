#ifndef LIME_SDL_JOYSTICK_H
#define LIME_SDL_JOYSTICK_H


#include <SDL3/SDL.h>
#include <map>
#include <string.h>
#include <ui/Joystick.h>


namespace lime {


	class SDLJoystick {

		public:

			static bool Connect (SDL_JoystickID id);
			static bool Disconnect (SDL_JoystickID id);
			static void Init ();
			static bool IsAccelerometer (SDL_JoystickID id);

	};


}


#endif
