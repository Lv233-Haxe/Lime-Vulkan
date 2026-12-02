#include <ui/FileDialog.h>
#include <stdio.h>
#include <cstdlib>
#include <cstring>
#include <sstream>

#ifdef LIME_SDL_DIALOGS
// SDL 3.2+ native file dialogs (SDL_ShowOpenFileDialog & friends). The dialog
// functions must be called from the main thread, so the (blocking) worker
// thread marshals the call through SDL_RunOnMainThread and waits on a
// semaphore until the dialog callback delivers the result.
#include <SDL3/SDL.h>
#include <SDL3/SDL_dialog.h>
#ifdef HX_WINDOWS
#include <windows.h>
#endif
#else
#include <tinyfiledialogs.h>

#ifdef HX_WINDOWS
#define tinyfd_selectFolderDialog tinyfd_selectFolderDialogW
#define tinyfd_openFileDialog tinyfd_openFileDialogW
#define tinyfd_saveFileDialog tinyfd_saveFileDialogW
#endif

#endif

#ifdef HX_WINDOWS
#define FD_STR(str) L##str
#else
#define FD_STR(str) str
#endif

using char_t = lime::FileDialog::char_t;
using string_t = std::basic_string<char_t>;

namespace lime {

	static bool is_null_or_empty (const char_t* str) {
		return str == nullptr || str[0] == 0;
	}

#ifndef LIME_SDL3

	static string_t normalize_filter (const string_t& filter) {

		if (filter.empty () || filter.find (FD_STR('*')) != string_t::npos || filter.find (FD_STR('?')) != string_t::npos) {

			return filter;

		}

		if (filter[0] == FD_STR('.')) {

			return string_t (FD_STR("*")) + filter;

		}

		return string_t (FD_STR("*.")) + filter;

	}

	static std::vector<string_t> normalize_filters (const char_t* filter) {

		std::vector<string_t> filters;

		if (filter) {

			string_t line;
			std::basic_stringstream<char_t> ss (filter);

			while (std::getline (ss, line, FD_STR(','))) {

				filters.push_back (normalize_filter (line));

			}

		}

		return filters;

	}

	const char_t* FileDialog::OpenDirectory (const char_t* title, const char_t* filter, const char_t* defaultPath) {

		// TODO: Filter?

		const char_t* path = tinyfd_selectFolderDialog(title, defaultPath);

		if (!is_null_or_empty(path)) {

			return path;

		}

		return 0;

	}


	const char_t* FileDialog::OpenFile (const char_t* title, const char_t* filter, const char_t* defaultPath) {

		std::vector<string_t> filters_vec = normalize_filters (filter);

		const int numFilters = filters_vec.size ();
		const char_t **filters = numFilters > 0 ? new const char_t*[numFilters] : NULL;
		if (numFilters > 0) {
			for (int index = 0; index < numFilters; index++) {
				filters[index] = filters_vec[index].c_str();
			}
		}

		const char_t* path = tinyfd_openFileDialog (title, defaultPath, numFilters, filters, NULL, 0);

		delete[] filters;

		if (!is_null_or_empty(path)) {

			return path;

		}

		return 0;

	}


	std::vector<FileDialog::string_view> FileDialog::OpenFiles (const char_t* title, const char_t* filter, const char_t* defaultPath) {
		std::vector<string_view> files;

		std::vector<string_t> filters_vec = normalize_filters (filter);

		const int numFilters = filters_vec.size ();
		const char_t **filters = numFilters > 0 ? new const char_t*[numFilters] : NULL;
		if (numFilters > 0) {
			for (int index = 0; index < numFilters; index++) {
				filters[index] = filters_vec[index].c_str();
			}
		}

		const char_t* paths = tinyfd_openFileDialog (title, defaultPath, numFilters, filters, NULL, 1);

		delete[] filters;

		if (!is_null_or_empty(paths)) {

			char_t sep = FD_STR('|');

			const char_t* start = paths,
						* cur = paths;

			while (*cur) {
				if (*cur == sep) {
					files.emplace_back(start, cur - start);
					start = cur + 1;
				}

				cur++;
			}

			files.emplace_back(start, cur - start);

		}

		return files;

	}


	const char_t* FileDialog::SaveFile (const char_t* title, const char_t* filter, const char_t* defaultPath) {

		std::vector<string_t> filters_vec = normalize_filters (filter);
		const int numFilters = filters_vec.size () > 0 ? 1 : 0;
		const char_t* filters[] = { numFilters > 0 ? filters_vec[0].c_str () : NULL };

		const char_t* path = tinyfd_saveFileDialog (title, defaultPath, numFilters, numFilters > 0 ? filters : NULL, NULL);

		if (!is_null_or_empty(path)) {

			return path;

		}

		return 0;

	}

#else // tinyfiledialogs fallback

	struct DialogRequest {

		SDL_Semaphore* done;
		char** files;           // NULL-terminated list of SDL_strdup'ed UTF-8 paths
		int count;
		int kind;               // 0 = open, 1 = open many, 2 = save, 3 = directory
		std::string title;
		std::string filter;
		std::string defaultPath;
		std::vector<SDL_DialogFileFilter> filters;

	};

	static void DialogCallback (void* userdata, const char* const* filelist, int filter) {

		DialogRequest* request = (DialogRequest*)userdata;

		if (filelist) {

			int count = 0;

			while (filelist[count]) {

				count++;

			}

			request->count = count;
			request->files = (char**)SDL_calloc (count + 1, sizeof (char*));

			for (int i = 0; i < count; i++) {

				request->files[i] = SDL_strdup (filelist[i]);

			}

		}

		SDL_SignalSemaphore (request->done);

	}

	static void ShowDialogOnMainThread (void* userdata) {

		DialogRequest* request = (DialogRequest*)userdata;
		SDL_DialogFileFilter* filters = request->filters.empty () ? NULL : request->filters.data ();

		switch (request->kind) {

			case 1:
				SDL_ShowOpenFileDialog (DialogCallback, request, NULL, filters, (int)request->filters.size (), request->defaultPath.c_str (), true);
				break;

			case 2:
				SDL_ShowSaveFileDialog (DialogCallback, request, NULL, filters, (int)request->filters.size (), request->defaultPath.c_str ());
				break;

			case 3:
				SDL_ShowOpenFolderDialog (DialogCallback, request, NULL, request->defaultPath.c_str (), false);
				break;

			default:
				SDL_ShowOpenFileDialog (DialogCallback, request, NULL, filters, (int)request->filters.size (), request->defaultPath.c_str (), false);
				break;

		}

	}

	// UTF-8 <-> char_t helpers (char_t is wchar_t only on Windows)
	static std::string WideToUTF8 (const char_t* input) {

		#ifdef HX_WINDOWS
		if (!input) return std::string ();
		int size = WideCharToMultiByte (CP_UTF8, 0, (LPCWSTR)input, -1, NULL, 0, NULL, NULL);
		std::string result (size > 0 ? size - 1 : 0, 0);
		if (size > 1) WideCharToMultiByte (CP_UTF8, 0, (LPCWSTR)input, -1, &result[0], size, NULL, NULL);
		return result;
		#else
		return input ? std::string (input) : std::string ();
		#endif

	}

	static string_t UTF8ToWide (const char* input) {

		#ifdef HX_WINDOWS
		if (!input) return string_t ();
		int size = MultiByteToWideChar (CP_UTF8, 0, input, -1, NULL, 0);
		string_t result (size > 0 ? size - 1 : 0, 0);
		if (size > 1) MultiByteToWideChar (CP_UTF8, 0, input, -1, (LPWSTR)&result[0], size);
		return result;
		#else
		return input ? string_t (input) : string_t ();
		#endif

	}

	// runs a dialog on the main thread and blocks the caller until the user
	// has answered; returns the chosen paths as UTF-8 strings (empty vector on
	// cancel)
	static std::vector<std::string> RunDialog (int kind, const char_t* title, const char_t* filter, const char_t* defaultPath) {

		DialogRequest request;
		request.done = SDL_CreateSemaphore (0);
		request.files = NULL;
		request.count = 0;
		request.kind = kind;
		request.title = WideToUTF8 (title);
		request.filter = filter ? WideToUTF8 (filter) : std::string ();
		request.defaultPath = defaultPath ? WideToUTF8 (defaultPath) : std::string ();

		// Lime filters are a comma-separated extension list ("png,jpg"); SDL3
		// wants "name" + "png;jpg" patterns
		if (!request.filter.empty ()) {

			std::string pattern;
			std::istringstream ss (request.filter);
			std::string line;

			while (std::getline (ss, line, ',')) {

				if (line.empty ()) continue;

				if (line.rfind ("*.", 0) == 0) line = line.substr (2);
				else if (line.rfind (".", 0) == 0) line = line.substr (1);

				if (!pattern.empty ()) pattern += ";";
				pattern += line;

			}

			if (!pattern.empty ()) {

				request.filters.push_back ({ "Supported files", pattern.c_str () });

			}

		}

		std::vector<std::string> results;

		bool queued = request.done && SDL_RunOnMainThread (ShowDialogOnMainThread, &request, false);

		if (queued) {

			// blocks this (worker) thread until the dialog callback fires
			SDL_WaitSemaphore (request.done);

			for (int i = 0; i < request.count; i++) {

				results.push_back (request.files[i]);

			}

		}

		if (request.files) {

			for (int i = 0; i < request.count; i++) {

				SDL_free (request.files[i]);

			}

			SDL_free (request.files);

		}

		if (request.done) {

			SDL_DestroySemaphore (request.done);

		}

		return results;

	}

	static string_t lastDialogPath;

	const char_t* FileDialog::OpenDirectory (const char_t* title, const char_t* filter, const char_t* defaultPath) {

		std::vector<std::string> results = RunDialog (3, title, filter, defaultPath);

		if (results.empty ()) return 0;

		lastDialogPath = UTF8ToWide (results[0].c_str ());
		return lastDialogPath.c_str ();

	}


	const char_t* FileDialog::OpenFile (const char_t* title, const char_t* filter, const char_t* defaultPath) {

		std::vector<std::string> results = RunDialog (0, title, filter, defaultPath);

		if (results.empty ()) return 0;

		lastDialogPath = UTF8ToWide (results[0].c_str ());
		return lastDialogPath.c_str ();

	}


	std::vector<FileDialog::string_view> FileDialog::OpenFiles (const char_t* title, const char_t* filter, const char_t* defaultPath) {

		std::vector<FileDialog::string_view> files;

		std::vector<std::string> results = RunDialog (1, title, filter, defaultPath);

		if (results.empty ()) return files;

		// tinyfiledialogs returned one '|'-separated string; join the paths so
		// the existing string_view splitting logic still applies
		std::string joined;

		for (size_t i = 0; i < results.size (); i++) {

			if (i > 0) joined += "|";
			joined += results[i];

		}

		static std::string lastDialogPaths;
		lastDialogPaths = joined;

		string_t wide = UTF8ToWide (lastDialogPaths.c_str ());
		static string_t lastDialogPathsWide;
		lastDialogPathsWide = wide;

		char_t sep = FD_STR('|');
		const char_t* start = lastDialogPathsWide.c_str ();
		const char_t* cur = start;

		while (*cur) {

			if (*cur == sep) {

				files.emplace_back (start, cur - start);
				start = cur + 1;

			}

			cur++;

		}

		files.emplace_back (start, cur - start);
		return files;

	}


	const char_t* FileDialog::SaveFile (const char_t* title, const char_t* filter, const char_t* defaultPath) {

		std::vector<std::string> results = RunDialog (2, title, filter, defaultPath);

		if (results.empty ()) return 0;

		lastDialogPath = UTF8ToWide (results[0].c_str ());
		return lastDialogPath.c_str ();

	}

#endif

}
