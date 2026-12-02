package lime.graphics.render;

#if (lime_cffi && (lime_opengl || lime_opengles) && (cpp || hl) && !macro && !lime_doc_gen)

/**
	The opcode set of the render-thread command stream.

	Every command starts with a 4-byte `Int32` opcode in `GLCommandBuffer.ops`,
	followed by the opcode's fixed argument list. Arguments are always written in
	declaration order:

	| encoded as | used for |
	|------------|----------|
	| `Int32` (4 bytes) | enums, sizes, object ids, bit masks, booleans |
	| `Float64` (8 bytes) | floats, raw `DataPointer` values |

	Because every opcode knows its own arity, the decoder never stores argument
	counts and never scans. `GLCommandBuffer.rInt()/rFloat()` advance by exactly
	the width of the argument they read, so a mis-encoded command corrupts
	everything after it - keep the encoder in `GLRecorder` and the decoder in
	`GLReplayer` in the same order.

	"Payload" commands (`BUFFER_DATA`, `BUFFER_SUB_DATA` and the uniform array
	uploads) are the only ones that read from the arena: the recorder copies the
	caller's bytes at record time (the source arrays are mutated every frame) and
	stores the arena offset instead of the address, so growing the arena mid-frame
	is safe.
**/
@:noDebug
enum abstract GLCommand(Int) from Int to Int
{
	// ---------------------------------------------------------------- state --
	var NOOP:Int = 0;

	var ACTIVE_TEXTURE:Int = 1; // (texture)
	var BIND_BUFFER:Int = 2; // (target, buffer)
	var BIND_BUFFER_BASE:Int = 3; // (target, index, buffer)
	var BIND_BUFFER_RANGE:Int = 4; // (target, index, buffer, offset, size)
	var BIND_FRAMEBUFFER:Int = 5; // (target, framebuffer)
	var BIND_RENDERBUFFER:Int = 6; // (target, renderbuffer)
	var BIND_TEXTURE:Int = 7; // (target, texture)
	var BIND_VERTEX_ARRAY:Int = 8; // (vertexArray)
	var BLEND_COLOR:Int = 9; // (r, g, b, a)
	var BLEND_EQUATION:Int = 10; // (mode)
	var BLEND_EQUATION_SEPARATE:Int = 11; // (modeRGB, modeAlpha)
	var BLEND_FUNC:Int = 12; // (sfactor, dfactor)
	var BLEND_FUNC_SEPARATE:Int = 13; // (srcRGB, dstRGB, srcAlpha, dstAlpha)
	var CLEAR:Int = 14; // (mask)
	var CLEAR_COLOR:Int = 15; // (r, g, b, a)
	var CLEAR_DEPTHF:Int = 16; // (depth)
	var CLEAR_STENCIL:Int = 17; // (s)
	var COLOR_MASK:Int = 18; // (r, g, b, a)
	var COPY_TEX_IMAGE_2D:Int = 19; // (target, level, internalformat, x, y, w, h, border)
	var COPY_TEX_SUB_IMAGE_2D:Int = 20; // (target, level, xoffset, yoffset, x, y, w, h)
	var CULL_FACE:Int = 21; // (mode)
	var DEPTH_FUNC:Int = 22; // (func)
	var DEPTH_MASK:Int = 23; // (flag)
	var DEPTH_RANGEF:Int = 24; // (zNear, zFar)
	var DISABLE:Int = 25; // (cap)
	var DISABLE_VERTEX_ATTRIB_ARRAY:Int = 26; // (index)
	var DRAW_ARRAYS:Int = 27; // (mode, first, count)
	var DRAW_ARRAYS_INSTANCED:Int = 28; // (mode, first, count, instanceCount)
	var DRAW_ELEMENTS:Int = 30; // (mode, count, type, offset)
	var DRAW_ELEMENTS_INSTANCED:Int = 31; // (mode, count, type, offset, instanceCount)
	var ENABLE:Int = 32; // (cap)
	var ENABLE_VERTEX_ATTRIB_ARRAY:Int = 33; // (index)
	var FINISH:Int = 34; // ()
	var FLUSH:Int = 35; // ()
	var FRONT_FACE:Int = 38; // (mode)
	var GENERATE_MIPMAP:Int = 39; // (target)
	var HINT:Int = 40; // (target, mode)
	var LINE_WIDTH:Int = 41; // (width)
	var PIXEL_STOREI:Int = 42; // (pname, param)
	var POLYGON_OFFSET:Int = 43; // (factor, units)
	var READ_BUFFER:Int = 44; // (src)
	var SAMPLE_COVERAGE:Int = 46; // (value, invert)
	var SCISSOR:Int = 47; // (x, y, w, h)
	var STENCIL_FUNC:Int = 48; // (func, ref, mask)
	var STENCIL_FUNC_SEPARATE:Int = 49; // (face, func, ref, mask)
	var STENCIL_MASK:Int = 50; // (mask)
	var STENCIL_MASK_SEPARATE:Int = 51; // (face, mask)
	var STENCIL_OP:Int = 52; // (fail, zfail, zpass)
	var STENCIL_OP_SEPARATE:Int = 53; // (face, fail, zfail, zpass)
	var TEX_PARAMETERF:Int = 54; // (target, pname, param)
	var TEX_PARAMETERI:Int = 55; // (target, pname, param)
	var USE_PROGRAM:Int = 56; // (program)
	var VALIDATE_PROGRAM:Int = 57; // (program)
	var VERTEX_ATTRIB_1F:Int = 58; // (index, v0)
	var VERTEX_ATTRIB_2F:Int = 59; // (index, v0, v1)
	var VERTEX_ATTRIB_3F:Int = 60; // (index, v0, v1, v2)
	var VERTEX_ATTRIB_4F:Int = 61; // (index, v0, v1, v2, v3)
	var VERTEX_ATTRIB_DIVISOR:Int = 62; // (index, divisor)
	var VERTEX_ATTRIB_POINTER:Int = 63; // (index, size, type, normalized, stride, offset)
	var VIEWPORT:Int = 64; // (x, y, w, h)
	var BUFFER_DATA:Int = 65; // (target, size, payload offset, usage)
	var BUFFER_SUB_DATA:Int = 66; // (target, dstByteOffset, size, payload offset)
	var UNIFORM_1F:Int = 67; // (location, v0)
	var UNIFORM_2F:Int = 68; // (location, v0, v1)
	var UNIFORM_3F:Int = 69; // (location, v0, v1, v2)
	var UNIFORM_4F:Int = 70; // (location, v0, v1, v2, v3)
	var UNIFORM_1I:Int = 71; // (location, v0)
	var UNIFORM_2I:Int = 72; // (location, v0, v1)
	var UNIFORM_3I:Int = 73; // (location, v0, v1, v2)
	var UNIFORM_4I:Int = 74; // (location, v0, v1, v2, v3)
	var UNIFORM_1FV:Int = 75; // (location, count, payload offset)
	var UNIFORM_2FV:Int = 76; // (location, count, payload offset)
	var UNIFORM_3FV:Int = 77; // (location, count, payload offset)
	var UNIFORM_4FV:Int = 78; // (location, count, payload offset)
	var UNIFORM_1IV:Int = 79; // (location, count, payload offset)
	var UNIFORM_2IV:Int = 80; // (location, count, payload offset)
	var UNIFORM_3IV:Int = 81; // (location, count, payload offset)
	var UNIFORM_4IV:Int = 82; // (location, count, payload offset)
	var UNIFORM_MATRIX_2FV:Int = 83; // (location, count, transpose, payload offset)
	var UNIFORM_MATRIX_3FV:Int = 84; // (location, count, transpose, payload offset)
	var UNIFORM_MATRIX_4FV:Int = 85; // (location, count, transpose, payload offset)
	var UNIFORM_MATRIX_2X3FV:Int = 86; // (location, count, transpose, payload offset)
	var UNIFORM_MATRIX_2X4FV:Int = 87; // (location, count, transpose, payload offset)
	var UNIFORM_MATRIX_3X2FV:Int = 88; // (location, count, transpose, payload offset)
	var UNIFORM_MATRIX_3X4FV:Int = 89; // (location, count, transpose, payload offset)
	var UNIFORM_MATRIX_4X2FV:Int = 90; // (location, count, transpose, payload offset)
	var UNIFORM_MATRIX_4X3FV:Int = 91; // (location, count, transpose, payload offset)

	// --- payload texture uploads (arena copy; used to be synchronous requests
	//     that blocked the game thread for the whole upload) ---
	var TEX_IMAGE_2D_DATA:Int = 92; // (target, level, internalformat, width, height, border, format, type, payload offset)
	var TEX_SUB_IMAGE_2D_DATA:Int = 93; // (target, level, xoffset, yoffset, width, height, format, type, payload offset)
	var COMPRESSED_TEX_IMAGE_2D_DATA:Int = 94; // (target, level, internalformat, width, height, border, imageSize, payload offset)
	var COMPRESSED_TEX_SUB_IMAGE_2D_DATA:Int = 95; // (target, level, xoffset, yoffset, width, height, format, imageSize, payload offset)

	// --- object deletes (used to be FIFO sync requests that waited for the
	//     whole queued backlog to replay before each delete) ---
	var DELETE_BUFFER_CMD:Int = 96; // (id)
	var DELETE_FRAMEBUFFER_CMD:Int = 97; // (id)
	var DELETE_PROGRAM_CMD:Int = 98; // (id)
	var DELETE_QUERY_CMD:Int = 99; // (id)
	var DELETE_RENDERBUFFER_CMD:Int = 100; // (id)
	var DELETE_SAMPLER_CMD:Int = 101; // (id)
	var DELETE_SHADER_CMD:Int = 102; // (id)
	var DELETE_SYNC_CMD:Int = 103; // (id)
	var DELETE_TEXTURE_CMD:Int = 104; // (id)
	var DELETE_TRANSFORM_FEEDBACK_CMD:Int = 105; // (id)
	var DELETE_VERTEX_ARRAY_CMD:Int = 106; // (id)
}

/**
	The opcodes that are **not** recorded but executed synchronously on the render
	thread, because they either return a value or need a live pointer/Haxe object.
	The recorder blocks on a semaphore until the render thread has executed them
	(see `GLRenderThread.invokeSync`).
**/
@:noDebug
enum abstract GLSyncOp(Int) from Int to Int
{
	var NONE:Int = 0;

	// --- object lifetime (Haxe-side registry is updated on the game thread) ---
	var CREATE_BUFFER:Int = 1000;
	var CREATE_FRAMEBUFFER:Int = 1001;
	var CREATE_PROGRAM:Int = 1002;
	var CREATE_QUERY:Int = 1003;
	var CREATE_RENDERBUFFER:Int = 1004;
	var CREATE_SAMPLER:Int = 1005;
	var CREATE_SHADER:Int = 1006;
	var CREATE_TEXTURE:Int = 1007;
	var CREATE_TRANSFORM_FEEDBACK:Int = 1008;
	var CREATE_VERTEX_ARRAY:Int = 1009;

	var DELETE_BUFFER:Int = 1020;
	var DELETE_FRAMEBUFFER:Int = 1021;
	var DELETE_PROGRAM:Int = 1022;
	var DELETE_QUERY:Int = 1023;
	var DELETE_RENDERBUFFER:Int = 1024;
	var DELETE_SAMPLER:Int = 1025;
	var DELETE_SHADER:Int = 1026;
	var DELETE_SYNC:Int = 1027;
	var DELETE_TEXTURE:Int = 1028;
	var DELETE_TRANSFORM_FEEDBACK:Int = 1029;
	var DELETE_VERTEX_ARRAY:Int = 1030;

	// --- program / shader build (rare, ordered, and the caller waits anyway) ---
	var ATTACH_SHADER:Int = 1040;
	var DETACH_SHADER:Int = 1041;
	var BIND_ATTRIB_LOCATION:Int = 1042;
	var COMPILE_SHADER:Int = 1043;
	var LINK_PROGRAM:Int = 1044;
	var SHADER_SOURCE:Int = 1045;
	var SHADER_BINARY:Int = 1046;
	var PROGRAM_BINARY:Int = 1047;
	var RELEASE_SHADER_COMPILER:Int = 1048;

	// --- queries (return a value) ---
	var GET_ERROR:Int = 1060;
	var GET_PARAMETER:Int = 1061;
	var GET_STRING:Int = 1062;
	var GET_INTEGER:Int = 1063;
	var GET_BOOLEAN:Int = 1064;
	var GET_FLOAT:Int = 1065;
	var GET_PROGRAM_PARAMETER:Int = 1066;
	var GET_SHADER_PARAMETER:Int = 1067;
	var GET_PROGRAMI:Int = 1068;
	var GET_SHADERI:Int = 1069;
	var GET_PROGRAM_INFO_LOG:Int = 1070;
	var GET_SHADER_INFO_LOG:Int = 1071;
	var GET_SHADER_SOURCE:Int = 1072;
	var GET_ATTRIB_LOCATION:Int = 1073;
	var GET_UNIFORM_LOCATION:Int = 1074;
	var GET_ACTIVE_ATTRIB:Int = 1075;
	var GET_ACTIVE_UNIFORM:Int = 1076;
	var GET_EXTENSION:Int = 1077;
	var GET_SUPPORTED_EXTENSIONS:Int = 1078;
	var GET_CONTEXT_ATTRIBUTES:Int = 1079;
	var GET_SHADER_PRECISION_FORMAT:Int = 1080;
	var GET_ATTACHED_SHADERS:Int = 1081;
	var GET_BUFFER_PARAMETER:Int = 1082;
	var GET_TEX_PARAMETER:Int = 1083;
	var GET_TEX_PARAMETERF:Int = 1084;
	var GET_TEX_PARAMETERI:Int = 1085;
	var CHECK_FRAMEBUFFER_STATUS:Int = 1086;
	var IS_ENABLED:Int = 1087;
	var IS_TEXTURE:Int = 1088;
	var IS_BUFFER:Int = 1089;
	var IS_FRAMEBUFFER:Int = 1090;
	var IS_PROGRAM:Int = 1091;
	var IS_SHADER:Int = 1092;
	var IS_RENDERBUFFER:Int = 1093;
	var GET_UNIFORMF:Int = 1094;
	var GET_UNIFORMI:Int = 1095;

	// --- uploads with a live client pointer (rare; size is not always explicit) ---
	var TEX_IMAGE_2D:Int = 1100;
	var TEX_SUB_IMAGE_2D:Int = 1101;
	var COMPRESSED_TEX_IMAGE_2D:Int = 1102;
	var COMPRESSED_TEX_SUB_IMAGE_2D:Int = 1103;
	var GET_BUFFER_SUB_DATA:Int = 1104;
	var DRAW_BUFFERS:Int = 1105; // takes a Haxe Array<Int>, so it cannot be encoded

	// --- framebuffer / renderbuffer storage: they act on the *bound* object,
	//     so the render thread re-applies the shadow binding first ---
	var FRAMEBUFFER_RENDERBUFFER:Int = 1110;
	var FRAMEBUFFER_TEXTURE_2D:Int = 1111;
	var RENDERBUFFER_STORAGE:Int = 1112;

	// --- readback: forces the recorded frame to be replayed first ---
	var READ_PIXELS:Int = 1200;

	// --- window state that must run where the context is current ---
	var SET_VSYNC:Int = 1300;
}

#end
