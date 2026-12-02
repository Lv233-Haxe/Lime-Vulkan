#include "SDLGamepad.h"


namespace lime {


	std::map<SDL_JoystickID, SDL_Gamepad*> gamepads = std::map<SDL_JoystickID, SDL_Gamepad*> ();


	bool SDLGamepad::Connect (SDL_JoystickID id) {

		// In SDL3 the gamepad connect event carries the joystick instance id,
		// so SDL_IsGamepad + SDL_OpenGamepad can be used directly.
		if (!SDL_IsGamepad (id))
			return false;

		if (gamepads.find (id) != gamepads.end ())
			return true;

		SDL_Gamepad *gamepad = SDL_OpenGamepad (id);

		if (gamepad == nullptr)
			return false;

		gamepads[id] = gamepad;

		return true;

	}


	bool SDLGamepad::Disconnect (SDL_JoystickID id) {

		auto it = gamepads.find (id);
		if (it == gamepads.end ())
			return false;

		SDL_CloseGamepad (it->second);
		gamepads.erase (id);

		return true;

	}


	void Gamepad::AddMapping (const char* content) {

		SDL_AddGamepadMapping (content);

	}


	const char* Gamepad::GetDeviceGUID (int id) {

		auto it = gamepads.find ((SDL_JoystickID)id);
		if (it == gamepads.end ())
			return nullptr;

		SDL_Joystick* joystick = SDL_GetGamepadJoystick (it->second);
		if (joystick == nullptr)
			return nullptr;

		char* guid = new char[64];
		SDL_GUIDToString (SDL_GetJoystickGUID (joystick), guid, 64);
		return guid;

	}


	const char* Gamepad::GetDeviceName (int id) {

		auto it = gamepads.find ((SDL_JoystickID)id);
		if (it == gamepads.end ())
			return nullptr;

		return SDL_GetGamepadName (it->second);

	}


	void Gamepad::Rumble (int id, double lowFrequencyRumble, double highFrequencyRumble, int duration) {

		auto it = gamepads.find ((SDL_JoystickID)id);
		if (it == gamepads.end ())
			return;

		if (lowFrequencyRumble < 0.0)
			lowFrequencyRumble = 0.0;
		else if (lowFrequencyRumble > 1.0)
			lowFrequencyRumble = 1.0;

		if (highFrequencyRumble < 0.0)
			highFrequencyRumble = 0.0;
		else if (highFrequencyRumble > 1.0)
			highFrequencyRumble = 1.0;

		SDL_RumbleGamepad (it->second, (Uint16)(lowFrequencyRumble * 0xFFFF), (Uint16)(highFrequencyRumble * 0xFFFF), duration);

	}


	void Gamepad::RumbleTriggers (int id, double leftTrigger, double rightTrigger, int duration) {

		// SDL3 trigger rumble (SDL_RumbleGamepadTriggers), exposed as a new Lime API.
		auto it = gamepads.find ((SDL_JoystickID)id);
		if (it == gamepads.end ())
			return;

		if (leftTrigger < 0.0)
			leftTrigger = 0.0;
		else if (leftTrigger > 1.0)
			leftTrigger = 1.0;

		if (rightTrigger < 0.0)
			rightTrigger = 0.0;
		else if (rightTrigger > 1.0)
			rightTrigger = 1.0;

		SDL_RumbleGamepadTriggers (it->second, (Uint16)(leftTrigger * 0xFFFF), (Uint16)(rightTrigger * 0xFFFF), duration);

	}


	void Gamepad::SetLED (int id, int red, int green, int blue) {

		// SDL3 gamepad LED control (SDL_SetGamepadLED), exposed as a new Lime API.
		auto it = gamepads.find ((SDL_JoystickID)id);
		if (it == gamepads.end ())
			return;

		SDL_SetGamepadLED (it->second, (Uint8)red, (Uint8)green, (Uint8)blue);

	}


}
