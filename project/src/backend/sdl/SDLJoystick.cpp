#include "SDLJoystick.h"


namespace lime {


	static SDL_Joystick* accelerometer = 0;
	static SDL_JoystickID accelerometerID = 0;
	std::map<SDL_JoystickID, SDL_Joystick*> joysticks = std::map<SDL_JoystickID, SDL_Joystick*> ();


	bool SDLJoystick::Connect (SDL_JoystickID id) {

		// SDL3 reports the joystick instance id directly in connect events,
		// so there is no separate device index to translate anymore.
		if (id != accelerometerID && joysticks.find (id) == joysticks.end ()) {

			SDL_Joystick* joystick = SDL_OpenJoystick (id);

			if (joystick) {

				joysticks[id] = joystick;
				return true;

			}

		}

		return false;

	}


	bool SDLJoystick::Disconnect (SDL_JoystickID id) {

		if (joysticks.find (id) != joysticks.end ()) {

			SDL_Joystick* joystick = joysticks[id];
			SDL_CloseJoystick (joystick);
			joysticks.erase (id);
			return true;

		}

		return false;

	}


	void SDLJoystick::Init () {

		#if defined(IPHONE) || defined(ANDROID) || defined(TVOS)
		int count = 0;
		SDL_JoystickID* ids = SDL_GetJoysticks (&count);

		if (ids) {

			for (int i = 0; i < count; i++) {

				const char* name = SDL_GetJoystickNameForID (ids[i]);

				if (name && strstr (name, "Accelerometer")) {

					accelerometer = SDL_OpenJoystick (ids[i]);
					accelerometerID = ids[i];

				}

			}

			SDL_free (ids);

		}
		#endif

	}


	bool SDLJoystick::IsAccelerometer (SDL_JoystickID id) {

		return (accelerometerID != 0 && id == accelerometerID);

	}


	const char* Joystick::GetDeviceGUID (int id) {

		char* guid = new char[64];
		SDL_JoystickID joystickID = (SDL_JoystickID)id;

		if (joysticks.find (joystickID) != joysticks.end ()) {

			SDL_GUIDToString (SDL_GetJoystickGUID (joysticks[joystickID]), guid, 64);

		} else {

			guid[0] = '\0';

		}

		return guid;

	}


	const char* Joystick::GetDeviceName (int id) {

		std::map<SDL_JoystickID, SDL_Joystick*>::iterator it = joysticks.find ((SDL_JoystickID)id);

		if (it != joysticks.end ()) {

			return SDL_GetJoystickName (it->second);

		}

		return nullptr;

	}


	int Joystick::GetNumAxes (int id) {

		std::map<SDL_JoystickID, SDL_Joystick*>::iterator it = joysticks.find ((SDL_JoystickID)id);

		if (it != joysticks.end ()) {

			return SDL_GetNumJoystickAxes (it->second);

		}

		return 0;

	}


	int Joystick::GetNumButtons (int id) {

		std::map<SDL_JoystickID, SDL_Joystick*>::iterator it = joysticks.find ((SDL_JoystickID)id);

		if (it != joysticks.end ()) {

			return SDL_GetNumJoystickButtons (it->second);

		}

		return 0;

	}


	int Joystick::GetNumHats (int id) {

		std::map<SDL_JoystickID, SDL_Joystick*>::iterator it = joysticks.find ((SDL_JoystickID)id);

		if (it != joysticks.end ()) {

			return SDL_GetNumJoystickHats (it->second);

		}

		return 0;

	}


}
