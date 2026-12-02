package lime.graphics.render;

#if (lime_cffi && (lime_opengl || lime_opengles) && (cpp || hl) && !macro && !lime_doc_gen)

import lime.graphics.opengl.GL.GLObject;
import lime.graphics.opengl.GL.GLObjectType;
import lime.graphics.render.GLCommand;
import lime.graphics.render.GLCommand.GLSyncOp;
import lime.utils.DataPointer;
import lime._internal.backend.native.NativeCFFI;
import lime._internal.backend.native.NativeOpenGLRenderContext;

/**
	Runs on the render thread. Decodes a `GLCommandBuffer` and issues the GL
	calls through lime's CFFI bindings with **raw object ids** - no `GLObject`
	wrapper lookups on the hot path.

	Synchronous requests are executed through the real `NativeOpenGLRenderContext`
	so every marshalling detail (the `getParameter` dispatch, extension object
	construction, info-log strings) is the original, tested lime code rather than
	a re-implementation.
**/
@:noDebug
@:access(lime._internal.backend.native.NativeCFFI)
class GLReplayer
{
	private static inline var GL_UNPACK_ALIGNMENT:Int = 0x0CF5;

	/** The original GL context object; used for synchronous calls. **/
	private var realGL:NativeOpenGLRenderContext;

	// The render thread's OWN idea of the GL state produced by the command
	// stream. openfl caches its texture unit on the game thread and only emits
	// activeTexture when that cache changes, so a synchronous request must not
	// leave the real unit (or bindings) different from what the stream last
	// set: the next frame would trust its cache and bind into the wrong unit.
	// Bindings are tracked per unit and per target because a texture unit keeps
	// a separate binding for TEXTURE_2D / CUBE_MAP / TEXTURE_3D.
	private var streamActiveTexture:Int = 0x84C0; // GL.TEXTURE0
	private var streamTexture2DIds:Array<Int> = [];
	private var streamTextureCubeIds:Array<Int> = [];
	private var streamTexture3DIds:Array<Int> = [];
	private var streamFramebufferId:Int = 0;
	private var streamReadFramebufferId:Int = 0;
	private var streamDrawFramebufferId:Int = 0;
	private var streamRenderbufferId:Int = 0;
	private var streamArrayBufferId:Int = 0;
	private var streamElementArrayBufferId:Int = 0;
	private var streamUnpackAlignment:Int = 4;
	private var streamPackAlignment:Int = 4;

	public function new(realGL:NativeOpenGLRenderContext)
	{
		this.realGL = realGL;
	}

	private inline function __textureUnit(texture:Int):Int
	{
		var unit:Int = texture - 0x84C0; // GL.TEXTURE0
		return unit < 0 ? 0 : unit;
	}

	private function __textureIds(target:Int):Array<Int>
	{
		return switch (target)
		{
			case 0x8513: streamTextureCubeIds; // GL.TEXTURE_CUBE_MAP
			case 0x806F: streamTexture3DIds; // GL.TEXTURE_3D
			default: streamTexture2DIds;
		};
	}

	private function __textureIdAt(target:Int, unit:Int):Int
	{
		var ids:Array<Int> = __textureIds(target);
		return unit < ids.length ? ids[unit] : 0;
	}

	private function __noteTextureBinding(unit:Int, target:Int, texture:Int):Void
	{
		var ids:Array<Int> = __textureIds(target);
		while (ids.length <= unit)
		{
			ids.push(0);
		}

		ids[unit] = texture;
	}

	private inline function __framebufferAt(target:Int):Int
	{
		return target == 0x8CA8 ? streamReadFramebufferId : (target == 0x8CA9 ? streamDrawFramebufferId : streamFramebufferId);
	}

	private function __framebufferNeedsBind(target:Int, framebuffer:Int):Bool
	{
		if (target == 0x8D40) // GL.FRAMEBUFFER
		{
			return streamReadFramebufferId != framebuffer || streamDrawFramebufferId != framebuffer;
		}

		return __framebufferAt(target) != framebuffer;
	}

	// ---------------------------------------------------------------------------
	// command stream
	// ---------------------------------------------------------------------------

	public function replay(buffer:GLCommandBuffer):Int
	{
		var end:Int = buffer.opsLength;
		if (end == 0) return 0;

		buffer.readPos = 0;
		var base:DataPointer = buffer.dataPointer();
		var commands:Int = 0;

		while (buffer.readPos < end)
		{
			var command:Int = buffer.rInt();
			commands++;

			switch (command)
			{
				case GLCommand.ACTIVE_TEXTURE:
					var texture:Int = buffer.rInt();
					streamActiveTexture = texture;
					NativeCFFI.lime_gl_active_texture(texture);

				case GLCommand.BIND_BUFFER:
					var target:Int = buffer.rInt();
					var bufferId:Int = buffer.rInt();
					if (target == 0x8892) streamArrayBufferId = bufferId;
					else if (target == 0x8B8D) streamElementArrayBufferId = bufferId;
					NativeCFFI.lime_gl_bind_buffer(target, bufferId);

				case GLCommand.BIND_BUFFER_BASE:
					var target:Int = buffer.rInt();
					var index:Int = buffer.rInt();
					var bufferId:Int = buffer.rInt();
					NativeCFFI.lime_gl_bind_buffer_base(target, index, bufferId);

				case GLCommand.BIND_BUFFER_RANGE:
					var target:Int = buffer.rInt();
					var index:Int = buffer.rInt();
					var bufferId:Int = buffer.rInt();
					var offset:Float = buffer.rFloat();
					var size:Int = buffer.rInt();
					NativeCFFI.lime_gl_bind_buffer_range(target, index, bufferId, DataPointer.fromAddress(offset), size);

				case GLCommand.BIND_FRAMEBUFFER:
					var target:Int = buffer.rInt();
					var framebuffer:Int = buffer.rInt();
					if (target == 0x8CA8) // GL.READ_FRAMEBUFFER
					{
						streamReadFramebufferId = framebuffer;
					}
					else if (target == 0x8CA9) // GL.DRAW_FRAMEBUFFER
					{
						streamDrawFramebufferId = framebuffer;
					}
					else
					{
						streamFramebufferId = framebuffer;
						streamReadFramebufferId = framebuffer;
						streamDrawFramebufferId = framebuffer;
					}
					NativeCFFI.lime_gl_bind_framebuffer(target, framebuffer);

				case GLCommand.BIND_RENDERBUFFER:
					var target:Int = buffer.rInt();
					var renderbuffer:Int = buffer.rInt();
					streamRenderbufferId = renderbuffer;
					NativeCFFI.lime_gl_bind_renderbuffer(target, renderbuffer);

				case GLCommand.BIND_TEXTURE:
					var target:Int = buffer.rInt();
					var texture:Int = buffer.rInt();
					__noteTextureBinding(__textureUnit(streamActiveTexture), target, texture);
					NativeCFFI.lime_gl_bind_texture(target, texture);

				case GLCommand.BIND_VERTEX_ARRAY:
					var vertexArray:Int = buffer.rInt();
					NativeCFFI.lime_gl_bind_vertex_array(vertexArray);

				case GLCommand.BLEND_COLOR:
					var r:Float = buffer.rFloat();
					var g:Float = buffer.rFloat();
					var b:Float = buffer.rFloat();
					var a:Float = buffer.rFloat();
					NativeCFFI.lime_gl_blend_color(r, g, b, a);

				case GLCommand.BLEND_EQUATION:
					var mode:Int = buffer.rInt();
					NativeCFFI.lime_gl_blend_equation(mode);

				case GLCommand.BLEND_EQUATION_SEPARATE:
					var modeRGB:Int = buffer.rInt();
					var modeAlpha:Int = buffer.rInt();
					NativeCFFI.lime_gl_blend_equation_separate(modeRGB, modeAlpha);

				case GLCommand.BLEND_FUNC:
					var sfactor:Int = buffer.rInt();
					var dfactor:Int = buffer.rInt();
					NativeCFFI.lime_gl_blend_func(sfactor, dfactor);

				case GLCommand.BLEND_FUNC_SEPARATE:
					var srcRGB:Int = buffer.rInt();
					var dstRGB:Int = buffer.rInt();
					var srcAlpha:Int = buffer.rInt();
					var dstAlpha:Int = buffer.rInt();
					NativeCFFI.lime_gl_blend_func_separate(srcRGB, dstRGB, srcAlpha, dstAlpha);

				case GLCommand.CLEAR:
					var mask:Int = buffer.rInt();
					NativeCFFI.lime_gl_clear(mask);

				case GLCommand.CLEAR_COLOR:
					var r:Float = buffer.rFloat();
					var g:Float = buffer.rFloat();
					var b:Float = buffer.rFloat();
					var a:Float = buffer.rFloat();
					NativeCFFI.lime_gl_clear_color(r, g, b, a);

				case GLCommand.CLEAR_DEPTHF:
					var depth:Float = buffer.rFloat();
					NativeCFFI.lime_gl_clear_depthf(depth);

				case GLCommand.CLEAR_STENCIL:
					var s:Int = buffer.rInt();
					NativeCFFI.lime_gl_clear_stencil(s);

				case GLCommand.COLOR_MASK:
					var r:Bool = buffer.rBool();
					var g:Bool = buffer.rBool();
					var b:Bool = buffer.rBool();
					var a:Bool = buffer.rBool();
					NativeCFFI.lime_gl_color_mask(r, g, b, a);

				case GLCommand.COPY_TEX_IMAGE_2D:
					var target:Int = buffer.rInt();
					var level:Int = buffer.rInt();
					var internalformat:Int = buffer.rInt();
					var x:Int = buffer.rInt();
					var y:Int = buffer.rInt();
					var width:Int = buffer.rInt();
					var height:Int = buffer.rInt();
					var border:Int = buffer.rInt();
					NativeCFFI.lime_gl_copy_tex_image_2d(target, level, internalformat, x, y, width, height, border);

				case GLCommand.COPY_TEX_SUB_IMAGE_2D:
					var target:Int = buffer.rInt();
					var level:Int = buffer.rInt();
					var xoffset:Int = buffer.rInt();
					var yoffset:Int = buffer.rInt();
					var x:Int = buffer.rInt();
					var y:Int = buffer.rInt();
					var width:Int = buffer.rInt();
					var height:Int = buffer.rInt();
					NativeCFFI.lime_gl_copy_tex_sub_image_2d(target, level, xoffset, yoffset, x, y, width, height);

				case GLCommand.CULL_FACE:
					var mode:Int = buffer.rInt();
					NativeCFFI.lime_gl_cull_face(mode);

				case GLCommand.DEPTH_FUNC:
					var func:Int = buffer.rInt();
					NativeCFFI.lime_gl_depth_func(func);

				case GLCommand.DEPTH_MASK:
					var flag:Bool = buffer.rBool();
					NativeCFFI.lime_gl_depth_mask(flag);

				case GLCommand.DEPTH_RANGEF:
					var zNear:Float = buffer.rFloat();
					var zFar:Float = buffer.rFloat();
					NativeCFFI.lime_gl_depth_rangef(zNear, zFar);

				case GLCommand.DISABLE:
					var cap:Int = buffer.rInt();
					NativeCFFI.lime_gl_disable(cap);

				case GLCommand.DISABLE_VERTEX_ATTRIB_ARRAY:
					var index:Int = buffer.rInt();
					NativeCFFI.lime_gl_disable_vertex_attrib_array(index);

				case GLCommand.DRAW_ARRAYS:
					var mode:Int = buffer.rInt();
					var first:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					NativeCFFI.lime_gl_draw_arrays(mode, first, count);

				case GLCommand.DRAW_ARRAYS_INSTANCED:
					var mode:Int = buffer.rInt();
					var first:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var instanceCount:Int = buffer.rInt();
					NativeCFFI.lime_gl_draw_arrays_instanced(mode, first, count, instanceCount);

				case GLCommand.DRAW_ELEMENTS:
					var mode:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var type:Int = buffer.rInt();
					var offset:Float = buffer.rFloat();
					NativeCFFI.lime_gl_draw_elements(mode, count, type, DataPointer.fromAddress(offset));

				case GLCommand.DRAW_ELEMENTS_INSTANCED:
					var mode:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var type:Int = buffer.rInt();
					var offset:Float = buffer.rFloat();
					var instanceCount:Int = buffer.rInt();
					NativeCFFI.lime_gl_draw_elements_instanced(mode, count, type, DataPointer.fromAddress(offset), instanceCount);

				case GLCommand.ENABLE:
					var cap:Int = buffer.rInt();
					NativeCFFI.lime_gl_enable(cap);

				case GLCommand.ENABLE_VERTEX_ATTRIB_ARRAY:
					var index:Int = buffer.rInt();
					NativeCFFI.lime_gl_enable_vertex_attrib_array(index);

				case GLCommand.FINISH:
					NativeCFFI.lime_gl_finish();

				case GLCommand.FLUSH:
					NativeCFFI.lime_gl_flush();

				case GLCommand.FRONT_FACE:
					var mode:Int = buffer.rInt();
					NativeCFFI.lime_gl_front_face(mode);

				case GLCommand.GENERATE_MIPMAP:
					var target:Int = buffer.rInt();
					NativeCFFI.lime_gl_generate_mipmap(target);

				case GLCommand.HINT:
					var target:Int = buffer.rInt();
					var mode:Int = buffer.rInt();
					NativeCFFI.lime_gl_hint(target, mode);

				case GLCommand.LINE_WIDTH:
					var width:Float = buffer.rFloat();
					NativeCFFI.lime_gl_line_width(width);

				case GLCommand.PIXEL_STOREI:
					var pname:Int = buffer.rInt();
					var param:Int = buffer.rInt();
					if (pname == 0x0CF5) streamUnpackAlignment = param;
					else if (pname == 0x0D05) streamPackAlignment = param;
					NativeCFFI.lime_gl_pixel_storei(pname, param);

				case GLCommand.POLYGON_OFFSET:
					var factor:Float = buffer.rFloat();
					var units:Float = buffer.rFloat();
					NativeCFFI.lime_gl_polygon_offset(factor, units);

				case GLCommand.READ_BUFFER:
					var src:Int = buffer.rInt();
					NativeCFFI.lime_gl_read_buffer(src);

				case GLCommand.SAMPLE_COVERAGE:
					var value:Float = buffer.rFloat();
					var invert:Bool = buffer.rBool();
					NativeCFFI.lime_gl_sample_coverage(value, invert);

				case GLCommand.SCISSOR:
					var x:Int = buffer.rInt();
					var y:Int = buffer.rInt();
					var width:Int = buffer.rInt();
					var height:Int = buffer.rInt();
					NativeCFFI.lime_gl_scissor(x, y, width, height);

				case GLCommand.STENCIL_FUNC:
					var func:Int = buffer.rInt();
					var ref:Int = buffer.rInt();
					var mask:Int = buffer.rInt();
					NativeCFFI.lime_gl_stencil_func(func, ref, mask);

				case GLCommand.STENCIL_FUNC_SEPARATE:
					var face:Int = buffer.rInt();
					var func:Int = buffer.rInt();
					var ref:Int = buffer.rInt();
					var mask:Int = buffer.rInt();
					NativeCFFI.lime_gl_stencil_func_separate(face, func, ref, mask);

				case GLCommand.STENCIL_MASK:
					var mask:Int = buffer.rInt();
					NativeCFFI.lime_gl_stencil_mask(mask);

				case GLCommand.STENCIL_MASK_SEPARATE:
					var face:Int = buffer.rInt();
					var mask:Int = buffer.rInt();
					NativeCFFI.lime_gl_stencil_mask_separate(face, mask);

				case GLCommand.STENCIL_OP:
					var fail:Int = buffer.rInt();
					var zfail:Int = buffer.rInt();
					var zpass:Int = buffer.rInt();
					NativeCFFI.lime_gl_stencil_op(fail, zfail, zpass);

				case GLCommand.STENCIL_OP_SEPARATE:
					var face:Int = buffer.rInt();
					var fail:Int = buffer.rInt();
					var zfail:Int = buffer.rInt();
					var zpass:Int = buffer.rInt();
					NativeCFFI.lime_gl_stencil_op_separate(face, fail, zfail, zpass);

				case GLCommand.TEX_PARAMETERF:
					var target:Int = buffer.rInt();
					var pname:Int = buffer.rInt();
					var param:Float = buffer.rFloat();
					NativeCFFI.lime_gl_tex_parameterf(target, pname, param);

				case GLCommand.TEX_PARAMETERI:
					var target:Int = buffer.rInt();
					var pname:Int = buffer.rInt();
					var param:Int = buffer.rInt();
					NativeCFFI.lime_gl_tex_parameteri(target, pname, param);

				case GLCommand.USE_PROGRAM:
					var program:Int = buffer.rInt();
					NativeCFFI.lime_gl_use_program(program);

				case GLCommand.VALIDATE_PROGRAM:
					var program:Int = buffer.rInt();
					NativeCFFI.lime_gl_validate_program(program);

				case GLCommand.VERTEX_ATTRIB_1F:
					var index:Int = buffer.rInt();
					var v0:Float = buffer.rFloat();
					NativeCFFI.lime_gl_vertex_attrib1f(index, v0);

				case GLCommand.VERTEX_ATTRIB_2F:
					var index:Int = buffer.rInt();
					var v0:Float = buffer.rFloat();
					var v1:Float = buffer.rFloat();
					NativeCFFI.lime_gl_vertex_attrib2f(index, v0, v1);

				case GLCommand.VERTEX_ATTRIB_3F:
					var index:Int = buffer.rInt();
					var v0:Float = buffer.rFloat();
					var v1:Float = buffer.rFloat();
					var v2:Float = buffer.rFloat();
					NativeCFFI.lime_gl_vertex_attrib3f(index, v0, v1, v2);

				case GLCommand.VERTEX_ATTRIB_4F:
					var index:Int = buffer.rInt();
					var v0:Float = buffer.rFloat();
					var v1:Float = buffer.rFloat();
					var v2:Float = buffer.rFloat();
					var v3:Float = buffer.rFloat();
					NativeCFFI.lime_gl_vertex_attrib4f(index, v0, v1, v2, v3);

				case GLCommand.VERTEX_ATTRIB_DIVISOR:
					var index:Int = buffer.rInt();
					var divisor:Int = buffer.rInt();
					NativeCFFI.lime_gl_vertex_attrib_divisor(index, divisor);

				case GLCommand.VERTEX_ATTRIB_POINTER:
					var index:Int = buffer.rInt();
					var size:Int = buffer.rInt();
					var type:Int = buffer.rInt();
					var normalized:Bool = buffer.rBool();
					var stride:Int = buffer.rInt();
					var offset:Float = buffer.rFloat();
					NativeCFFI.lime_gl_vertex_attrib_pointer(index, size, type, normalized, stride, DataPointer.fromAddress(offset));

				case GLCommand.VIEWPORT:
					var x:Int = buffer.rInt();
					var y:Int = buffer.rInt();
					var width:Int = buffer.rInt();
					var height:Int = buffer.rInt();
					NativeCFFI.lime_gl_viewport(x, y, width, height);

				case GLCommand.BUFFER_DATA:
					var target:Int = buffer.rInt();
					var size:Int = buffer.rInt();
					var offset:Int = buffer.rInt();
					var usage:Int = buffer.rInt();
					var ptr:DataPointer = offset < 0 ? cast 0 : base + offset; // -1 = null source
					NativeCFFI.lime_gl_buffer_data(target, size, ptr, usage);

				case GLCommand.BUFFER_SUB_DATA:
					var target:Int = buffer.rInt();
					var dstByteOffset:Int = buffer.rInt();
					var size:Int = buffer.rInt();
					var offset:Int = buffer.rInt();
					var ptr:DataPointer = offset < 0 ? cast 0 : base + offset; // -1 = null source
					NativeCFFI.lime_gl_buffer_sub_data(target, dstByteOffset, size, ptr);

				// payload texture uploads (formerly synchronous requests): replay in
				// stream order, so the unit/binding/alignment state is exactly what
				// the recorder had at record time - no shadow restore needed here.
				// offset -1 = the record-time pointer was null (texImage2D storage
				// allocation), replay with a null DataPointer to keep the semantics.
				case GLCommand.TEX_IMAGE_2D_DATA:
					var target:Int = buffer.rInt();
					var level:Int = buffer.rInt();
					var internalformat:Int = buffer.rInt();
					var width:Int = buffer.rInt();
					var height:Int = buffer.rInt();
					var border:Int = buffer.rInt();
					var format:Int = buffer.rInt();
					var type:Int = buffer.rInt();
					var offset:Int = buffer.rInt();
					var ptr:DataPointer = offset < 0 ? cast 0 : base + offset;
					NativeCFFI.lime_gl_tex_image_2d(target, level, internalformat, width, height, border, format, type, ptr);

				case GLCommand.TEX_SUB_IMAGE_2D_DATA:
					var target:Int = buffer.rInt();
					var level:Int = buffer.rInt();
					var xoffset:Int = buffer.rInt();
					var yoffset:Int = buffer.rInt();
					var width:Int = buffer.rInt();
					var height:Int = buffer.rInt();
					var format:Int = buffer.rInt();
					var type:Int = buffer.rInt();
					var offset:Int = buffer.rInt();
					var ptr:DataPointer = offset < 0 ? cast 0 : base + offset;
					NativeCFFI.lime_gl_tex_sub_image_2d(target, level, xoffset, yoffset, width, height, format, type, ptr);

				case GLCommand.COMPRESSED_TEX_IMAGE_2D_DATA:
					var target:Int = buffer.rInt();
					var level:Int = buffer.rInt();
					var internalformat:Int = buffer.rInt();
					var width:Int = buffer.rInt();
					var height:Int = buffer.rInt();
					var border:Int = buffer.rInt();
					var imageSize:Int = buffer.rInt();
					var offset:Int = buffer.rInt();
					var ptr:DataPointer = offset < 0 ? cast 0 : base + offset;
					NativeCFFI.lime_gl_compressed_tex_image_2d(target, level, internalformat, width, height, border, imageSize, ptr);

				case GLCommand.COMPRESSED_TEX_SUB_IMAGE_2D_DATA:
					var target:Int = buffer.rInt();
					var level:Int = buffer.rInt();
					var xoffset:Int = buffer.rInt();
					var yoffset:Int = buffer.rInt();
					var width:Int = buffer.rInt();
					var height:Int = buffer.rInt();
					var format:Int = buffer.rInt();
					var imageSize:Int = buffer.rInt();
					var offset:Int = buffer.rInt();
					var ptr:DataPointer = offset < 0 ? cast 0 : base + offset;
					NativeCFFI.lime_gl_compressed_tex_sub_image_2d(target, level, xoffset, yoffset, width, height, format, imageSize, ptr);

				// async in-stream deletes: the C++ registry entry is removed HERE
				// (replay time) via deregister_by_id — the recorder no longer
				// deregisters eagerly, so queued frames that still reference the id
				// resolve it correctly. Each opcode knows its GLObjectType.
				case GLCommand.DELETE_BUFFER_CMD:
					var id:Int = buffer.rInt();
					NativeCFFI.lime_gl_object_deregister_by_id(GLObjectType.BUFFER, id);
					NativeCFFI.lime_gl_delete_buffer(id);

				case GLCommand.DELETE_FRAMEBUFFER_CMD:
					var id:Int = buffer.rInt();
					NativeCFFI.lime_gl_object_deregister_by_id(GLObjectType.FRAMEBUFFER, id);
					NativeCFFI.lime_gl_delete_framebuffer(id);

				case GLCommand.DELETE_PROGRAM_CMD:
					var id:Int = buffer.rInt();
					NativeCFFI.lime_gl_object_deregister_by_id(GLObjectType.PROGRAM, id);
					NativeCFFI.lime_gl_delete_program(id);

				case GLCommand.DELETE_QUERY_CMD:
					var id:Int = buffer.rInt();
					NativeCFFI.lime_gl_object_deregister_by_id(GLObjectType.QUERY, id);
					NativeCFFI.lime_gl_delete_query(id);

				case GLCommand.DELETE_RENDERBUFFER_CMD:
					var id:Int = buffer.rInt();
					NativeCFFI.lime_gl_object_deregister_by_id(GLObjectType.RENDERBUFFER, id);
					NativeCFFI.lime_gl_delete_renderbuffer(id);

				case GLCommand.DELETE_SAMPLER_CMD:
					var id:Int = buffer.rInt();
					NativeCFFI.lime_gl_object_deregister_by_id(GLObjectType.SAMPLER, id);
					NativeCFFI.lime_gl_delete_sampler(id);

				case GLCommand.DELETE_SHADER_CMD:
					var id:Int = buffer.rInt();
					NativeCFFI.lime_gl_object_deregister_by_id(GLObjectType.SHADER, id);
					NativeCFFI.lime_gl_delete_shader(id);

				case GLCommand.DELETE_SYNC_CMD:
					var id:Int = buffer.rInt();
					NativeCFFI.lime_gl_object_deregister_by_id(GLObjectType.SYNC, id);
					NativeCFFI.lime_gl_delete_sync(id);

				case GLCommand.DELETE_TEXTURE_CMD:
					var id:Int = buffer.rInt();
					NativeCFFI.lime_gl_object_deregister_by_id(GLObjectType.TEXTURE, id);
					NativeCFFI.lime_gl_delete_texture(id);

				case GLCommand.DELETE_TRANSFORM_FEEDBACK_CMD:
					var id:Int = buffer.rInt();
					NativeCFFI.lime_gl_object_deregister_by_id(GLObjectType.TRANSFORM_FEEDBACK, id);
					NativeCFFI.lime_gl_delete_transform_feedback(id);

				case GLCommand.DELETE_VERTEX_ARRAY_CMD:
					var id:Int = buffer.rInt();
					NativeCFFI.lime_gl_object_deregister_by_id(GLObjectType.VERTEX_ARRAY_OBJECT, id);
					NativeCFFI.lime_gl_delete_vertex_array(id);

				case GLCommand.UNIFORM_1F:
					var location:Int = buffer.rInt();
					var v0:Float = buffer.rFloat();
					NativeCFFI.lime_gl_uniform1f(location, v0);

				case GLCommand.UNIFORM_2F:
					var location:Int = buffer.rInt();
					var v0:Float = buffer.rFloat();
					var v1:Float = buffer.rFloat();
					NativeCFFI.lime_gl_uniform2f(location, v0, v1);

				case GLCommand.UNIFORM_3F:
					var location:Int = buffer.rInt();
					var v0:Float = buffer.rFloat();
					var v1:Float = buffer.rFloat();
					var v2:Float = buffer.rFloat();
					NativeCFFI.lime_gl_uniform3f(location, v0, v1, v2);

				case GLCommand.UNIFORM_4F:
					var location:Int = buffer.rInt();
					var v0:Float = buffer.rFloat();
					var v1:Float = buffer.rFloat();
					var v2:Float = buffer.rFloat();
					var v3:Float = buffer.rFloat();
					NativeCFFI.lime_gl_uniform4f(location, v0, v1, v2, v3);

				case GLCommand.UNIFORM_1I:
					var location:Int = buffer.rInt();
					var v0:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform1i(location, v0);

				case GLCommand.UNIFORM_2I:
					var location:Int = buffer.rInt();
					var v0:Int = buffer.rInt();
					var v1:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform2i(location, v0, v1);

				case GLCommand.UNIFORM_3I:
					var location:Int = buffer.rInt();
					var v0:Int = buffer.rInt();
					var v1:Int = buffer.rInt();
					var v2:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform3i(location, v0, v1, v2);

				case GLCommand.UNIFORM_4I:
					var location:Int = buffer.rInt();
					var v0:Int = buffer.rInt();
					var v1:Int = buffer.rInt();
					var v2:Int = buffer.rInt();
					var v3:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform4i(location, v0, v1, v2, v3);

				case GLCommand.UNIFORM_1FV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform1fv(location, count, base + offset);

				case GLCommand.UNIFORM_2FV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform2fv(location, count, base + offset);

				case GLCommand.UNIFORM_3FV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform3fv(location, count, base + offset);

				case GLCommand.UNIFORM_4FV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform4fv(location, count, base + offset);

				case GLCommand.UNIFORM_1IV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform1iv(location, count, base + offset);

				case GLCommand.UNIFORM_2IV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform2iv(location, count, base + offset);

				case GLCommand.UNIFORM_3IV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform3iv(location, count, base + offset);

				case GLCommand.UNIFORM_4IV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform4iv(location, count, base + offset);

				case GLCommand.UNIFORM_MATRIX_2FV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var transpose:Bool = buffer.rBool();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform_matrix2fv(location, count, transpose, base + offset);

				case GLCommand.UNIFORM_MATRIX_3FV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var transpose:Bool = buffer.rBool();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform_matrix3fv(location, count, transpose, base + offset);

				case GLCommand.UNIFORM_MATRIX_4FV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var transpose:Bool = buffer.rBool();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform_matrix4fv(location, count, transpose, base + offset);

				case GLCommand.UNIFORM_MATRIX_2X3FV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var transpose:Bool = buffer.rBool();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform_matrix2x3fv(location, count, transpose, base + offset);

				case GLCommand.UNIFORM_MATRIX_2X4FV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var transpose:Bool = buffer.rBool();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform_matrix2x4fv(location, count, transpose, base + offset);

				case GLCommand.UNIFORM_MATRIX_3X2FV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var transpose:Bool = buffer.rBool();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform_matrix3x2fv(location, count, transpose, base + offset);

				case GLCommand.UNIFORM_MATRIX_3X4FV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var transpose:Bool = buffer.rBool();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform_matrix3x4fv(location, count, transpose, base + offset);

				case GLCommand.UNIFORM_MATRIX_4X2FV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var transpose:Bool = buffer.rBool();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform_matrix4x2fv(location, count, transpose, base + offset);

				case GLCommand.UNIFORM_MATRIX_4X3FV:
					var location:Int = buffer.rInt();
					var count:Int = buffer.rInt();
					var transpose:Bool = buffer.rBool();
					var offset:Int = buffer.rInt();
					NativeCFFI.lime_gl_uniform_matrix4x3fv(location, count, transpose, base + offset);

				default:
					// Unknown opcode: the stream is corrupt from here on. Bail out
					// instead of replaying garbage.
					break;
			}
		}

		return commands;
	}

	// ---------------------------------------------------------------------------
	// synchronous requests
	// ---------------------------------------------------------------------------

	public function executeSync(request:GLSyncRequest):Void
	{
		// Restore the bindings the recorder shadowed so this call acts on the
		// objects the game thread believes are bound. The active texture unit
		// has to come first: bindTexture applies to whatever unit is current on
		// this thread, which need not be the one the recorder had selected.
		var previousActiveTexture:Int = streamActiveTexture;
		var requestTexture:Int = request.activeTexture != -1 ? request.activeTexture : previousActiveTexture;
		var requestUnit:Int = __textureUnit(requestTexture);
		var previousTextureId:Int = request.bindTextureTarget != -1 ? __textureIdAt(request.bindTextureTarget, requestUnit) : 0;

		var changedActiveTexture:Bool = false;
		var changedTexture:Bool = false;
		var changedFramebufferTarget:Int = -1;
		var changedRenderbufferTarget:Int = -1;
		var changedBufferTarget:Int = -1;
		var changedUnpack:Bool = false;
		var changedPack:Bool = false;

		if (request.activeTexture != -1 && request.activeTexture != previousActiveTexture)
		{
			NativeCFFI.lime_gl_active_texture(request.activeTexture);
			changedActiveTexture = true;
		}

		if (request.bindTextureTarget != -1 && (changedActiveTexture || request.bindTextureId != previousTextureId))
		{
			NativeCFFI.lime_gl_bind_texture(request.bindTextureTarget, request.bindTextureId);
			changedTexture = true;
		}

		if (request.bindFramebufferTarget != -1 && __framebufferNeedsBind(request.bindFramebufferTarget, request.bindFramebufferId))
		{
			NativeCFFI.lime_gl_bind_framebuffer(request.bindFramebufferTarget, request.bindFramebufferId);
			changedFramebufferTarget = request.bindFramebufferTarget;
		}

		if (request.bindRenderbufferTarget != -1 && request.bindRenderbufferId != streamRenderbufferId)
		{
			NativeCFFI.lime_gl_bind_renderbuffer(request.bindRenderbufferTarget, request.bindRenderbufferId);
			changedRenderbufferTarget = request.bindRenderbufferTarget;
		}

		if (request.bindBufferTarget != -1)
		{
			var boundBuffer:Int = (request.bindBufferTarget == 0x8892) ? streamArrayBufferId : streamElementArrayBufferId;
			if (boundBuffer != request.bindBufferId)
			{
				NativeCFFI.lime_gl_bind_buffer(request.bindBufferTarget, request.bindBufferId);
				changedBufferTarget = request.bindBufferTarget;
			}
		}

		if (request.unpackAlignment != -1 && request.unpackAlignment != streamUnpackAlignment)
		{
			NativeCFFI.lime_gl_pixel_storei(GL_UNPACK_ALIGNMENT, request.unpackAlignment);
			changedUnpack = true;
		}

		if (request.packAlignment != -1 && request.packAlignment != streamPackAlignment)
		{
			NativeCFFI.lime_gl_pixel_storei(0x0D05, request.packAlignment); // GL.PACK_ALIGNMENT
			changedPack = true;
		}

		switch (request.op)
		{
			case GLSyncOp.CREATE_BUFFER:
				request.resultI = NativeCFFI.lime_gl_create_buffer();

			case GLSyncOp.CREATE_FRAMEBUFFER:
				request.resultI = NativeCFFI.lime_gl_create_framebuffer();

			case GLSyncOp.CREATE_PROGRAM:
				request.resultI = NativeCFFI.lime_gl_create_program();

			case GLSyncOp.CREATE_QUERY:
				request.resultI = NativeCFFI.lime_gl_create_query();

			case GLSyncOp.CREATE_RENDERBUFFER:
				request.resultI = NativeCFFI.lime_gl_create_renderbuffer();

			case GLSyncOp.CREATE_SAMPLER:
				request.resultI = NativeCFFI.lime_gl_create_sampler();

			case GLSyncOp.CREATE_SHADER:
				request.resultI = NativeCFFI.lime_gl_create_shader(request.i0);

			case GLSyncOp.CREATE_TEXTURE:
				request.resultI = NativeCFFI.lime_gl_create_texture();

			case GLSyncOp.CREATE_TRANSFORM_FEEDBACK:
				request.resultI = NativeCFFI.lime_gl_create_transform_feedback();

			case GLSyncOp.CREATE_VERTEX_ARRAY:
				request.resultI = NativeCFFI.lime_gl_create_vertex_array();

			case GLSyncOp.DELETE_BUFFER:
				NativeCFFI.lime_gl_delete_buffer(request.i0);

			case GLSyncOp.DELETE_FRAMEBUFFER:
				NativeCFFI.lime_gl_delete_framebuffer(request.i0);

			case GLSyncOp.DELETE_PROGRAM:
				NativeCFFI.lime_gl_delete_program(request.i0);

			case GLSyncOp.DELETE_QUERY:
				NativeCFFI.lime_gl_delete_query(request.i0);

			case GLSyncOp.DELETE_RENDERBUFFER:
				NativeCFFI.lime_gl_delete_renderbuffer(request.i0);

			case GLSyncOp.DELETE_SAMPLER:
				NativeCFFI.lime_gl_delete_sampler(request.i0);

			case GLSyncOp.DELETE_SHADER:
				NativeCFFI.lime_gl_delete_shader(request.i0);

			case GLSyncOp.DELETE_TEXTURE:
				NativeCFFI.lime_gl_delete_texture(request.i0);

			case GLSyncOp.DELETE_TRANSFORM_FEEDBACK:
				NativeCFFI.lime_gl_delete_transform_feedback(request.i0);

			case GLSyncOp.DELETE_VERTEX_ARRAY:
				NativeCFFI.lime_gl_delete_vertex_array(request.i0);

			case GLSyncOp.ATTACH_SHADER:
				NativeCFFI.lime_gl_attach_shader(request.i0, request.i1);

			case GLSyncOp.DETACH_SHADER:
				NativeCFFI.lime_gl_detach_shader(request.i0, request.i1);

			case GLSyncOp.BIND_ATTRIB_LOCATION:
				NativeCFFI.lime_gl_bind_attrib_location(request.i0, request.i1, request.s0);

			case GLSyncOp.COMPILE_SHADER:
				NativeCFFI.lime_gl_compile_shader(request.i0);

			case GLSyncOp.LINK_PROGRAM:
				NativeCFFI.lime_gl_link_program(request.i0);

			case GLSyncOp.SHADER_SOURCE:
				NativeCFFI.lime_gl_shader_source(request.i0, request.s0);

			case GLSyncOp.GET_ERROR:
				request.resultI = NativeCFFI.lime_gl_get_error();

			case GLSyncOp.GET_PARAMETER:
				request.resultV = realGL.getParameter(request.i0);

			case GLSyncOp.GET_STRING:
				request.resultV = realGL.getString(request.i0);

			case GLSyncOp.GET_INTEGER:
				request.resultI = NativeCFFI.lime_gl_get_integer(request.i0);

			case GLSyncOp.GET_BOOLEAN:
				request.resultI = NativeCFFI.lime_gl_get_boolean(request.i0) ? 1 : 0;

			case GLSyncOp.GET_FLOAT:
				request.resultF = NativeCFFI.lime_gl_get_float(request.i0);

			case GLSyncOp.GET_PROGRAM_PARAMETER:
				request.resultI = NativeCFFI.lime_gl_get_programi(request.i0, request.i1);

			case GLSyncOp.GET_SHADER_PARAMETER:
				request.resultI = NativeCFFI.lime_gl_get_shaderi(request.i0, request.i1);

			case GLSyncOp.GET_PROGRAMI:
				request.resultI = NativeCFFI.lime_gl_get_programi(request.i0, request.i1);

			case GLSyncOp.GET_SHADERI:
				request.resultI = NativeCFFI.lime_gl_get_shaderi(request.i0, request.i1);

			case GLSyncOp.GET_PROGRAM_INFO_LOG:
				request.resultV = realGL.getProgramInfoLog(GLObject.fromInt(GLObjectType.PROGRAM, request.i0));

			case GLSyncOp.GET_SHADER_INFO_LOG:
				request.resultV = realGL.getShaderInfoLog(GLObject.fromInt(GLObjectType.SHADER, request.i0));

			case GLSyncOp.GET_SHADER_SOURCE:
				request.resultV = realGL.getShaderSource(GLObject.fromInt(GLObjectType.SHADER, request.i0));

			case GLSyncOp.GET_ATTRIB_LOCATION:
				request.resultI = NativeCFFI.lime_gl_get_attrib_location(request.i0, request.s0);

			case GLSyncOp.GET_UNIFORM_LOCATION:
				request.resultI = NativeCFFI.lime_gl_get_uniform_location(request.i0, request.s0);

			case GLSyncOp.GET_ACTIVE_ATTRIB:
				request.resultO = realGL.getActiveAttrib(GLObject.fromInt(GLObjectType.PROGRAM, request.i0), request.i1);

			case GLSyncOp.GET_ACTIVE_UNIFORM:
				request.resultO = realGL.getActiveUniform(GLObject.fromInt(GLObjectType.PROGRAM, request.i0), request.i1);

			case GLSyncOp.GET_EXTENSION:
				request.resultV = realGL.getExtension(request.s0);

			case GLSyncOp.GET_SUPPORTED_EXTENSIONS:
				request.resultO = realGL.getSupportedExtensions();

			case GLSyncOp.GET_CONTEXT_ATTRIBUTES:
				request.resultV = realGL.getContextAttributes();

			case GLSyncOp.GET_SHADER_PRECISION_FORMAT:
				request.resultO = realGL.getShaderPrecisionFormat(request.i0, request.i1);

			case GLSyncOp.GET_ATTACHED_SHADERS:
				request.resultO = realGL.getAttachedShaders(GLObject.fromInt(GLObjectType.PROGRAM, request.i0));

			case GLSyncOp.GET_BUFFER_PARAMETER:
				request.resultI = NativeCFFI.lime_gl_get_buffer_parameteri(request.i0, request.i1);

			case GLSyncOp.GET_TEX_PARAMETER:
				request.resultI = NativeCFFI.lime_gl_get_tex_parameteri(request.i0, request.i1);

			case GLSyncOp.GET_TEX_PARAMETERF:
				request.resultF = NativeCFFI.lime_gl_get_tex_parameterf(request.i0, request.i1);

			case GLSyncOp.GET_TEX_PARAMETERI:
				request.resultI = NativeCFFI.lime_gl_get_tex_parameteri(request.i0, request.i1);

			case GLSyncOp.CHECK_FRAMEBUFFER_STATUS:
				request.resultI = NativeCFFI.lime_gl_check_framebuffer_status(request.i0);

			case GLSyncOp.IS_ENABLED:
				request.resultI = NativeCFFI.lime_gl_is_enabled(request.i0) ? 1 : 0;

			case GLSyncOp.IS_TEXTURE:
				request.resultI = NativeCFFI.lime_gl_is_texture(request.i0) ? 1 : 0;

			case GLSyncOp.IS_BUFFER:
				request.resultI = NativeCFFI.lime_gl_is_buffer(request.i0) ? 1 : 0;

			case GLSyncOp.IS_FRAMEBUFFER:
				request.resultI = NativeCFFI.lime_gl_is_framebuffer(request.i0) ? 1 : 0;

			case GLSyncOp.IS_PROGRAM:
				request.resultI = NativeCFFI.lime_gl_is_program(request.i0) ? 1 : 0;

			case GLSyncOp.IS_SHADER:
				request.resultI = NativeCFFI.lime_gl_is_shader(request.i0) ? 1 : 0;

			case GLSyncOp.IS_RENDERBUFFER:
				request.resultI = NativeCFFI.lime_gl_is_renderbuffer(request.i0) ? 1 : 0;

			case GLSyncOp.GET_UNIFORMF:
				request.resultF = NativeCFFI.lime_gl_get_uniformf(request.i0, request.i1);

			case GLSyncOp.GET_UNIFORMI:
				request.resultI = NativeCFFI.lime_gl_get_uniformi(request.i0, request.i1);

			case GLSyncOp.TEX_IMAGE_2D:
				NativeCFFI.lime_gl_tex_image_2d(request.i0, request.i1, request.i2, request.i3, request.i4, request.i5, request.i6, request.i7, request.p0);

			case GLSyncOp.TEX_SUB_IMAGE_2D:
				NativeCFFI.lime_gl_tex_sub_image_2d(request.i0, request.i1, request.i2, request.i3, request.i4, request.i5, request.i6, request.i7, request.p0);

			case GLSyncOp.COMPRESSED_TEX_IMAGE_2D:
				NativeCFFI.lime_gl_compressed_tex_image_2d(request.i0, request.i1, request.i2, request.i3, request.i4, request.i5, request.i6, request.p0);

			case GLSyncOp.COMPRESSED_TEX_SUB_IMAGE_2D:
				NativeCFFI.lime_gl_compressed_tex_sub_image_2d(request.i0, request.i1, request.i2, request.i3, request.i4, request.i5, request.i6, request.i7, request.p0);

			case GLSyncOp.GET_BUFFER_SUB_DATA:
				NativeCFFI.lime_gl_get_buffer_sub_data(request.i0, request.p0, request.i1, request.p1);

			case GLSyncOp.DRAW_BUFFERS:
				NativeCFFI.lime_gl_draw_buffers(request.arr0);

			case GLSyncOp.FRAMEBUFFER_RENDERBUFFER:
				NativeCFFI.lime_gl_framebuffer_renderbuffer(request.i0, request.i1, request.i2, request.i3);

			case GLSyncOp.FRAMEBUFFER_TEXTURE_2D:
				NativeCFFI.lime_gl_framebuffer_texture2D(request.i0, request.i1, request.i2, request.i3, request.i4);

			case GLSyncOp.RENDERBUFFER_STORAGE:
				NativeCFFI.lime_gl_renderbuffer_storage(request.i0, request.i1, request.i2, request.i3);

			case GLSyncOp.READ_PIXELS:
				NativeCFFI.lime_gl_read_pixels(request.i0, request.i1, request.i2, request.i3, request.i4, request.i5, request.p0);

			case GLSyncOp.SET_VSYNC:
				// Runs where the GL context is current; the application-level call
				// reaches every window's SetVSyncMode, which then skips its
				// save/restore context juggling.
				NativeCFFI.lime_application_set_vsync_mode(request.o0, request.i0);

			default:
		}

		// Put back only the state this request actually touched. openfl caches
		// the active texture unit on the game thread and emits activeTexture only
		// when that cache changes; leaving a request's unit/binding current here
		// would make the next frame bind into the wrong unit.
		if (changedTexture)
		{
			if (streamActiveTexture != requestTexture)
			{
				NativeCFFI.lime_gl_active_texture(requestTexture);
			}
			NativeCFFI.lime_gl_bind_texture(request.bindTextureTarget, previousTextureId);
		}

		if (changedActiveTexture && streamActiveTexture != previousActiveTexture)
		{
			NativeCFFI.lime_gl_active_texture(previousActiveTexture);
		}

		if (changedFramebufferTarget == 0x8D40) // GL.FRAMEBUFFER
		{
			if (streamReadFramebufferId != request.bindFramebufferId)
			{
				NativeCFFI.lime_gl_bind_framebuffer(0x8CA8, streamReadFramebufferId); // READ_FRAMEBUFFER
			}
			if (streamDrawFramebufferId != request.bindFramebufferId)
			{
				NativeCFFI.lime_gl_bind_framebuffer(0x8CA9, streamDrawFramebufferId); // DRAW_FRAMEBUFFER
			}
		}
		else if (changedFramebufferTarget == 0x8CA8)
		{
			NativeCFFI.lime_gl_bind_framebuffer(0x8CA8, streamReadFramebufferId);
		}
		else if (changedFramebufferTarget == 0x8CA9)
		{
			NativeCFFI.lime_gl_bind_framebuffer(0x8CA9, streamDrawFramebufferId);
		}

		if (changedRenderbufferTarget != -1)
		{
			NativeCFFI.lime_gl_bind_renderbuffer(changedRenderbufferTarget, streamRenderbufferId);
		}

		if (changedBufferTarget == 0x8892) // GL.ARRAY_BUFFER
		{
			NativeCFFI.lime_gl_bind_buffer(0x8892, streamArrayBufferId);
		}
		else if (changedBufferTarget == 0x8B8D) // GL.ELEMENT_ARRAY_BUFFER
		{
			NativeCFFI.lime_gl_bind_buffer(0x8B8D, streamElementArrayBufferId);
		}

		if (changedUnpack)
		{
			NativeCFFI.lime_gl_pixel_storei(GL_UNPACK_ALIGNMENT, streamUnpackAlignment);
		}

		if (changedPack)
		{
			NativeCFFI.lime_gl_pixel_storei(0x0D05, streamPackAlignment);
		}
	}
}

#end
