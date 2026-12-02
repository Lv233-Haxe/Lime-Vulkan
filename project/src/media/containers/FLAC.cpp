#include <media/containers/FLAC.h>
#include <system/System.h>


// dr_flac (public domain, zero dependencies) — the same decoder the vendored
// SDL_sound used, kept without the SDL2-only SDL_sound layer. Memory I/O only.
#define DR_FLAC_IMPLEMENTATION
#define DR_FLAC_NO_STDIO
#include "dr_flac.h"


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


	bool FLAC::Decode (Resource *resource, AudioBuffer *audioBuffer) {

		const unsigned char* data = NULL;
		size_t size = 0;
		bool owned = false;

		if (!ReadResource (resource, &data, &size, &owned)) {

			return false;

		}

		drflac* flac = drflac_open_memory (data, size, NULL);

		if (!flac) {

			if (owned) delete[] data;
			return false;

		}

		drflac_uint64 totalFrames = flac->totalPCMFrameCount;
		int channels = flac->channels;
		int sampleRate = flac->sampleRate;
		size_t pcmBytes = (size_t)(totalFrames * channels * sizeof (drflac_int16));

		// decode into non-GC memory first: dr_flac keeps a pointer to the
		// (hxcpp GC-managed) source bytes, so no GC allocation may happen
		// while the decoder is open
		drflac_int16* pcm = (drflac_int16*)malloc (pcmBytes);

		if (!pcm) {

			drflac_close (flac);
			if (owned) delete[] data;
			return false;

		}

		drflac_read_pcm_frames_s16 (flac, totalFrames, pcm);
		drflac_close (flac);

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
