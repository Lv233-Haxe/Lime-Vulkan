#include <media/containers/MP3.h>
#include <system/System.h>


// dr_mp3 (public domain, zero dependencies) — the same decoder the vendored
// SDL_sound used, kept without the SDL2-only SDL_sound layer. Memory I/O only.
#define DR_MP3_IMPLEMENTATION
#define DR_MP3_NO_STDIO
#include "dr_mp3.h"


namespace lime {


	static bool ReadResource (Resource *resource, const unsigned char** outData, size_t* outSize, bool* owned) {

		if (resource->data) {

			*outData = resource->data->b;
			*outSize = resource->data->length;
			*owned = false;
			return (*outSize > 0);

		}

		if (resource->path) {

			FILE_HANDLE *file = lime::fopen (resource->path, "rb");

			if (!file) {

				return false;

			}

			lime::fseek (file, 0, SEEK_END);
			long size = lime::ftell (file);
			lime::fseek (file, 0, SEEK_SET);

			if (size <= 0) {

				lime::fclose (file);
				return false;

			}

			unsigned char* buffer = new unsigned char[size];
			size_t read = lime::fread (buffer, 1, size, file);
			lime::fclose (file);

			if (read != (size_t)size) {

				delete[] buffer;
				return false;

			}

			*outData = buffer;
			*outSize = size;
			*owned = true;
			return true;

		}

		return false;

	}


	bool MP3::Decode (Resource *resource, AudioBuffer *audioBuffer) {

		const unsigned char* data = NULL;
		size_t size = 0;
		bool owned = false;

		if (!ReadResource (resource, &data, &size, &owned)) {

			return false;

		}

		drmp3 mp3;

		if (!drmp3_init_memory (&mp3, data, size, NULL)) {

			if (owned) delete[] data;
			return false;

		}

		drmp3_uint64 totalFrames = drmp3_get_pcm_frame_count (&mp3);
		int channels = mp3.channels;
		int sampleRate = mp3.sampleRate;
		size_t pcmBytes = (size_t)(totalFrames * channels * sizeof (drmp3_int16));

		// decode into non-GC memory first: dr_mp3 keeps a pointer to the
		// (hxcpp GC-managed) source bytes, so no GC allocation may happen
		// between init and the last read — Resize could trigger a collection
		// that moves the source and leaves a dangling pointer inside drmp3
		drmp3_int16* pcm = (drmp3_int16*)malloc (pcmBytes);

		if (!pcm) {

			drmp3_uninit (&mp3);
			if (owned) delete[] data;
			return false;

		}

		drmp3_read_pcm_frames_s16 (&mp3, totalFrames, pcm);
		drmp3_uninit (&mp3);

		audioBuffer->data->Resize (pcmBytes);
		memcpy (audioBuffer->data->buffer->b, pcm, pcmBytes);
		free (pcm);

		audioBuffer->sampleRate = sampleRate;
		audioBuffer->channels = channels;
		audioBuffer->bitsPerSample = 16;

		if (owned) delete[] data;
		return true;

	}


}
