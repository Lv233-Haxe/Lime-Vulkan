#include "SDLApplication.h"
#include "SDLGamepad.h"
#include "SDLJoystick.h"
#include <algorithm>
#include <system/System.h>

#ifdef HX_MACOS
#include <CoreFoundation/CoreFoundation.h>
#endif

#ifdef EMSCRIPTEN
#include "emscripten.h"
#endif

#if defined(HX_WINDOWS) && !defined(HX_WINRT)
#include <windows.h>
#endif

namespace lime
{

	AutoGCRoot *Application::callback = 0;
	SDLApplication *SDLApplication::currentApplication = 0;

	const int analogAxisDeadZone = 1000;

	// TPS/FPS split support. Once the draw rate exceeds ~500 fps the frame period
	// drops below 2 ms, and ApplyMainLoopSettings() switches the loop to a pure
	// spin wait (`busyWaitOnly`). Spinning is correct for pacing but pegs a core
	// with SDL_PumpEvents() calls, which starves the audio / network / GC threads
	// an online game depends on. While more than this much of the wait is left,
	// yield instead; the tail below it stays tight so the deadline is not missed.
	// TPS/FPS split support: at high draw rates the spin loop below can iterate thousands
	// of times per second, and every iteration used to pump the whole SDL event queue.
	// Throttle the pump to at most once per this interval (sub-millisecond, so input
	// latency is unaffected); PeepEvents still drains whatever has already been queued.
	const double eventPumpIntervalMs = 0.25;

	const double spinYieldThresholdMs = 0.05;

	std::map<int, std::map<int, int>> gamepadsAxisMap;
	bool inBackground = false;

	// getenv() scans the environment block on Windows; cache the result once instead
	// of querying it on every frame and every event
	static bool limeDebugEnvResolved = false;
	static bool limeDebugEnvEnabled = false;

	inline static bool LimeDebugEnabled () {

		if (!limeDebugEnvResolved) {
			limeDebugEnvResolved = true;
			limeDebugEnvEnabled = getenv ("LIME_DEBUG") != NULL;
		}
		return limeDebugEnvEnabled;

	}

	static SDL_AtomicInt s_waitEventBlocking;
#if defined(HX_WINDOWS) && !defined(HX_WINRT)
	static SDL_AtomicInt s_nativeModalLoopDepth;
	static SDL_AtomicInt s_inModalEventWatch;
#endif

	SDLApplication::SDLApplication()
	{

		allowBusyWait = true;
		busyWaitOnly = false;
		currentUpdate = 0.0;
		displayRefreshRate = 60.0;
		initFlags = SDL_INIT_VIDEO | SDL_INIT_GAMEPAD | SDL_INIT_JOYSTICK;
		firstTime = true;
#if defined(LIME_MOJOAL)
		initFlags |= SDL_INIT_AUDIO;
#endif

		// SDL3 app metadata (used by Wayland, dialogs and debuggers); values are
		// refined by SDLWindow when the first window is created.
		SDL_SetAppMetadata ("Lime Application", "1.0.0", "org.openfl.lime");

		if (!SDL_Init(initFlags))
		{

			printf("Could not initialize SDL: %s.\n", SDL_GetError());
		}

		SDL_SetLogPriority(SDL_LOG_CATEGORY_APPLICATION, SDL_LOG_PRIORITY_WARN);

		currentApplication = this;
#if defined(HX_WINDOWS) && !defined(HX_WINRT)
		mainThreadID = SDL_GetCurrentThreadID();
		pendingResizeDispatchSkips = 0;
		pendingWatchRenderSkips = 0;
#endif

		framePeriod = 1000.0 / 60.0;
		lastUpdate = 0.0;
		lastSleepCalibration = 0;
		logicFramePeriod = 0.0;
		logicRequestedFrameRate = 0.0;
		nextLogicUpdate = 0.0;
		nextUpdate = 0.0;
		performanceFrequency = SDL_GetPerformanceFrequency();
		realVSyncActive = false;
		requestedBusyWaitMode = MAIN_LOOP_BUSY_WAIT_AUTO;
		requestedFrameRate = 60.0;
		requestedProfile = MAIN_LOOP_PROFILE_BALANCED;
		requestedTimePrecisionMode = MAIN_LOOP_TIME_PRECISION_AUTO;
		requestedUncapMode = MAIN_LOOP_UNCAP_OFF;
		requestedVSyncMode = MAIN_LOOP_VSYNC_OFF;
		schedulerUnthrottled = false;
		sleepGuardMs = 2.0;
		useDisplayDrivenFallback = false;
		useHighResolutionTimer = false;

		ApplicationEvent applicationEvent;
		ClipboardEvent clipboardEvent;
		DropEvent dropEvent;
		GamepadEvent gamepadEvent;
		JoystickEvent joystickEvent;
		KeyEvent keyEvent;
		MouseEvent mouseEvent;
		OrientationEvent orientationEvent;
		RenderEvent renderEvent;
		SensorEvent sensorEvent;
		TextEvent textEvent;
		TouchEvent touchEvent;
		WindowEvent windowEvent;

		SDL_SetEventEnabled(SDL_EVENT_DROP_FILE, true);
		SDLJoystick::Init();
#if defined(HX_WINDOWS) && !defined(HX_WINRT)
		SDL_SetAtomicInt(&s_nativeModalLoopDepth, 0);
		SDL_SetAtomicInt(&s_inModalEventWatch, 0);
		SDL_SetAtomicInt(&s_waitEventBlocking, 0);
		SDL_AddEventWatch(ModalEventWatch, this);
		// SDL3: receive raw window messages (WM_SIZING, WM_SIZE, WM_ENTERSIZEMOVE)
		// through SDL_SetWindowsMessageHook instead of subclassing the WndProc.
		SDL_SetWindowsMessageHook(WindowsMessageHook, this);
#endif

#ifdef HX_MACOS
		CFURLRef resourcesURL = CFBundleCopyResourcesDirectoryURL(CFBundleGetMainBundle());
		char path[PATH_MAX];

		if (CFURLGetFileSystemRepresentation(resourcesURL, TRUE, (UInt8 *)path, PATH_MAX))
		{

			chdir(path);
		}

		CFRelease(resourcesURL);
#endif
	}

	void SDLApplication::AdvanceNextUpdate(double now, bool dispatchedUpdate)
	{

		// render pacing: unchanged from the legacy scheduler
		if (schedulerUnthrottled || framePeriod <= 0.0)
		{
			nextUpdate = now;
		}
		else
		{
			nextUpdate += framePeriod;
			while (nextUpdate <= now)
			{
				nextUpdate += framePeriod;
			}
		}

		// logic pacing: only maintained when the logic tick is decoupled
		if (logicFramePeriod > 0.0)
		{
			if (dispatchedUpdate)
			{
				nextLogicUpdate += logicFramePeriod;
				while (nextLogicUpdate <= now)
				{
					nextLogicUpdate += logicFramePeriod;
				}
			}
		}
		else
		{
			nextLogicUpdate = nextUpdate;
		}
	}

	void SDLApplication::ApplyMainLoopSettings()
	{

		double clampedFrameRate = requestedFrameRate;
		if (clampedFrameRate > 0.0 && clampedFrameRate > 10000.0)
			clampedFrameRate = 10000.0;

		displayRefreshRate = GetDisplayRefreshRate();
		if (displayRefreshRate <= 0.0)
			displayRefreshRate = 60.0;

		realVSyncActive = false;
		for (std::vector<SDLWindow*>::const_iterator iter = windows.begin (); iter != windows.end (); ++iter)
		{
			if (*iter && (*iter)->GetVSyncInterval () != 0)
			{
				realVSyncActive = true;
				break;
			}
		}

		useDisplayDrivenFallback = false;
		schedulerUnthrottled = false;

		bool hasExplicitFrameRate = (clampedFrameRate > 0.0);
		double effectiveFrameRate = hasExplicitFrameRate ? clampedFrameRate : 1.0;

		if (requestedUncapMode == MAIN_LOOP_UNCAP_SOFT || requestedUncapMode == MAIN_LOOP_UNCAP_HARD)
		{
			schedulerUnthrottled = true;
		}
		else if (realVSyncActive && hasExplicitFrameRate && clampedFrameRate >= displayRefreshRate)
		{
			schedulerUnthrottled = true;
		}
		else if (requestedVSyncMode == MAIN_LOOP_VSYNC_AUTO && !realVSyncActive && hasExplicitFrameRate && clampedFrameRate >= displayRefreshRate)
		{
			useDisplayDrivenFallback = true;
			effectiveFrameRate = displayRefreshRate;
		}

		framePeriod = 1000.0 / effectiveFrameRate;

		// TPS/FPS split: clamp the logic rate the same way as the render rate.
		// rate <= 0 keeps the logic tick glued to the render tick (legacy mode).
		double clampedLogicRate = logicRequestedFrameRate;
		if (clampedLogicRate < 0.0)
			clampedLogicRate = 0.0;
		if (clampedLogicRate > 10000.0)
			clampedLogicRate = 10000.0;
		logicFramePeriod = (clampedLogicRate > 0.0) ? (1000.0 / clampedLogicRate) : 0.0;

		switch (requestedTimePrecisionMode)
		{
			case MAIN_LOOP_TIME_PRECISION_MILLISECOND:
				useHighResolutionTimer = false;
				break;

			case MAIN_LOOP_TIME_PRECISION_HIGH_RESOLUTION:
				useHighResolutionTimer = true;
				break;

			default:
				// TPS/FPS split support: millisecond-granularity ticks cannot pace a
				// rate that outruns the display. The old `> 1000.0` test meant a
				// requested 1000 fps was still paced off SDL_GetTicks() (1 ms steps),
				// which is exactly the jitter a decoupled render loop shows. Switch to
				// the high-resolution counter as soon as we aim above the refresh rate.
				useHighResolutionTimer = (requestedProfile == MAIN_LOOP_PROFILE_PRECISION || requestedProfile == MAIN_LOOP_PROFILE_UNCAPPED ||
					requestedUncapMode != MAIN_LOOP_UNCAP_OFF || clampedFrameRate > displayRefreshRate);
				break;
		}

		switch (requestedBusyWaitMode)
		{
			case MAIN_LOOP_BUSY_WAIT_OFF:
				allowBusyWait = false;
				break;

			case MAIN_LOOP_BUSY_WAIT_ON:
				allowBusyWait = true;
				break;

			default:
				allowBusyWait = (requestedProfile != MAIN_LOOP_PROFILE_LOW_ENERGY);
				break;
		}

		busyWaitOnly = allowBusyWait && (requestedUncapMode == MAIN_LOOP_UNCAP_HARD || (framePeriod > 0.0 && framePeriod <= 2.0));
		currentUpdate = GetCurrentTimeMs();
		nextUpdate = currentUpdate;
		nextLogicUpdate = currentUpdate;
	}

	void SDLApplication::CalibrateSleepGuard(bool force)
	{

		Uint64 now = SDL_GetTicks();
		if (!force && lastSleepCalibration != 0 && (now - lastSleepCalibration) < 5000)
			return;

		Uint64 t0 = SDL_GetTicks();
		SDL_Delay(1);
		Uint64 t1 = SDL_GetTicks();

		Uint64 observed = t1 - t0;
		if (observed < 1)
			observed = 1;

		double observedD = (double)observed;

		if (lastSleepCalibration == 0 || force)
		{

			sleepGuardMs = observedD;
		}
		else
		{

			// bend in scheduler changes passively so pacing stays stable
			sleepGuardMs = (sleepGuardMs * 0.8) + (observedD * 0.2);
		}

		if (sleepGuardMs < 1.0)
			sleepGuardMs = 1.0;
		if (sleepGuardMs > 16.0)
			sleepGuardMs = 16.0;

		lastSleepCalibration = now;
	}

	Uint64 SDLApplication::GetSleepGuardMs() const
	{

		Uint64 guardMs = (Uint64)(sleepGuardMs + 0.5);
		if (guardMs < 1)
			guardMs = 1;
		return guardMs;
	}

	double SDLApplication::GetCurrentTimeMs() const
	{

		if (useHighResolutionTimer && performanceFrequency != 0)
		{
			return ((double)SDL_GetPerformanceCounter() * 1000.0) / (double)performanceFrequency;
		}

		return (double)SDL_GetTicks();
	}

	// earliest of the two tick deadlines (render + logic); the logic deadline
	// only participates when the logic tick is decoupled (logicFramePeriod > 0)
	double SDLApplication::NextTickDeadline() const
	{

		double deadline = nextUpdate;

		if (logicFramePeriod > 0.0 && nextLogicUpdate < deadline)
			deadline = nextLogicUpdate;

		return deadline;
	}

	double SDLApplication::GetDisplayRefreshRate() const
	{

		for (std::vector<SDLWindow*>::const_iterator iter = windows.begin (); iter != windows.end (); ++iter)
		{
			if (*iter)
			{
				double refreshRate = (*iter)->GetRefreshRate ();
				if (refreshRate > 0.0)
					return refreshRate;
			}
		}

		return 60.0;
	}

	void SDLApplication::DispatchFrame(double now, bool renderFrame)
	{

		currentUpdate = now;

		// TPS/FPS split: UPDATE (logic) and RENDER (draw) are gated by their own
		// clocks. With logicFramePeriod <= 0 the logic tick follows every
		// DispatchFrame call, reproducing the legacy single-clock behavior.
		bool updateDue = true;
		if (logicFramePeriod > 0.0)
		{
			updateDue = (now >= nextLogicUpdate);
		}

		bool renderDue = (schedulerUnthrottled || framePeriod <= 0.0) ? true : (now >= nextUpdate);

		// the caller may veto rendering (modal loop resize/expose dedup);
		// the logic tick keeps running there, matching the legacy behavior
		// where renderFrame=false only skipped RenderEvent::Dispatch.
		renderDue = renderDue && renderFrame;

		double delta = currentUpdate - lastUpdate;
		if (delta < 0.0)
			delta = 0.0;

		applicationEvent.type = UPDATE;
		applicationEvent.deltaTime = (int)(delta + 0.5);

		bool dispatchedUpdate = false;

		if (updateDue)
		{
			lastUpdate = currentUpdate;
			ApplicationEvent::Dispatch(&applicationEvent);
			dispatchedUpdate = true;
		}

		if (renderDue)
		{
			RenderEvent::Dispatch(&renderEvent);
		}

		AdvanceNextUpdate(now, dispatchedUpdate);
	}

	bool SDLApplication::IsFrameDue(double now) const
	{

		if (schedulerUnthrottled)
			return true;

		if (logicFramePeriod > 0.0 && now >= nextLogicUpdate)
			return true;

		return (now >= nextUpdate);
	}

	bool SDLApplication::IsSchedulerUnthrottled() const
	{

		return schedulerUnthrottled;
	}

	void SDLApplication::RefreshVSyncState()
	{

		ApplyMainLoopSettings();
	}

	void SDLApplication::UpdateSleepGuard(Uint64 requestedMs, Uint64 elapsedMs)
	{

		if (requestedMs == 0 || elapsedMs < requestedMs)
			return;

		double overshoot = (double)elapsedMs - (double)requestedMs;
		double targetGuard = overshoot + 1.0;

		if (targetGuard < 1.0)
			targetGuard = 1.0;
		if (targetGuard > 16.0)
			targetGuard = 16.0;

		sleepGuardMs = (sleepGuardMs * 0.9) + (targetGuard * 0.1);
	}

	SDLApplication::~SDLApplication()
	{
#if defined(HX_WINDOWS) && !defined(HX_WINRT)
		if (SDL_WasInit(0))
		{
			SDL_RemoveEventWatch(ModalEventWatch, this);
			SDL_SetWindowsMessageHook(NULL, NULL);
		}
#endif
	}

#if defined(HX_WINDOWS) && !defined(HX_WINRT)
	void SDLApplication::EnterNativeModalLoop()
	{

		SDL_AddAtomicInt(&s_nativeModalLoopDepth, 1);
	}

	void SDLApplication::ExitNativeModalLoop()
	{

		int previousDepth = SDL_AddAtomicInt(&s_nativeModalLoopDepth, -1);
		if (previousDepth <= 1)
		{
			SDL_SetAtomicInt(&s_nativeModalLoopDepth, 0);
		}
	}

	bool SDLApplication::ModalEventWatch(void *userdata, SDL_Event *event)
	{

		if (!event)
			return false;

		switch (event->type)
		{

			case SDL_EVENT_WINDOW_EXPOSED:
			case SDL_EVENT_WINDOW_RESIZED:
			case SDL_EVENT_WINDOW_MOVED:
				break;

			default:
				return false;

		}

		SDLApplication *application = (SDLApplication *)userdata;
		if (!application || !application->active || inBackground)
			return false;
		if (SDL_GetAtomicInt(&s_waitEventBlocking) == 0 && SDL_GetAtomicInt(&s_nativeModalLoopDepth) == 0)
			return false;

		if (SDL_GetCurrentThreadID() != application->mainThreadID)
			return false;

		// Prevent re-entry if rendering queues another window event.
		if (!SDL_CompareAndSwapAtomicInt(&s_inModalEventWatch, 0, 1))
			return false;

		application->PumpOneFrameFromWatch(event);
		SDL_SetAtomicInt(&s_inModalEventWatch, 0);
		return false;
	}

	bool SDLApplication::WindowsMessageHook(void *userdata, MSG *msg)
	{

		if (!msg || !userdata)
			return true; // false would make SDL skip DispatchMessage for every message

		if (msg->message == WM_ENTERSIZEMOVE)
		{

			SDLApplication::EnterNativeModalLoop ();

		}
		else if (msg->message == WM_EXITSIZEMOVE)
		{

			SDLApplication::ExitNativeModalLoop ();

		}
		else if (msg->message == WM_SIZING)
		{

			SDLWindow::PushLiveResizeEventFromRect (msg->hwnd, (const RECT*)msg->lParam);

		}
		else if (msg->message == WM_SIZE)
		{

			if (msg->wParam != SIZE_MINIMIZED)
			{

				// Always send WM_SIZE updates (especially final size) without throttling.
				SDLWindow::PushLiveResizeEvent (msg->hwnd, LOWORD (msg->lParam), HIWORD (msg->lParam), false);

			}

		}

		// Returning true lets SDL TranslateMessage/DispatchMessage normally.
		// A false here consumes the message: WM_PAINT would never be validated
		// and Windows would re-send it forever, hanging SDL_PollEvent.
		return true;

	}

	void SDLApplication::PumpOneFrameFromWatch(SDL_Event *watchEvent)
	{

		if (!active || inBackground)
			return;

		bool isResizeEvent = false;
		bool isExposeEvent = false;
		if (watchEvent)
		{
			isResizeEvent = (watchEvent->type == SDL_EVENT_WINDOW_RESIZED);
			isExposeEvent = (watchEvent->type == SDL_EVENT_WINDOW_EXPOSED);
		}

		double now = GetCurrentTimeMs();
		bool frameDue = IsFrameDue(now);
		bool isResizeOrExposeEvent = (isResizeEvent || isExposeEvent);
		if (!frameDue && !isResizeEvent)
			return;

		bool exitedBlocking = false;
		if (SDL_GetAtomicInt(&s_waitEventBlocking))
		{
			System::GCExitBlocking();
			SDL_SetAtomicInt(&s_waitEventBlocking, 0);
			exitedBlocking = true;
		}

		if (isResizeEvent)
		{
			ProcessWindowEvent(watchEvent);
			pendingResizeDispatchSkips++;
		}

		if (frameDue)
		{
			DispatchFrame(now);

			if (watchEvent && isResizeOrExposeEvent)
			{
				pendingWatchRenderSkips++;
			}
		}

		if (exitedBlocking)
		{
			System::GCEnterBlocking();
			SDL_SetAtomicInt(&s_waitEventBlocking, 1);
		}
	}
#endif

	int SDLApplication::Exec()
	{

		Init();

#ifdef EMSCRIPTEN
		emscripten_cancel_main_loop();
		emscripten_set_main_loop(UpdateFrame, 0, 0);
		emscripten_set_main_loop_timing(EM_TIMING_RAF, 1);
#endif

#if defined(IPHONE) || defined(EMSCRIPTEN)

		return 0;

#else

		while (active)
		{

			Update();
		}

		return Quit();

#endif
	}

	void SDLApplication::HandleEvent(SDL_Event *event)
	{

#if defined(IPHONE) || defined(EMSCRIPTEN)

		int top = 0;
		gc_set_top_of_stack(&top, false);

#endif

		if (LimeDebugEnabled () && event->type != SDL_EVENT_USER)
		{
			static int logged = 0;
			if (logged < 20)
			{
				logged++;
				printf ("[lime-loop] event type=0x%X\n", (unsigned)event->type);
				fflush (stdout);
			}
		}

		switch (event->type)
		{

		case SDL_EVENT_USER:

			if (!inBackground)
			{

				DispatchFrame(GetCurrentTimeMs());
			}

			break;

		case SDL_EVENT_WILL_ENTER_BACKGROUND:

			inBackground = true;

			windowEvent.type = WINDOW_DEACTIVATE;
			WindowEvent::Dispatch(&windowEvent);
			break;

		case SDL_EVENT_DID_ENTER_FOREGROUND:

			windowEvent.type = WINDOW_ACTIVATE;
			WindowEvent::Dispatch(&windowEvent);

			inBackground = false;
			break;

		case SDL_EVENT_CLIPBOARD_UPDATE:

			ProcessClipboardEvent(event);
			break;

		case SDL_EVENT_GAMEPAD_AXIS_MOTION:
		case SDL_EVENT_GAMEPAD_BUTTON_DOWN:
		case SDL_EVENT_GAMEPAD_BUTTON_UP:
		case SDL_EVENT_GAMEPAD_ADDED:
		case SDL_EVENT_GAMEPAD_REMOVED:

			ProcessGamepadEvent(event);
			break;

		case SDL_EVENT_DISPLAY_ORIENTATION:

			// this is the orientation of what is rendered, which
			// may not exactly match the orientation of the device,
			// if the app was locked to portrait or landscape.
			orientationEvent.type = DISPLAY_ORIENTATION_CHANGE;
			orientationEvent.orientation = event->display.data1;
			orientationEvent.display = (int)event->display.displayID;
			OrientationEvent::Dispatch(&orientationEvent);

			break;

		case SDL_EVENT_DROP_FILE:

			ProcessDropEvent(event);
			break;

		case SDL_EVENT_FINGER_MOTION:
		case SDL_EVENT_FINGER_DOWN:
		case SDL_EVENT_FINGER_UP:

			ProcessTouchEvent(event);
			break;

		case SDL_EVENT_JOYSTICK_AXIS_MOTION:

			if (SDLJoystick::IsAccelerometer(event->jaxis.which))
			{

				ProcessSensorEvent(event);
			}
			else
			{

				ProcessJoystickEvent(event);
			}

			break;

		case SDL_EVENT_JOYSTICK_BALL_MOTION:
		case SDL_EVENT_JOYSTICK_BUTTON_DOWN:
		case SDL_EVENT_JOYSTICK_BUTTON_UP:
		case SDL_EVENT_JOYSTICK_HAT_MOTION:
		case SDL_EVENT_JOYSTICK_ADDED:
		case SDL_EVENT_JOYSTICK_REMOVED:

			ProcessJoystickEvent(event);
			break;

		case SDL_EVENT_KEY_DOWN:
		case SDL_EVENT_KEY_UP:

			ProcessKeyEvent(event);
			break;

		case SDL_EVENT_MOUSE_MOTION:
		case SDL_EVENT_MOUSE_BUTTON_DOWN:
		case SDL_EVENT_MOUSE_BUTTON_UP:
		case SDL_EVENT_MOUSE_WHEEL:

			ProcessMouseEvent(event);
			break;

#ifndef EMSCRIPTEN
		case SDL_EVENT_RENDER_DEVICE_RESET:

			// reset is recoverable: apps recreate GPU resources and continue
			renderEvent.type = RENDER_CONTEXT_LOST;
			RenderEvent::Dispatch(&renderEvent);

			renderEvent.type = RENDER_CONTEXT_RESTORED;
			RenderEvent::Dispatch(&renderEvent);

			renderEvent.type = RENDER;
			break;

		case SDL_EVENT_RENDER_DEVICE_LOST:

			// new in SDL3: an unrecoverable device loss
			renderEvent.type = RENDER_CONTEXT_LOST;
			RenderEvent::Dispatch(&renderEvent);

			renderEvent.type = RENDER;
			break;
#endif

		case SDL_EVENT_TEXT_INPUT:
		case SDL_EVENT_TEXT_EDITING:

			ProcessTextEvent(event);
			break;

		case SDL_EVENT_WINDOW_EXPOSED:

			ProcessWindowEvent(event);

			if (!inBackground)
			{
				bool skipImmediateRender = false;
#if defined(HX_WINDOWS) && !defined(HX_WINRT)
				if (pendingWatchRenderSkips > 0)
				{
					pendingWatchRenderSkips--;
					skipImmediateRender = true;
				}

				if (SDL_GetAtomicInt(&s_waitEventBlocking))
				{
					PumpOneFrameFromWatch();
				}
				else
#endif
				{
					double now = GetCurrentTimeMs();
					bool frameDue = IsFrameDue(now);
					if (frameDue)
					{
						DispatchFrame(now, !skipImmediateRender);
					}
				}
			}


			break;

		case SDL_EVENT_WINDOW_RESIZED:
		{

			bool skipResizeDispatch = false;
			bool skipImmediateRender = false;
#if defined(HX_WINDOWS) && !defined(HX_WINRT)
			if (pendingResizeDispatchSkips > 0)
			{
				pendingResizeDispatchSkips--;
				skipResizeDispatch = true;
			}
			if (pendingWatchRenderSkips > 0)
			{
				pendingWatchRenderSkips--;
				skipImmediateRender = true;
			}
#endif
			if (!skipResizeDispatch)
			{
				ProcessWindowEvent(event);
			}

			if (!inBackground)
			{
#if defined(HX_WINDOWS) && !defined(HX_WINRT)
				if (SDL_GetAtomicInt(&s_waitEventBlocking))
				{
					PumpOneFrameFromWatch();
				}
				else
#endif
				{
					double now = GetCurrentTimeMs();
					bool frameDue = IsFrameDue(now);
					if (frameDue)
					{
						DispatchFrame(now, !skipImmediateRender);
					}
				}
			}

			break;
		}

		case SDL_EVENT_WINDOW_FOCUS_GAINED:

#if defined(HX_WINDOWS) && !defined(HX_WINRT)

			// Re-assert the IME attach/detach policy: the native window may
			// have been re-created (DPI/display change) since the policy was
			// last applied, and the system re-attaches the IME on focus.
			for (std::vector<SDLWindow*>::iterator iter = windows.begin(); iter != windows.end(); ++iter)
			{
				if (*iter && (*iter)->sdlWindow && SDL_GetWindowID((*iter)->sdlWindow) == event->window.windowID)
				{
					(*iter)->UpdateIMEState();
					break;
				}
			}
#endif

			ProcessWindowEvent(event);
			break;

		case SDL_EVENT_WINDOW_SHOWN:
		case SDL_EVENT_WINDOW_HIDDEN:
		case SDL_EVENT_WINDOW_FOCUS_LOST:
		case SDL_EVENT_WINDOW_MAXIMIZED:
		case SDL_EVENT_WINDOW_MINIMIZED:
		case SDL_EVENT_WINDOW_MOVED:
		case SDL_EVENT_WINDOW_RESTORED:

			ProcessWindowEvent(event);
			break;

		case SDL_EVENT_WINDOW_CLOSE_REQUESTED:

			ProcessWindowEvent(event);

			// Avoid handling SDL_EVENT_QUIT if in response to window.close
			SDL_Event nextEvent;

			if (SDL_PollEvent(&nextEvent))
			{

				if (nextEvent.type != SDL_EVENT_QUIT)
				{

					HandleEvent(&nextEvent);
				}
			}
			break;

		case SDL_EVENT_QUIT:

			active = false;
			break;
		}
	}

	void SDLApplication::Init()
	{

		active = true;
		lastUpdate = GetCurrentTimeMs();
		nextUpdate = lastUpdate;
		nextLogicUpdate = lastUpdate;
		firstTime = true;
#if defined(HX_WINDOWS) && !defined(HX_WINRT)
		pendingResizeDispatchSkips = 0;
		pendingWatchRenderSkips = 0;
		SDL_SetAtomicInt(&s_nativeModalLoopDepth, 0);
#endif
		CalibrateSleepGuard(true);
	}

	void SDLApplication::ProcessClipboardEvent(SDL_Event *event)
	{

		if (ClipboardEvent::callback)
		{

			clipboardEvent.type = CLIPBOARD_UPDATE;

			ClipboardEvent::Dispatch(&clipboardEvent);
		}
	}

	void SDLApplication::ProcessDropEvent(SDL_Event *event)
	{

		if (DropEvent::callback)
		{

			dropEvent.type = DROP_FILE;
			dropEvent.file = (vbyte *)event->drop.data;

			DropEvent::Dispatch(&dropEvent);
			SDL_free(dropEvent.file);
		}
	}

	void SDLApplication::ProcessGamepadEvent(SDL_Event *event)
	{

		if (GamepadEvent::callback)
		{

			switch (event->type)
			{

			case SDL_EVENT_GAMEPAD_AXIS_MOTION:

				if (gamepadsAxisMap[event->gaxis.which].empty())
				{

					gamepadsAxisMap[event->gaxis.which][event->gaxis.axis] = event->gaxis.value;
				}
				else if (gamepadsAxisMap[event->gaxis.which][event->gaxis.axis] == event->gaxis.value)
				{

					break;
				}

				gamepadEvent.type = GAMEPAD_AXIS_MOVE;
				gamepadEvent.axis = event->gaxis.axis;
				gamepadEvent.id = (int)event->gaxis.which;
				gamepadEvent.timestamp = (int)(event->common.timestamp / 1000000);

				if (event->gaxis.value > -analogAxisDeadZone && event->gaxis.value < analogAxisDeadZone)
				{

					if (gamepadsAxisMap[event->gaxis.which][event->gaxis.axis] != 0)
					{

						gamepadsAxisMap[event->gaxis.which][event->gaxis.axis] = 0;
						gamepadEvent.axisValue = 0;
						GamepadEvent::Dispatch(&gamepadEvent);
					}

					break;
				}

				gamepadsAxisMap[event->gaxis.which][event->gaxis.axis] = event->gaxis.value;
				gamepadEvent.axisValue = event->gaxis.value / (event->gaxis.value > 0 ? 32767.0 : 32768.0);

				GamepadEvent::Dispatch(&gamepadEvent);
				break;

			case SDL_EVENT_GAMEPAD_BUTTON_DOWN:
			case SDL_EVENT_GAMEPAD_BUTTON_UP:

				gamepadEvent.type = (event->type == SDL_EVENT_GAMEPAD_BUTTON_DOWN) ? GAMEPAD_BUTTON_DOWN : GAMEPAD_BUTTON_UP;
				gamepadEvent.button = event->gbutton.button;
				gamepadEvent.id = (int)event->gbutton.which;
				gamepadEvent.timestamp = (int)(event->common.timestamp / 1000000);

				GamepadEvent::Dispatch(&gamepadEvent);
				break;

			case SDL_EVENT_GAMEPAD_ADDED:

				if (SDLGamepad::Connect(event->gdevice.which))
				{

					gamepadEvent.type = GAMEPAD_CONNECT;
					gamepadEvent.id = (int)event->gdevice.which;
					gamepadEvent.timestamp = (int)(event->common.timestamp / 1000000);

					GamepadEvent::Dispatch(&gamepadEvent);
				}

				break;

			case SDL_EVENT_GAMEPAD_REMOVED:
			{

				gamepadEvent.type = GAMEPAD_DISCONNECT;
				gamepadEvent.id = (int)event->gdevice.which;
				gamepadEvent.timestamp = (int)(event->common.timestamp / 1000000);

				GamepadEvent::Dispatch(&gamepadEvent);
				SDLGamepad::Disconnect(event->gdevice.which);
				break;
			}
			}
		}
	}

	void SDLApplication::ProcessJoystickEvent(SDL_Event *event)
	{

		if (JoystickEvent::callback)
		{

			switch (event->type)
			{

			case SDL_EVENT_JOYSTICK_AXIS_MOTION:

				if (!SDLJoystick::IsAccelerometer(event->jaxis.which))
				{

					joystickEvent.type = JOYSTICK_AXIS_MOVE;
					joystickEvent.index = event->jaxis.axis;
					joystickEvent.x = event->jaxis.value / (event->jaxis.value > 0 ? 32767.0 : 32768.0);
					joystickEvent.id = (int)event->jaxis.which;

					JoystickEvent::Dispatch(&joystickEvent);
				}
				break;

			case SDL_EVENT_JOYSTICK_BUTTON_DOWN:
			case SDL_EVENT_JOYSTICK_BUTTON_UP:

				if (!SDLJoystick::IsAccelerometer(event->jbutton.which))
				{

					joystickEvent.type = (event->type == SDL_EVENT_JOYSTICK_BUTTON_DOWN) ? JOYSTICK_BUTTON_DOWN : JOYSTICK_BUTTON_UP;
					joystickEvent.index = event->jbutton.button;
					joystickEvent.id = (int)event->jbutton.which;

					JoystickEvent::Dispatch(&joystickEvent);
				}
				break;

			case SDL_EVENT_JOYSTICK_HAT_MOTION:

				if (!SDLJoystick::IsAccelerometer(event->jhat.which))
				{

					joystickEvent.type = JOYSTICK_HAT_MOVE;
					joystickEvent.index = event->jhat.hat;
					joystickEvent.eventValue = event->jhat.value;
					joystickEvent.id = (int)event->jhat.which;

					JoystickEvent::Dispatch(&joystickEvent);
				}
				break;

			case SDL_EVENT_JOYSTICK_ADDED:

				if (SDLJoystick::Connect(event->jdevice.which))
				{

					joystickEvent.type = JOYSTICK_CONNECT;
					joystickEvent.id = (int)event->jdevice.which;

					JoystickEvent::Dispatch(&joystickEvent);
				}
				break;

			case SDL_EVENT_JOYSTICK_REMOVED:

				if (!SDLJoystick::IsAccelerometer(event->jdevice.which))
				{

					joystickEvent.type = JOYSTICK_DISCONNECT;
					joystickEvent.id = (int)event->jdevice.which;

					JoystickEvent::Dispatch(&joystickEvent);
					SDLJoystick::Disconnect(event->jdevice.which);
				}
				break;
			}
		}
	}

	void SDLApplication::ProcessKeyEvent(SDL_Event *event)
	{

		if (KeyEvent::callback)
		{

			switch (event->type)
			{

			case SDL_EVENT_KEY_DOWN:
				keyEvent.type = KEY_DOWN;
				break;
			case SDL_EVENT_KEY_UP:
				keyEvent.type = KEY_UP;
				break;
			}

			keyEvent.keyCode = event->key.key;
			keyEvent.modifier = event->key.mod;
			keyEvent.timestamp = (int)(event->common.timestamp / 1000000);
			keyEvent.windowID = event->key.windowID;

			if (keyEvent.type == KEY_DOWN)
			{

				if (keyEvent.keyCode == SDLK_CAPSLOCK)
					keyEvent.modifier |= SDL_KMOD_CAPS;
				if (keyEvent.keyCode == SDLK_LALT)
					keyEvent.modifier |= SDL_KMOD_LALT;
				if (keyEvent.keyCode == SDLK_LCTRL)
					keyEvent.modifier |= SDL_KMOD_LCTRL;
				if (keyEvent.keyCode == SDLK_LGUI)
					keyEvent.modifier |= SDL_KMOD_LGUI;
				if (keyEvent.keyCode == SDLK_LSHIFT)
					keyEvent.modifier |= SDL_KMOD_LSHIFT;
				if (keyEvent.keyCode == SDLK_MODE)
					keyEvent.modifier |= SDL_KMOD_MODE;
				if (keyEvent.keyCode == SDLK_NUMLOCKCLEAR)
					keyEvent.modifier |= SDL_KMOD_NUM;
				if (keyEvent.keyCode == SDLK_RALT)
					keyEvent.modifier |= SDL_KMOD_RALT;
				if (keyEvent.keyCode == SDLK_RCTRL)
					keyEvent.modifier |= SDL_KMOD_RCTRL;
				if (keyEvent.keyCode == SDLK_RGUI)
					keyEvent.modifier |= SDL_KMOD_RGUI;
				if (keyEvent.keyCode == SDLK_RSHIFT)
					keyEvent.modifier |= SDL_KMOD_RSHIFT;
			}

			KeyEvent::Dispatch(&keyEvent);
		}
	}

	void SDLApplication::ProcessMouseEvent(SDL_Event *event)
	{

		if (MouseEvent::callback)
		{

			switch (event->type)
			{

			case SDL_EVENT_MOUSE_MOTION:

				mouseEvent.type = MOUSE_MOVE;
				mouseEvent.x = event->motion.x;
				mouseEvent.y = event->motion.y;
				mouseEvent.movementX = event->motion.xrel;
				mouseEvent.movementY = event->motion.yrel;
				break;

			case SDL_EVENT_MOUSE_BUTTON_DOWN:

				SDL_CaptureMouse(true);

				mouseEvent.type = MOUSE_DOWN;
				mouseEvent.button = event->button.button - 1;
				mouseEvent.x = event->button.x;
				mouseEvent.y = event->button.y;
				mouseEvent.clickCount = event->button.clicks;
				break;

			case SDL_EVENT_MOUSE_BUTTON_UP:

				SDL_CaptureMouse(false);

				mouseEvent.type = MOUSE_UP;
				mouseEvent.button = event->button.button - 1;
				mouseEvent.x = event->button.x;
				mouseEvent.y = event->button.y;
				mouseEvent.clickCount = event->button.clicks;
				break;

			case SDL_EVENT_MOUSE_WHEEL:

				mouseEvent.type = MOUSE_WHEEL;

				if (event->wheel.direction == SDL_MOUSEWHEEL_FLIPPED)
				{

					mouseEvent.x = -event->wheel.x;
					mouseEvent.y = -event->wheel.y;
				}
				else
				{

					mouseEvent.x = event->wheel.x;
					mouseEvent.y = event->wheel.y;
				}
				break;
			}

			mouseEvent.windowID = event->button.windowID;
			MouseEvent::Dispatch(&mouseEvent);
		}
	}

	void SDLApplication::ProcessSensorEvent(SDL_Event *event)
	{

		if (SensorEvent::callback)
		{

			double value = event->jaxis.value / 32767.0f;

			switch (event->jaxis.axis)
			{

			case 0:
				sensorEvent.x = value;
				break;
			case 1:
				sensorEvent.y = value;
				break;
			case 2:
				sensorEvent.z = value;
				break;
			default:
				break;
			}

			SensorEvent::Dispatch(&sensorEvent);
		}
	}

	void SDLApplication::ProcessTextEvent(SDL_Event *event)
	{

		if (TextEvent::callback)
		{

			switch (event->type)
			{

			case SDL_EVENT_TEXT_INPUT:

				textEvent.type = TEXT_INPUT;
				break;

			case SDL_EVENT_TEXT_EDITING:

				textEvent.type = TEXT_EDIT;
				textEvent.start = event->edit.start;
				textEvent.length = event->edit.length;
				break;
			}

			if (textEvent.text)
			{

				free(textEvent.text);
			}

			textEvent.text = (vbyte *)malloc(strlen(event->text.text) + 1);
			strcpy((char *)textEvent.text, event->text.text);

			textEvent.windowID = event->text.windowID;
			TextEvent::Dispatch(&textEvent);
		}
	}

	void SDLApplication::ProcessTouchEvent(SDL_Event *event)
	{

		if (TouchEvent::callback)
		{

			switch (event->type)
			{

			case SDL_EVENT_FINGER_MOTION:

				touchEvent.type = TOUCH_MOVE;
				break;

			case SDL_EVENT_FINGER_DOWN:

				touchEvent.type = TOUCH_START;
				break;

			case SDL_EVENT_FINGER_UP:

				touchEvent.type = TOUCH_END;
				break;
			}

			touchEvent.x = event->tfinger.x;
			touchEvent.y = event->tfinger.y;
			touchEvent.id = event->tfinger.fingerID;
			touchEvent.dx = event->tfinger.dx;
			touchEvent.dy = event->tfinger.dy;
			touchEvent.pressure = event->tfinger.pressure;
			touchEvent.device = (int)event->tfinger.touchID;

			TouchEvent::Dispatch(&touchEvent);
		}
	}

	void SDLApplication::ProcessWindowEvent(SDL_Event *event)
	{

		if (WindowEvent::callback)
		{

			switch (event->type)
			{

			case SDL_EVENT_WINDOW_SHOWN:
				windowEvent.type = WINDOW_SHOW;
				break;
			case SDL_EVENT_WINDOW_CLOSE_REQUESTED:
				windowEvent.type = WINDOW_CLOSE;
				break;
			case SDL_EVENT_WINDOW_HIDDEN:
				windowEvent.type = WINDOW_HIDE;
				break;
			case SDL_EVENT_WINDOW_MOUSE_ENTER:
				windowEvent.type = WINDOW_ENTER;
				break;
			case SDL_EVENT_WINDOW_FOCUS_GAINED:
				windowEvent.type = WINDOW_FOCUS_IN;
				break;
			case SDL_EVENT_WINDOW_FOCUS_LOST:
				windowEvent.type = WINDOW_FOCUS_OUT;
				break;
			case SDL_EVENT_WINDOW_MOUSE_LEAVE:
				windowEvent.type = WINDOW_LEAVE;
				break;
			case SDL_EVENT_WINDOW_MAXIMIZED:
				windowEvent.type = WINDOW_MAXIMIZE;
				break;
			case SDL_EVENT_WINDOW_MINIMIZED:
				windowEvent.type = WINDOW_MINIMIZE;
				break;
			case SDL_EVENT_WINDOW_EXPOSED:
				windowEvent.type = WINDOW_EXPOSE;
				break;

			case SDL_EVENT_WINDOW_MOVED:

				windowEvent.type = WINDOW_MOVE;
				windowEvent.x = event->window.data1;
				windowEvent.y = event->window.data2;
				break;

			case SDL_EVENT_WINDOW_RESIZED:

				windowEvent.type = WINDOW_RESIZE;
				windowEvent.width = event->window.data1;
				windowEvent.height = event->window.data2;
				break;

			case SDL_EVENT_WINDOW_RESTORED:
				windowEvent.type = WINDOW_RESTORE;
				break;

			case SDL_EVENT_WINDOW_OCCLUDED:
				// new in SDL3: the window is fully covered by other windows
				// (or minimized), so rendering can be skipped by the app
				windowEvent.type = WINDOW_OCCLUDE;
				break;
			}

			windowEvent.windowID = event->window.windowID;
			WindowEvent::Dispatch(&windowEvent);
		}
	}

	int SDLApplication::Quit()
	{

		applicationEvent.type = EXIT;
		ApplicationEvent::Dispatch(&applicationEvent);
#if defined(HX_WINDOWS) && !defined(HX_WINRT)
		SDL_RemoveEventWatch(ModalEventWatch, this);
		SDL_SetWindowsMessageHook(NULL, NULL);
		SDL_SetAtomicInt(&s_nativeModalLoopDepth, 0);
#endif

		SDL_QuitSubSystem(initFlags);

		SDL_Quit();

		return 0;
	}

	void SDLApplication::RegisterWindow(SDLWindow *window)
	{

		if (window && std::find (windows.begin (), windows.end (), window) == windows.end ())
		{
			windows.push_back (window);
			window->SetVSyncMode (requestedVSyncMode);
			RefreshVSyncState ();
		}

#ifdef IPHONE
		SDL_SetiOSAnimationCallback(window->sdlWindow, 1, UpdateFrame, NULL);
#endif
	}

	void SDLApplication::UnregisterWindow(SDLWindow *window)
	{

		windows.erase (std::remove (windows.begin (), windows.end (), window), windows.end ());
		RefreshVSyncState ();
	}

	void SDLApplication::SetMainLoop(int profile, double frameRate, int timePrecision, int busyWait, int uncapMode)
	{

		requestedProfile = profile;
		requestedFrameRate = frameRate;
		requestedTimePrecisionMode = timePrecision;
		requestedBusyWaitMode = busyWait;
		requestedUncapMode = uncapMode;
		ApplyMainLoopSettings();
	}

	void SDLApplication::SetFrameRate(double frameRate)
	{

		requestedFrameRate = frameRate;
		ApplyMainLoopSettings();
	}

	void SDLApplication::SetLogicFrameRate(double frameRate)
	{

		logicRequestedFrameRate = frameRate;
		ApplyMainLoopSettings();
	}

	void SDLApplication::SetVSyncMode(int vsyncMode)
	{

		requestedVSyncMode = vsyncMode;

		for (std::vector<SDLWindow*>::iterator iter = windows.begin (); iter != windows.end (); ++iter)
		{
			if (*iter)
			{
				(*iter)->SetVSyncMode (requestedVSyncMode);
			}
		}

		RefreshVSyncState();
	}

	bool SDLApplication::Update()
	{

		SDL_Event event;
		event.type = SDL_EVENT_USER;

		static int debugFrames = 0;

		if (LimeDebugEnabled () && debugFrames < 5)
		{
			debugFrames++;
			printf ("[lime-loop] update %d (firstTime=%d active=%d)\n", debugFrames, firstTime ? 1 : 0, active ? 1 : 0);
			fflush (stdout);
		}

#if (!defined(IPHONE) && !defined(EMSCRIPTEN))

		if (active && !firstTime && requestedUncapMode != MAIN_LOOP_UNCAP_HARD && WaitEvent(&event))
		{

			HandleEvent(&event);
			event.type = SDL_EVENT_USER;
			if (!active)
				return active;
		}

		firstTime = false;

#endif

		while (SDL_PollEvent(&event))
		{

			HandleEvent(&event);
			event.type = SDL_EVENT_USER;
			if (!active)
				return active;
		}

		currentUpdate = GetCurrentTimeMs();

		if (IsFrameDue(currentUpdate))
		{

			event.type = SDL_EVENT_USER;
			HandleEvent(&event);
			event.type = SDL_EVENT_USER;
		}

		return active;
	}

	void SDLApplication::UpdateFrame()
	{

#ifdef EMSCRIPTEN
		System::GCTryExitBlocking();
#endif

		currentApplication->Update();

#ifdef EMSCRIPTEN
		System::GCTryEnterBlocking();
#endif
	}

	void SDLApplication::UpdateFrame(void *)
	{

		UpdateFrame();
	}

	int SDLApplication::WaitEvent(SDL_Event *event)
	{

#if defined(HX_MACOS) || defined(ANDROID)

		for (;;)
		{

			double now = GetCurrentTimeMs();
			double remaining = NextTickDeadline() - now;

			if (schedulerUnthrottled || remaining <= 0.0)
			{

				SDL_zero(*event);
				event->type = SDL_EVENT_USER;
				return 1;
			}

			int waitMs = (int)(remaining + 0.999);
			if (waitMs < 1)
				waitMs = 1;

			if (!allowBusyWait)
			{
				if (waitMs > 16)
					waitMs = 16;
			}
			else if (!busyWaitOnly)
			{

				CalibrateSleepGuard();
				Uint64 guardMs = GetSleepGuardMs();
				if (remaining > (double)guardMs + 1.0)
				{

					waitMs = (int)(remaining - (double)guardMs);
					if (waitMs > 8)
						waitMs = 8;
				}
			}

			Uint64 waitStart = SDL_GetTicks();
			System::GCEnterBlocking();
			bool result = SDL_WaitEventTimeout(event, waitMs);
			System::GCExitBlocking();
			Uint64 waitElapsed = SDL_GetTicks() - waitStart;

			if (result)
				return 1;

			if (allowBusyWait && !busyWaitOnly)
				UpdateSleepGuard((Uint64)waitMs, waitElapsed);

			if (allowBusyWait && busyWaitOnly)
			{

				while ((NextTickDeadline() - GetCurrentTimeMs()) > 0.0)
				{

					SDL_PumpEvents();

					switch (SDL_PeepEvents(event, 1, SDL_GETEVENT, SDL_EVENT_FIRST, SDL_EVENT_LAST))
					{

					case -1:
						return 0;

					case 1:
						return 1;

					default:
						break;
					}
				}

				SDL_zero(*event);
				event->type = SDL_EVENT_USER;
				return 1;
			}
		}

#else

		bool isBlocking = false;
		SDL_SetAtomicInt(&s_waitEventBlocking, 0);

		for (;;)
		{

			SDL_PumpEvents();

			switch (SDL_PeepEvents(event, 1, SDL_GETEVENT, SDL_EVENT_FIRST, SDL_EVENT_LAST))
			{

			case -1:

				if (isBlocking)
				{
					SDL_SetAtomicInt(&s_waitEventBlocking, 0);
					System::GCExitBlocking();
				}
				return 0;

			case 1:

				if (isBlocking)
				{
					SDL_SetAtomicInt(&s_waitEventBlocking, 0);
					System::GCExitBlocking();
				}
				return 1;

			default:

				if (!isBlocking)
				{
					System::GCEnterBlocking();
					SDL_SetAtomicInt(&s_waitEventBlocking, 1);
				}
				isBlocking = true;

				double now = GetCurrentTimeMs();
				double remaining = NextTickDeadline() - now;

				if (schedulerUnthrottled || remaining <= 0.0)
				{

					SDL_zero(*event);
					event->type = SDL_EVENT_USER;

					if (isBlocking)
					{
						SDL_SetAtomicInt(&s_waitEventBlocking, 0);
						System::GCExitBlocking();
					}
					return 1;
				}

				if (!allowBusyWait)
				{
					int waitMs = (int)(remaining + 0.999);
					if (waitMs < 1)
						waitMs = 1;
					if (waitMs > 16)
						waitMs = 16;

					SDL_zero(*event);
					Uint64 waitStart = SDL_GetTicks();
					bool waitResult = SDL_WaitEventTimeout(event, waitMs);
					Uint64 waitElapsed = SDL_GetTicks() - waitStart;

					if (waitResult)
					{

						if (isBlocking)
						{
							SDL_SetAtomicInt(&s_waitEventBlocking, 0);
							System::GCExitBlocking();
						}
						return 1;
					}

					UpdateSleepGuard((Uint64)waitMs, waitElapsed);
					break;
				}

				if (!busyWaitOnly)
				{

					CalibrateSleepGuard();

					Uint64 guardMs = GetSleepGuardMs();
					if (remaining > (double)guardMs + 1.0)
					{

						Uint64 waitMs = (Uint64)(remaining - (double)guardMs);
						if (waitMs > 8)
							waitMs = 8;

						SDL_zero(*event);
						Uint64 waitStart = SDL_GetTicks();
						bool waitResult = SDL_WaitEventTimeout(event, (int)waitMs);
						Uint64 waitElapsed = SDL_GetTicks() - waitStart;

						if (waitResult)
						{

							if (isBlocking)
							{
								SDL_SetAtomicInt(&s_waitEventBlocking, 0);
								System::GCExitBlocking();
							}
							return 1;
						}

						UpdateSleepGuard(waitMs, waitElapsed);
						break;
					}
				}

				// Busy-wait the final remainder for tighter frame pacing.
				double lastPumpTime = 0.0;

				for (;;)
				{

					// See eventPumpIntervalMs: this loop can run far more often than the
					// event queue needs draining, so pump on a budget instead of every
					// iteration. Always pumps on the first pass (lastPumpTime starts at 0).
					double nowForPump = GetCurrentTimeMs();
					if (nowForPump - lastPumpTime >= eventPumpIntervalMs)
					{
						lastPumpTime = nowForPump;
						SDL_PumpEvents();
					}

					switch (SDL_PeepEvents(event, 1, SDL_GETEVENT, SDL_EVENT_FIRST, SDL_EVENT_LAST))
					{

					case -1:

						if (isBlocking)
						{
							SDL_SetAtomicInt(&s_waitEventBlocking, 0);
							System::GCExitBlocking();
						}
						return 0;

					case 1:

						if (isBlocking)
						{
							SDL_SetAtomicInt(&s_waitEventBlocking, 0);
							System::GCExitBlocking();
						}
						return 1;

					default:

						double remainingSpin = NextTickDeadline() - GetCurrentTimeMs();
						if (remainingSpin <= 0.0)
						{

							SDL_zero(*event);
							event->type = SDL_EVENT_USER;

							if (isBlocking)
							{
								SDL_SetAtomicInt(&s_waitEventBlocking, 0);
								System::GCExitBlocking();
							}
							return 1;
						}

						// See spinYieldThresholdMs: yield while a meaningful part of the
						// wait remains, keep the final fraction of a millisecond tight.
						// SDL_Delay(0) is a yield (Sleep(0) on Windows) — it lets other
						// threads run without giving up the frame deadline.
						if (remainingSpin > spinYieldThresholdMs)
						{
							SDL_Delay(0);
						}

						break;
					}
				}

				break;
			}
		}

#endif
	}

	Application *CreateApplication()
	{

		return new SDLApplication();
	}

}

#ifdef ANDROID
int SDL_main(int argc, char *argv[]) { return 0; }
#endif
