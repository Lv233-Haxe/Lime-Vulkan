#ifndef LIME_SDL_GAMEPAD_H
#define LIME_SDL_GAMEPAD_H


#include <SDL3/SDL.h>
#include <ui/Gamepad.h>
#include <map>


namespace lime {


	class SDLGamepad {

		public:

			// SDL3: gamepad connect/disconnect events carry the joystick
			// instance id directly, so Connect/Disconnect take SDL_JoystickID.
			static bool Connect (SDL_JoystickID id);
			static bool Disconnect (SDL_JoystickID id);

	};


}


#endif
