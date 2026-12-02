#ifndef LIME_MEDIA_CONTAINERS_FLAC_H
#define LIME_MEDIA_CONTAINERS_FLAC_H


#include <media/AudioBuffer.h>
#include <utils/Resource.h>


namespace lime {


	class FLAC {


		public:

			static bool Decode (Resource *resource, AudioBuffer *audioBuffer);


	};


}


#endif
