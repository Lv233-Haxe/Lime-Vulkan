package lime.graphics.render;

#if (lime_cffi && (lime_opengl || lime_opengles) && (cpp || hl) && !macro && !lime_doc_gen)

import lime.graphics.opengl.GLActiveInfo;
import lime.graphics.opengl.GLBuffer;
import lime.graphics.opengl.GLFramebuffer;
import lime.graphics.opengl.GL.GLObject;
import lime.graphics.opengl.GL.GLObjectType;
import lime.graphics.opengl.GLContextAttributes;
import lime.graphics.opengl.GLProgram;
import lime.graphics.opengl.GLQuery;
import lime.graphics.opengl.GLRenderbuffer;
import lime.graphics.opengl.GLSampler;
import lime.graphics.opengl.GLShader;
import lime.graphics.opengl.GLShaderPrecisionFormat;
import lime.graphics.opengl.GLTexture;
import lime.graphics.opengl.GLTransformFeedback;
import lime.graphics.opengl.GLUniformLocation;
import lime.graphics.opengl.GLVertexArrayObject;
import lime.graphics.render.GLCommand;
import lime.graphics.render.GLCommand.GLSyncOp;
import lime.utils.DataPointer;
import lime._internal.backend.native.NativeCFFI;
import lime._internal.backend.native.NativeOpenGLRenderContext;

/**
	The GL context the game thread draws into while `GLRenderThread` owns the real
	one. Every call is either

	* **recorded** into the current `GLCommandBuffer` (draws, state changes,
	  buffer/uniform uploads), or
	* **executed synchronously** on the render thread through
	  `GLRenderThread.invokeSync` (anything that returns a value, needs a live
	  pointer, or builds a shader/program).

	The recorder knows nothing about the frame loop: `GLRenderThread` tells it
	which buffer to fill (`chunk`) and whether it is recording at all. Before the
	thread takes over the context (`recording == false`) every method forwards to
	`super`, so the whole startup path - window creation, OpenFL's renderer
	construction, the first shader compiles - behaves exactly as before.

	## Ordering between recorded and synchronous calls

	A synchronous call must observe the state that earlier *recorded* calls set,
	but the render thread may still be replaying an older frame. Instead of
	draining the pipeline for every query (which would serialise the two threads
	again), the recorder mirrors the handful of bindings those calls depend on -
	texture bindings per target, framebuffer bindings, the renderbuffer binding
	and `GL_UNPACK_ALIGNMENT` - and the render thread re-applies them right
	before running the request. That keeps a texture upload or a framebuffer
	attachment correct even while the matching `bindTexture` / `bindFramebuffer`
	is still sitting in the command stream.

	Readback is the exception: `readPixels` asks for the pixels that the commands
	recorded so far produce, so it drains the frame first
	(`GLSyncRequest.flushFrame`).
**/
@:noDebug
@:access(lime._internal.backend.native.NativeCFFI)
// Same package access as the base class: GLObject's `refs` is private.
@:access(lime.graphics.opengl)
class GLRecorder extends NativeOpenGLRenderContext
{
	// GL enums used as case labels in the switch statements below. A case label
	// must be a constant expression, which the inherited instance fields (e.g.
	// `TEXTURE_3D`) are not, and a static field cannot share their names either
	// ("Same field name can't be used for both static and instance").
	private static inline var ENUM_TEXTURE_3D:Int = 0x806F;
	private static inline var ENUM_TEXTURE_CUBE_MAP:Int = 0x8513;
	private static inline var ENUM_READ_FRAMEBUFFER:Int = 0x8CA8;
	private static inline var ENUM_DRAW_FRAMEBUFFER:Int = 0x8CA9;
	private static inline var GL_UNPACK_ALIGNMENT:Int = 0x0CF5;

	/** True once the render thread owns the context. Set by `GLRenderThread`. **/
	public var recording:Bool;

	/** The thread that executes the stream. Null before the handoff. **/
	public var thread:GLRenderThread;

	/** Buffer being filled. Null between frames (see `GLRenderThread.ensureChunk`). **/
	public var chunk:GLCommandBuffer;

	// --- shadow of the state that synchronous calls depend on -------------------
	// The active texture UNIT is recorded asynchronously (activeTexture is a
	// command), but synchronous GL calls such as texImage2D / getTexParameter
	// run on the render thread at a different point in the stream. Without
	// restoring the unit first they act on whatever unit the replayer happens
	// to have selected, which corrupts multi-texture rendering (rounded
	// Graphics, filters, masks).
	private var __activeTexture:Int;
	private var __boundTexture2D:Array<Int>;
	private var __boundTextureCube:Array<Int>;
	private var __boundTexture3D:Array<Int>;
	private var __boundFramebuffer:Int;
	private var __boundReadFramebuffer:Int;
	private var __boundDrawFramebuffer:Int;
	private var __boundRenderbuffer:Int;
	// ARRAY_BUFFER / ELEMENT_ARRAY_BUFFER binding is per-target; getBuffer*
	// and getBufferSubData are synchronous and must see the recorder's binding.
	private var __boundArrayBuffer:Int;
	private var __boundElementArrayBuffer:Int;
	private var __unpackAlignment:Int;
	private var __packAlignment:Int;

	// --- memoized immutable queries -------------------------------------------
	private var __parameterCache:Map<Int, Dynamic>;
	private var __stringCache:Map<Int, String>;
	private var __extensionCache:Map<String, Dynamic>;

	public function new(realGL:NativeOpenGLRenderContext)
	{
		super();

		recording = false;
		thread = null;
		chunk = null;

		__activeTexture = 0x84C0; // GL.TEXTURE0
		__boundTexture2D = [];
		__boundTextureCube = [];
		__boundTexture3D = [];
		__boundFramebuffer = 0;
		__boundReadFramebuffer = 0;
		__boundDrawFramebuffer = 0;
		__boundRenderbuffer = 0;
		__boundArrayBuffer = 0;
		__boundElementArrayBuffer = 0;
		__unpackAlignment = 4;
		__packAlignment = 4;
	}

	// ---------------------------------------------------------------------------
	// helpers
	// ---------------------------------------------------------------------------

	/** Starts a command in the current chunk, creating one if the frame is open. **/
	private inline function __begin(command:Int):GLCommandBuffer
	{
		var buffer:GLCommandBuffer = chunk;
		if (buffer == null) buffer = thread.ensureChunk();
		buffer.begin(command);
		return buffer;
	}

	private inline function __id(object:Dynamic):Int
	{
		return (object == null) ? 0 : __getObjectID(object);
	}

	private inline function __sync(op:Int):GLSyncRequest
	{
		var request:GLSyncRequest = thread.request;
		request.reset();
		request.op = op;
		return request;
	}

	private inline function __run(request:GLSyncRequest):GLSyncRequest
	{
		thread.invokeSync(request);
		return request;
	}

	/** The GL name bound to `target` on the recorded active texture unit. **/
	private function __textureBinding(target:Int):Int
	{
		var ids:Array<Int> = __textureIds(target);
		var unit:Int = __textureUnit();
		return unit < ids.length ? ids[unit] : 0;
	}

	private function __noteTextureBinding(target:Int, id:Int):Void
	{
		var ids:Array<Int> = __textureIds(target);
		var unit:Int = __textureUnit();

		while (ids.length <= unit)
		{
			ids.push(0);
		}

		ids[unit] = id;
	}

	private inline function __textureUnit():Int
	{
		var unit:Int = __activeTexture - 0x84C0; // GL.TEXTURE0
		return unit < 0 ? 0 : unit;
	}

	private function __textureIds(target:Int):Array<Int>
	{
		return switch (target)
		{
			case ENUM_TEXTURE_CUBE_MAP: __boundTextureCube;
			case ENUM_TEXTURE_3D: __boundTexture3D;
			default: __boundTexture2D;
		};
	}

	private function __shadowFramebuffer(target:Int):Int
	{
		return switch (target)
		{
			case ENUM_READ_FRAMEBUFFER: __boundReadFramebuffer;
			case ENUM_DRAW_FRAMEBUFFER: __boundDrawFramebuffer;
			default: __boundFramebuffer;
		};
	}

	// ---------------------------------------------------------------------------
	// state
	// ---------------------------------------------------------------------------

	override public function activeTexture(texture:Int):Void
	{
		__activeTexture = texture;

		if (!recording)
		{
			super.activeTexture(texture);
			return;
		}

		__begin(GLCommand.ACTIVE_TEXTURE).wInt(texture);
	}

	override public function bindBuffer(target:Int, buffer:GLBuffer):Void
	{
		var id:Int = __id(buffer);

		if (target == 0x8892) __boundArrayBuffer = id; // GL.ARRAY_BUFFER
		else if (target == 0x8B8D) __boundElementArrayBuffer = id; // GL.ELEMENT_ARRAY_BUFFER

		if (!recording)
		{
			super.bindBuffer(target, buffer);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.BIND_BUFFER);
		c.wInt(target);
		c.wInt(id);
	}

	override public function bindBufferBase(target:Int, index:Int, buffer:GLBuffer):Void
	{
		if (!recording)
		{
			super.bindBufferBase(target, index, buffer);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.BIND_BUFFER_BASE);
		c.wInt(target);
		c.wInt(index);
		c.wInt(__id(buffer));
	}

	override public function bindBufferRange(target:Int, index:Int, buffer:GLBuffer, offset:DataPointer, size:Int):Void
	{
		if (!recording)
		{
			super.bindBufferRange(target, index, buffer, offset, size);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.BIND_BUFFER_RANGE);
		c.wInt(target);
		c.wInt(index);
		c.wInt(__id(buffer));
		c.wFloat(offset);
		c.wInt(size);
	}

	override public function bindFramebuffer(target:Int, framebuffer:GLFramebuffer):Void
	{
		var id:Int = __id(framebuffer);
		switch (target)
		{
			case ENUM_READ_FRAMEBUFFER:
				__boundReadFramebuffer = id;
			case ENUM_DRAW_FRAMEBUFFER:
				__boundDrawFramebuffer = id;
			default:
				__boundFramebuffer = id;
				__boundReadFramebuffer = id;
				__boundDrawFramebuffer = id;
		}

		if (!recording)
		{
			super.bindFramebuffer(target, framebuffer);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.BIND_FRAMEBUFFER);
		c.wInt(target);
		c.wInt(id);
	}

	override public function bindRenderbuffer(target:Int, renderbuffer:GLRenderbuffer):Void
	{
		__boundRenderbuffer = __id(renderbuffer);

		if (!recording)
		{
			super.bindRenderbuffer(target, renderbuffer);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.BIND_RENDERBUFFER);
		c.wInt(target);
		c.wInt(__boundRenderbuffer);
	}

	override public function bindTexture(target:Int, texture:GLTexture):Void
	{
		var id:Int = __id(texture);
		__noteTextureBinding(target, id);

		if (!recording)
		{
			super.bindTexture(target, texture);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.BIND_TEXTURE);
		c.wInt(target);
		c.wInt(id);
	}

	override public function bindVertexArray(vertexArray:GLVertexArrayObject):Void
	{
		if (!recording)
		{
			super.bindVertexArray(vertexArray);
			return;
		}

		__begin(GLCommand.BIND_VERTEX_ARRAY).wInt(__id(vertexArray));
	}

	override public function blendColor(red:Float, green:Float, blue:Float, alpha:Float):Void
	{
		if (!recording)
		{
			super.blendColor(red, green, blue, alpha);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.BLEND_COLOR);
		c.wFloat(red);
		c.wFloat(green);
		c.wFloat(blue);
		c.wFloat(alpha);
	}

	override public function blendEquation(mode:Int):Void
	{
		if (!recording)
		{
			super.blendEquation(mode);
			return;
		}

		__begin(GLCommand.BLEND_EQUATION).wInt(mode);
	}

	override public function blendEquationSeparate(modeRGB:Int, modeAlpha:Int):Void
	{
		if (!recording)
		{
			super.blendEquationSeparate(modeRGB, modeAlpha);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.BLEND_EQUATION_SEPARATE);
		c.wInt(modeRGB);
		c.wInt(modeAlpha);
	}

	override public function blendFunc(sfactor:Int, dfactor:Int):Void
	{
		if (!recording)
		{
			super.blendFunc(sfactor, dfactor);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.BLEND_FUNC);
		c.wInt(sfactor);
		c.wInt(dfactor);
	}

	override public function blendFuncSeparate(srcRGB:Int, dstRGB:Int, srcAlpha:Int, dstAlpha:Int):Void
	{
		if (!recording)
		{
			super.blendFuncSeparate(srcRGB, dstRGB, srcAlpha, dstAlpha);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.BLEND_FUNC_SEPARATE);
		c.wInt(srcRGB);
		c.wInt(dstRGB);
		c.wInt(srcAlpha);
		c.wInt(dstAlpha);
	}

	override public function clear(mask:Int):Void
	{
		if (!recording)
		{
			super.clear(mask);
			return;
		}

		__begin(GLCommand.CLEAR).wInt(mask);
	}

	override public function clearColor(red:Float, green:Float, blue:Float, alpha:Float):Void
	{
		if (!recording)
		{
			super.clearColor(red, green, blue, alpha);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.CLEAR_COLOR);
		c.wFloat(red);
		c.wFloat(green);
		c.wFloat(blue);
		c.wFloat(alpha);
	}

	override public function clearDepthf(depth:Float):Void
	{
		if (!recording)
		{
			super.clearDepthf(depth);
			return;
		}

		__begin(GLCommand.CLEAR_DEPTHF).wFloat(depth);
	}

	override public function clearStencil(s:Int):Void
	{
		if (!recording)
		{
			super.clearStencil(s);
			return;
		}

		__begin(GLCommand.CLEAR_STENCIL).wInt(s);
	}

	override public function colorMask(red:Bool, green:Bool, blue:Bool, alpha:Bool):Void
	{
		if (!recording)
		{
			super.colorMask(red, green, blue, alpha);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.COLOR_MASK);
		c.wBool(red);
		c.wBool(green);
		c.wBool(blue);
		c.wBool(alpha);
	}

	override public function copyTexImage2D(target:Int, level:Int, internalformat:Int, x:Int, y:Int, width:Int, height:Int, border:Int):Void
	{
		if (!recording)
		{
			super.copyTexImage2D(target, level, internalformat, x, y, width, height, border);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.COPY_TEX_IMAGE_2D);
		c.wInt(target);
		c.wInt(level);
		c.wInt(internalformat);
		c.wInt(x);
		c.wInt(y);
		c.wInt(width);
		c.wInt(height);
		c.wInt(border);
	}

	override public function copyTexSubImage2D(target:Int, level:Int, xoffset:Int, yoffset:Int, x:Int, y:Int, width:Int, height:Int):Void
	{
		if (!recording)
		{
			super.copyTexSubImage2D(target, level, xoffset, yoffset, x, y, width, height);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.COPY_TEX_SUB_IMAGE_2D);
		c.wInt(target);
		c.wInt(level);
		c.wInt(xoffset);
		c.wInt(yoffset);
		c.wInt(x);
		c.wInt(y);
		c.wInt(width);
		c.wInt(height);
	}

	override public function cullFace(mode:Int):Void
	{
		if (!recording)
		{
			super.cullFace(mode);
			return;
		}

		__begin(GLCommand.CULL_FACE).wInt(mode);
	}

	override public function depthFunc(func:Int):Void
	{
		if (!recording)
		{
			super.depthFunc(func);
			return;
		}

		__begin(GLCommand.DEPTH_FUNC).wInt(func);
	}

	override public function depthMask(flag:Bool):Void
	{
		if (!recording)
		{
			super.depthMask(flag);
			return;
		}

		__begin(GLCommand.DEPTH_MASK).wBool(flag);
	}

	override public function depthRangef(zNear:Float, zFar:Float):Void
	{
		if (!recording)
		{
			super.depthRangef(zNear, zFar);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.DEPTH_RANGEF);
		c.wFloat(zNear);
		c.wFloat(zFar);
	}

	override public function disable(cap:Int):Void
	{
		if (!recording)
		{
			super.disable(cap);
			return;
		}

		__begin(GLCommand.DISABLE).wInt(cap);
	}

	override public function disableVertexAttribArray(index:Int):Void
	{
		if (!recording)
		{
			super.disableVertexAttribArray(index);
			return;
		}

		__begin(GLCommand.DISABLE_VERTEX_ATTRIB_ARRAY).wInt(index);
	}

	override public function drawArrays(mode:Int, first:Int, count:Int):Void
	{
		if (!recording)
		{
			super.drawArrays(mode, first, count);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.DRAW_ARRAYS);
		c.wInt(mode);
		c.wInt(first);
		c.wInt(count);
	}

	override public function drawArraysInstanced(mode:Int, first:Int, count:Int, instanceCount:Int):Void
	{
		if (!recording)
		{
			super.drawArraysInstanced(mode, first, count, instanceCount);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.DRAW_ARRAYS_INSTANCED);
		c.wInt(mode);
		c.wInt(first);
		c.wInt(count);
		c.wInt(instanceCount);
	}

	override public function drawElements(mode:Int, count:Int, type:Int, offset:DataPointer):Void
	{
		if (!recording)
		{
			super.drawElements(mode, count, type, offset);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.DRAW_ELEMENTS);
		c.wInt(mode);
		c.wInt(count);
		c.wInt(type);
		c.wFloat(offset);
	}

	override public function drawElementsInstanced(mode:Int, count:Int, type:Int, offset:DataPointer, instanceCount:Int):Void
	{
		if (!recording)
		{
			super.drawElementsInstanced(mode, count, type, offset, instanceCount);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.DRAW_ELEMENTS_INSTANCED);
		c.wInt(mode);
		c.wInt(count);
		c.wInt(type);
		c.wFloat(offset);
		c.wInt(instanceCount);
	}

	override public function enable(cap:Int):Void
	{
		if (!recording)
		{
			super.enable(cap);
			return;
		}

		__begin(GLCommand.ENABLE).wInt(cap);
	}

	override public function enableVertexAttribArray(index:Int):Void
	{
		if (!recording)
		{
			super.enableVertexAttribArray(index);
			return;
		}

		__begin(GLCommand.ENABLE_VERTEX_ATTRIB_ARRAY).wInt(index);
	}

	override public function finish():Void
	{
		if (!recording)
		{
			super.finish();
			return;
		}

		__begin(GLCommand.FINISH);
	}

	override public function flush():Void
	{
		if (!recording)
		{
			super.flush();
			return;
		}

		__begin(GLCommand.FLUSH);
	}

	override public function framebufferRenderbuffer(target:Int, attachment:Int, renderbuffertarget:Int, renderbuffer:GLRenderbuffer):Void
	{
		if (!recording)
		{
			super.framebufferRenderbuffer(target, attachment, renderbuffertarget, renderbuffer);
			return;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.FRAMEBUFFER_RENDERBUFFER);
		request.i0 = target;
		request.i1 = attachment;
		request.i2 = renderbuffertarget;
		request.i3 = __id(renderbuffer);
		request.bindFramebufferTarget = target;
		request.bindFramebufferId = __shadowFramebuffer(target);
		request.bindRenderbufferTarget = renderbuffertarget;
		request.bindRenderbufferId = __boundRenderbuffer;
		__run(request);
	}

	override public function framebufferTexture2D(target:Int, attachment:Int, textarget:Int, texture:GLTexture, level:Int):Void
	{
		if (!recording)
		{
			super.framebufferTexture2D(target, attachment, textarget, texture, level);
			return;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.FRAMEBUFFER_TEXTURE_2D);
		request.i0 = target;
		request.i1 = attachment;
		request.i2 = textarget;
		request.i3 = __id(texture);
		request.i4 = level;
		request.bindFramebufferTarget = target;
		request.bindFramebufferId = __shadowFramebuffer(target);
		__run(request);
	}

	override public function frontFace(mode:Int):Void
	{
		if (!recording)
		{
			super.frontFace(mode);
			return;
		}

		__begin(GLCommand.FRONT_FACE).wInt(mode);
	}

	override public function generateMipmap(target:Int):Void
	{
		if (!recording)
		{
			super.generateMipmap(target);
			return;
		}

		__begin(GLCommand.GENERATE_MIPMAP).wInt(target);
	}

	override public function hint(target:Int, mode:Int):Void
	{
		if (!recording)
		{
			super.hint(target, mode);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.HINT);
		c.wInt(target);
		c.wInt(mode);
	}

	override public function lineWidth(width:Float):Void
	{
		if (!recording)
		{
			super.lineWidth(width);
			return;
		}

		__begin(GLCommand.LINE_WIDTH).wFloat(width);
	}

	override public function pixelStorei(pname:Int, param:Int):Void
	{
		if (pname == GL_UNPACK_ALIGNMENT) __unpackAlignment = param;
		else if (pname == 0x0D05) __packAlignment = param; // GL.PACK_ALIGNMENT

		if (!recording)
		{
			super.pixelStorei(pname, param);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.PIXEL_STOREI);
		c.wInt(pname);
		c.wInt(param);
	}

	override public function polygonOffset(factor:Float, units:Float):Void
	{
		if (!recording)
		{
			super.polygonOffset(factor, units);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.POLYGON_OFFSET);
		c.wFloat(factor);
		c.wFloat(units);
	}

	override public function readBuffer(src:Int):Void
	{
		if (!recording)
		{
			super.readBuffer(src);
			return;
		}

		__begin(GLCommand.READ_BUFFER).wInt(src);
	}

	override public function renderbufferStorage(target:Int, internalformat:Int, width:Int, height:Int):Void
	{
		if (!recording)
		{
			super.renderbufferStorage(target, internalformat, width, height);
			return;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.RENDERBUFFER_STORAGE);
		request.i0 = target;
		request.i1 = internalformat;
		request.i2 = width;
		request.i3 = height;
		request.bindRenderbufferTarget = target;
		request.bindRenderbufferId = __boundRenderbuffer;
		__run(request);
	}

	override public function sampleCoverage(value:Float, invert:Bool):Void
	{
		if (!recording)
		{
			super.sampleCoverage(value, invert);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.SAMPLE_COVERAGE);
		c.wFloat(value);
		c.wBool(invert);
	}

	override public function scissor(x:Int, y:Int, width:Int, height:Int):Void
	{
		if (!recording)
		{
			super.scissor(x, y, width, height);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.SCISSOR);
		c.wInt(x);
		c.wInt(y);
		c.wInt(width);
		c.wInt(height);
	}

	override public function stencilFunc(func:Int, ref:Int, mask:Int):Void
	{
		if (!recording)
		{
			super.stencilFunc(func, ref, mask);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.STENCIL_FUNC);
		c.wInt(func);
		c.wInt(ref);
		c.wInt(mask);
	}

	override public function stencilFuncSeparate(face:Int, func:Int, ref:Int, mask:Int):Void
	{
		if (!recording)
		{
			super.stencilFuncSeparate(face, func, ref, mask);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.STENCIL_FUNC_SEPARATE);
		c.wInt(face);
		c.wInt(func);
		c.wInt(ref);
		c.wInt(mask);
	}

	override public function stencilMask(mask:Int):Void
	{
		if (!recording)
		{
			super.stencilMask(mask);
			return;
		}

		__begin(GLCommand.STENCIL_MASK).wInt(mask);
	}

	override public function stencilMaskSeparate(face:Int, mask:Int):Void
	{
		if (!recording)
		{
			super.stencilMaskSeparate(face, mask);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.STENCIL_MASK_SEPARATE);
		c.wInt(face);
		c.wInt(mask);
	}

	override public function stencilOp(fail:Int, zfail:Int, zpass:Int):Void
	{
		if (!recording)
		{
			super.stencilOp(fail, zfail, zpass);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.STENCIL_OP);
		c.wInt(fail);
		c.wInt(zfail);
		c.wInt(zpass);
	}

	override public function stencilOpSeparate(face:Int, fail:Int, zfail:Int, zpass:Int):Void
	{
		if (!recording)
		{
			super.stencilOpSeparate(face, fail, zfail, zpass);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.STENCIL_OP_SEPARATE);
		c.wInt(face);
		c.wInt(fail);
		c.wInt(zfail);
		c.wInt(zpass);
	}

	override public function texParameterf(target:Int, pname:Int, param:Float):Void
	{
		if (!recording)
		{
			super.texParameterf(target, pname, param);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.TEX_PARAMETERF);
		c.wInt(target);
		c.wInt(pname);
		c.wFloat(param);
	}

	override public function texParameteri(target:Int, pname:Int, param:Int):Void
	{
		if (!recording)
		{
			super.texParameteri(target, pname, param);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.TEX_PARAMETERI);
		c.wInt(target);
		c.wInt(pname);
		c.wInt(param);
	}

	override public function useProgram(program:GLProgram):Void
	{
		if (!recording)
		{
			super.useProgram(program);
			return;
		}

		__begin(GLCommand.USE_PROGRAM).wInt(__id(program));
	}

	override public function validateProgram(program:GLProgram):Void
	{
		if (!recording)
		{
			super.validateProgram(program);
			return;
		}

		__begin(GLCommand.VALIDATE_PROGRAM).wInt(__id(program));
	}

	override public function vertexAttrib1f(index:Int, v0:Float):Void
	{
		if (!recording)
		{
			super.vertexAttrib1f(index, v0);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.VERTEX_ATTRIB_1F);
		c.wInt(index);
		c.wFloat(v0);
	}

	override public function vertexAttrib2f(index:Int, v0:Float, v1:Float):Void
	{
		if (!recording)
		{
			super.vertexAttrib2f(index, v0, v1);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.VERTEX_ATTRIB_2F);
		c.wInt(index);
		c.wFloat(v0);
		c.wFloat(v1);
	}

	override public function vertexAttrib3f(index:Int, v0:Float, v1:Float, v2:Float):Void
	{
		if (!recording)
		{
			super.vertexAttrib3f(index, v0, v1, v2);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.VERTEX_ATTRIB_3F);
		c.wInt(index);
		c.wFloat(v0);
		c.wFloat(v1);
		c.wFloat(v2);
	}

	override public function vertexAttrib4f(index:Int, v0:Float, v1:Float, v2:Float, v3:Float):Void
	{
		if (!recording)
		{
			super.vertexAttrib4f(index, v0, v1, v2, v3);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.VERTEX_ATTRIB_4F);
		c.wInt(index);
		c.wFloat(v0);
		c.wFloat(v1);
		c.wFloat(v2);
		c.wFloat(v3);
	}

	override public function vertexAttribDivisor(index:Int, divisor:Int):Void
	{
		if (!recording)
		{
			super.vertexAttribDivisor(index, divisor);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.VERTEX_ATTRIB_DIVISOR);
		c.wInt(index);
		c.wInt(divisor);
	}

	override public function vertexAttribPointer(index:Int, size:Int, type:Int, normalized:Bool, stride:Int, offset:DataPointer):Void
	{
		if (!recording)
		{
			super.vertexAttribPointer(index, size, type, normalized, stride, offset);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.VERTEX_ATTRIB_POINTER);
		c.wInt(index);
		c.wInt(size);
		c.wInt(type);
		c.wBool(normalized);
		c.wInt(stride);
		c.wFloat(offset);
	}

	override public function viewport(x:Int, y:Int, width:Int, height:Int):Void
	{
		if (!recording)
		{
			super.viewport(x, y, width, height);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.VIEWPORT);
		c.wInt(x);
		c.wInt(y);
		c.wInt(width);
		c.wInt(height);
	}

	// ---------------------------------------------------------------------------
	// uploads with an explicit size: record + copy into the arena
	// ---------------------------------------------------------------------------

	override public function bufferData(target:Int, size:Int, srcData:DataPointer, usage:Int):Void
	{
		if (!recording)
		{
			super.bufferData(target, size, srcData, usage);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.BUFFER_DATA);
		c.wInt(target);
		c.wInt(size);
		c.wInt(c.writeData(srcData, size));
		c.wInt(usage);
	}

	override public function bufferSubData(target:Int, dstByteOffset:Int, size:Int, srcData:DataPointer):Void
	{
		if (!recording)
		{
			super.bufferSubData(target, dstByteOffset, size, srcData);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.BUFFER_SUB_DATA);
		c.wInt(target);
		c.wInt(dstByteOffset);
		c.wInt(size);
		c.wInt(c.writeData(srcData, size));
	}

	// ---------------------------------------------------------------------------
	// uniforms (recorded; float arrays are copied because OpenFL reuses the
	// Float32Array that backs every program each frame)
	// ---------------------------------------------------------------------------

	override public function uniform1f(location:GLUniformLocation, v0:Float):Void
	{
		if (!recording)
		{
			super.uniform1f(location, v0);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.UNIFORM_1F);
		c.wInt(location);
		c.wFloat(v0);
	}

	override public function uniform2f(location:GLUniformLocation, v0:Float, v1:Float):Void
	{
		if (!recording)
		{
			super.uniform2f(location, v0, v1);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.UNIFORM_2F);
		c.wInt(location);
		c.wFloat(v0);
		c.wFloat(v1);
	}

	override public function uniform3f(location:GLUniformLocation, v0:Float, v1:Float, v2:Float):Void
	{
		if (!recording)
		{
			super.uniform3f(location, v0, v1, v2);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.UNIFORM_3F);
		c.wInt(location);
		c.wFloat(v0);
		c.wFloat(v1);
		c.wFloat(v2);
	}

	override public function uniform4f(location:GLUniformLocation, v0:Float, v1:Float, v2:Float, v3:Float):Void
	{
		if (!recording)
		{
			super.uniform4f(location, v0, v1, v2, v3);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.UNIFORM_4F);
		c.wInt(location);
		c.wFloat(v0);
		c.wFloat(v1);
		c.wFloat(v2);
		c.wFloat(v3);
	}

	override public function uniform1i(location:GLUniformLocation, v0:Int):Void
	{
		if (!recording)
		{
			super.uniform1i(location, v0);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.UNIFORM_1I);
		c.wInt(location);
		c.wInt(v0);
	}

	override public function uniform2i(location:GLUniformLocation, v0:Int, v1:Int):Void
	{
		if (!recording)
		{
			super.uniform2i(location, v0, v1);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.UNIFORM_2I);
		c.wInt(location);
		c.wInt(v0);
		c.wInt(v1);
	}

	override public function uniform3i(location:GLUniformLocation, v0:Int, v1:Int, v2:Int):Void
	{
		if (!recording)
		{
			super.uniform3i(location, v0, v1, v2);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.UNIFORM_3I);
		c.wInt(location);
		c.wInt(v0);
		c.wInt(v1);
		c.wInt(v2);
	}

	override public function uniform4i(location:GLUniformLocation, v0:Int, v1:Int, v2:Int, v3:Int):Void
	{
		if (!recording)
		{
			super.uniform4i(location, v0, v1, v2, v3);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.UNIFORM_4I);
		c.wInt(location);
		c.wInt(v0);
		c.wInt(v1);
		c.wInt(v2);
		c.wInt(v3);
	}

	private inline function __uniformArray(op:Int, location:GLUniformLocation, count:Int, v:DataPointer, components:Int):Void
	{
		var c:GLCommandBuffer = __begin(op);
		c.wInt(location);
		c.wInt(count);
		c.wInt(c.writeData(v, count * components * 4));
	}

	override public function uniform1fv(location:GLUniformLocation, count:Int, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniform1fv(location, count, v);
			return;
		}

		__uniformArray(GLCommand.UNIFORM_1FV, location, count, v, 1);
	}

	override public function uniform2fv(location:GLUniformLocation, count:Int, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniform2fv(location, count, v);
			return;
		}

		__uniformArray(GLCommand.UNIFORM_2FV, location, count, v, 2);
	}

	override public function uniform3fv(location:GLUniformLocation, count:Int, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniform3fv(location, count, v);
			return;
		}

		__uniformArray(GLCommand.UNIFORM_3FV, location, count, v, 3);
	}

	override public function uniform4fv(location:GLUniformLocation, count:Int, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniform4fv(location, count, v);
			return;
		}

		__uniformArray(GLCommand.UNIFORM_4FV, location, count, v, 4);
	}

	override public function uniform1iv(location:GLUniformLocation, count:Int, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniform1iv(location, count, v);
			return;
		}

		__uniformArray(GLCommand.UNIFORM_1IV, location, count, v, 1);
	}

	override public function uniform2iv(location:GLUniformLocation, count:Int, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniform2iv(location, count, v);
			return;
		}

		__uniformArray(GLCommand.UNIFORM_2IV, location, count, v, 2);
	}

	override public function uniform3iv(location:GLUniformLocation, count:Int, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniform3iv(location, count, v);
			return;
		}

		__uniformArray(GLCommand.UNIFORM_3IV, location, count, v, 3);
	}

	override public function uniform4iv(location:GLUniformLocation, count:Int, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniform4iv(location, count, v);
			return;
		}

		__uniformArray(GLCommand.UNIFORM_4IV, location, count, v, 4);
	}

	private inline function __uniformMatrix(op:Int, location:GLUniformLocation, count:Int, transpose:Bool, v:DataPointer, components:Int):Void
	{
		var c:GLCommandBuffer = __begin(op);
		c.wInt(location);
		c.wInt(count);
		c.wBool(transpose);
		c.wInt(c.writeData(v, count * components * 4));
	}

	override public function uniformMatrix2fv(location:GLUniformLocation, count:Int, transpose:Bool, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniformMatrix2fv(location, count, transpose, v);
			return;
		}

		__uniformMatrix(GLCommand.UNIFORM_MATRIX_2FV, location, count, transpose, v, 4);
	}

	override public function uniformMatrix3fv(location:GLUniformLocation, count:Int, transpose:Bool, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniformMatrix3fv(location, count, transpose, v);
			return;
		}

		__uniformMatrix(GLCommand.UNIFORM_MATRIX_3FV, location, count, transpose, v, 9);
	}

	override public function uniformMatrix4fv(location:GLUniformLocation, count:Int, transpose:Bool, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniformMatrix4fv(location, count, transpose, v);
			return;
		}

		__uniformMatrix(GLCommand.UNIFORM_MATRIX_4FV, location, count, transpose, v, 16);
	}

	override public function uniformMatrix2x3fv(location:GLUniformLocation, count:Int, transpose:Bool, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniformMatrix2x3fv(location, count, transpose, v);
			return;
		}

		__uniformMatrix(GLCommand.UNIFORM_MATRIX_2X3FV, location, count, transpose, v, 6);
	}

	override public function uniformMatrix2x4fv(location:GLUniformLocation, count:Int, transpose:Bool, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniformMatrix2x4fv(location, count, transpose, v);
			return;
		}

		__uniformMatrix(GLCommand.UNIFORM_MATRIX_2X4FV, location, count, transpose, v, 8);
	}

	override public function uniformMatrix3x2fv(location:GLUniformLocation, count:Int, transpose:Bool, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniformMatrix3x2fv(location, count, transpose, v);
			return;
		}

		__uniformMatrix(GLCommand.UNIFORM_MATRIX_3X2FV, location, count, transpose, v, 6);
	}

	override public function uniformMatrix3x4fv(location:GLUniformLocation, count:Int, transpose:Bool, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniformMatrix3x4fv(location, count, transpose, v);
			return;
		}

		__uniformMatrix(GLCommand.UNIFORM_MATRIX_3X4FV, location, count, transpose, v, 12);
	}

	override public function uniformMatrix4x2fv(location:GLUniformLocation, count:Int, transpose:Bool, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniformMatrix4x2fv(location, count, transpose, v);
			return;
		}

		__uniformMatrix(GLCommand.UNIFORM_MATRIX_4X2FV, location, count, transpose, v, 8);
	}

	override public function uniformMatrix4x3fv(location:GLUniformLocation, count:Int, transpose:Bool, v:DataPointer):Void
	{
		if (!recording)
		{
			super.uniformMatrix4x3fv(location, count, transpose, v);
			return;
		}

		__uniformMatrix(GLCommand.UNIFORM_MATRIX_4X3FV, location, count, transpose, v, 12);
	}

	// ---------------------------------------------------------------------------
	// object lifetime (the Haxe-side registry is updated here, the GL object is
	// destroyed on the render thread)
	// ---------------------------------------------------------------------------

	private function __create(op:Int, type:GLObjectType):Dynamic
	{
		if (!recording)
		{
			switch (op)
			{
				case GLSyncOp.CREATE_BUFFER: return super.createBuffer();
				case GLSyncOp.CREATE_FRAMEBUFFER: return super.createFramebuffer();
				case GLSyncOp.CREATE_PROGRAM: return super.createProgram();
				case GLSyncOp.CREATE_QUERY: return super.createQuery();
				case GLSyncOp.CREATE_RENDERBUFFER: return super.createRenderbuffer();
				case GLSyncOp.CREATE_SAMPLER: return super.createSampler();
				case GLSyncOp.CREATE_TEXTURE: return super.createTexture();
				case GLSyncOp.CREATE_TRANSFORM_FEEDBACK: return super.createTransformFeedback();
				default: return super.createVertexArray();
			}
		}

		var request:GLSyncRequest = __sync(op);
		__run(request);
		return cast GLObject.fromInt(type, request.resultI);
	}

	override public function createBuffer():GLBuffer
	{
		return __create(GLSyncOp.CREATE_BUFFER, GLObjectType.BUFFER);
	}

	override public function createFramebuffer():GLFramebuffer
	{
		return __create(GLSyncOp.CREATE_FRAMEBUFFER, GLObjectType.FRAMEBUFFER);
	}

	override public function createProgram():GLProgram
	{
		return __create(GLSyncOp.CREATE_PROGRAM, GLObjectType.PROGRAM);
	}

	override public function createQuery():GLQuery
	{
		return __create(GLSyncOp.CREATE_QUERY, GLObjectType.QUERY);
	}

	override public function createRenderbuffer():GLRenderbuffer
	{
		return __create(GLSyncOp.CREATE_RENDERBUFFER, GLObjectType.RENDERBUFFER);
	}

	override public function createSampler():GLSampler
	{
		return __create(GLSyncOp.CREATE_SAMPLER, GLObjectType.SAMPLER);
	}

	override public function createTexture():GLTexture
	{
		return __create(GLSyncOp.CREATE_TEXTURE, GLObjectType.TEXTURE);
	}

	override public function createTransformFeedback():GLTransformFeedback
	{
		return __create(GLSyncOp.CREATE_TRANSFORM_FEEDBACK, GLObjectType.TRANSFORM_FEEDBACK);
	}

	override public function createVertexArray():GLVertexArrayObject
	{
		return __create(GLSyncOp.CREATE_VERTEX_ARRAY, GLObjectType.VERTEX_ARRAY_OBJECT);
	}

	override public function createShader(type:Int):GLShader
	{
		if (!recording) return super.createShader(type);

		var request:GLSyncRequest = __sync(GLSyncOp.CREATE_SHADER);
		request.i0 = type;
		__run(request);
		return cast GLObject.fromInt(GLObjectType.SHADER, request.resultI);
	}

	private function __delete(op:Int, object:Dynamic):Void
	{
		if (!recording)
		{
			switch (op)
			{
				case GLSyncOp.DELETE_BUFFER: super.deleteBuffer(object);
				case GLSyncOp.DELETE_FRAMEBUFFER: super.deleteFramebuffer(object);
				case GLSyncOp.DELETE_PROGRAM: super.deleteProgram(object);
				case GLSyncOp.DELETE_QUERY: super.deleteQuery(object);
				case GLSyncOp.DELETE_RENDERBUFFER: super.deleteRenderbuffer(object);
				case GLSyncOp.DELETE_SAMPLER: super.deleteSampler(object);
				case GLSyncOp.DELETE_SHADER: super.deleteShader(object);
				case GLSyncOp.DELETE_TEXTURE: super.deleteTexture(object);
				case GLSyncOp.DELETE_TRANSFORM_FEEDBACK: super.deleteTransformFeedback(object);
				default: super.deleteVertexArray(object);
			}
			return;
		}

		if (object == null) return;

		// Async in-stream delete with DEFERRED deregistration: the game thread does
		// NOT call lime_gl_object_deregister here. The first async attempt did, and
		// the C++ registry entry vanished while the render thread was still
		// replaying queued frames whose bindTexture(id) then missed — frosted
		// panels went translucent and some songs rendered black. Now the replayer
		// deregisters by (type, id) at the moment it replays the delete command
		// (lime_gl_object_deregister_by_id), so the entry lives exactly as long as
		// any queued reference. Replay order == record order, so the GL delete
		// still lands after every recorded use; the driver cannot hand the id out
		// again until the delete executes, by which point the stream has passed it.
		var c:GLCommandBuffer = __begin(__deleteCommand(op));
		c.wInt(__id(object));
	}

	private static inline function __deleteCommand(op:Int):Int
	{
		return switch (op)
		{
			case GLSyncOp.DELETE_BUFFER: GLCommand.DELETE_BUFFER_CMD;
			case GLSyncOp.DELETE_FRAMEBUFFER: GLCommand.DELETE_FRAMEBUFFER_CMD;
			case GLSyncOp.DELETE_PROGRAM: GLCommand.DELETE_PROGRAM_CMD;
			case GLSyncOp.DELETE_QUERY: GLCommand.DELETE_QUERY_CMD;
			case GLSyncOp.DELETE_RENDERBUFFER: GLCommand.DELETE_RENDERBUFFER_CMD;
			case GLSyncOp.DELETE_SAMPLER: GLCommand.DELETE_SAMPLER_CMD;
			case GLSyncOp.DELETE_SHADER: GLCommand.DELETE_SHADER_CMD;
			case GLSyncOp.DELETE_SYNC: GLCommand.DELETE_SYNC_CMD;
			case GLSyncOp.DELETE_TEXTURE: GLCommand.DELETE_TEXTURE_CMD;
			case GLSyncOp.DELETE_TRANSFORM_FEEDBACK: GLCommand.DELETE_TRANSFORM_FEEDBACK_CMD;
			default: GLCommand.DELETE_VERTEX_ARRAY_CMD;
		}
	}

	override public function deleteBuffer(buffer:GLBuffer):Void
	{
		__delete(GLSyncOp.DELETE_BUFFER, buffer);
	}

	override public function deleteFramebuffer(framebuffer:GLFramebuffer):Void
	{
		__delete(GLSyncOp.DELETE_FRAMEBUFFER, framebuffer);
	}

	override public function deleteProgram(program:GLProgram):Void
	{
		__delete(GLSyncOp.DELETE_PROGRAM, program);
	}

	override public function deleteQuery(query:GLQuery):Void
	{
		__delete(GLSyncOp.DELETE_QUERY, query);
	}

	override public function deleteRenderbuffer(renderbuffer:GLRenderbuffer):Void
	{
		__delete(GLSyncOp.DELETE_RENDERBUFFER, renderbuffer);
	}

	override public function deleteSampler(sampler:GLSampler):Void
	{
		__delete(GLSyncOp.DELETE_SAMPLER, sampler);
	}

	override public function deleteShader(shader:GLShader):Void
	{
		__delete(GLSyncOp.DELETE_SHADER, shader);
	}

	override public function deleteTexture(texture:GLTexture):Void
	{
		__delete(GLSyncOp.DELETE_TEXTURE, texture);
	}

	override public function deleteTransformFeedback(transformFeedback:GLTransformFeedback):Void
	{
		__delete(GLSyncOp.DELETE_TRANSFORM_FEEDBACK, transformFeedback);
	}

	override public function deleteVertexArray(vertexArray:GLVertexArrayObject):Void
	{
		__delete(GLSyncOp.DELETE_VERTEX_ARRAY, vertexArray);
	}

	// ---------------------------------------------------------------------------
	// program / shader build
	// ---------------------------------------------------------------------------

	override public function attachShader(program:GLProgram, shader:GLShader):Void
	{
		if (program != null && shader != null)
		{
			if (program.refs == null)
			{
				program.refs = [shader];
			}
			else if (program.refs.indexOf(shader) == -1)
			{
				program.refs.push(shader);
			}
		}

		if (!recording)
		{
			super.attachShader(program, shader);
			return;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.ATTACH_SHADER);
		request.i0 = __id(program);
		request.i1 = __id(shader);
		__run(request);
	}

	override public function detachShader(program:GLProgram, shader:GLShader):Void
	{
		if (!recording)
		{
			super.detachShader(program, shader);
			return;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.DETACH_SHADER);
		request.i0 = __id(program);
		request.i1 = __id(shader);
		__run(request);
	}

	override public function bindAttribLocation(program:GLProgram, index:Int, name:String):Void
	{
		if (!recording)
		{
			super.bindAttribLocation(program, index, name);
			return;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.BIND_ATTRIB_LOCATION);
		request.i0 = __id(program);
		request.i1 = index;
		request.s0 = name;
		__run(request);
	}

	override public function compileShader(shader:GLShader):Void
	{
		if (!recording)
		{
			super.compileShader(shader);
			return;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.COMPILE_SHADER);
		request.i0 = __id(shader);
		__run(request);
	}

	override public function linkProgram(program:GLProgram):Void
	{
		if (!recording)
		{
			super.linkProgram(program);
			return;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.LINK_PROGRAM);
		request.i0 = __id(program);
		__run(request);
	}

	override public function shaderSource(shader:GLShader, source:String):Void
	{
		if (!recording)
		{
			super.shaderSource(shader, source);
			return;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.SHADER_SOURCE);
		request.i0 = __id(shader);
		request.s0 = source;
		__run(request);
	}

	// ---------------------------------------------------------------------------
	// queries
	// ---------------------------------------------------------------------------

	override public function getError():Int
	{
		if (!recording) return super.getError();

		var request:GLSyncRequest = __sync(GLSyncOp.GET_ERROR);
		__run(request);
		return request.resultI;
	}

	override public function getParameter(pname:Int):Dynamic
	{
		if (!recording) return super.getParameter(pname);

		if (__parameterCache != null)
		{
			var cached:Dynamic = __parameterCache.get(pname);
			if (cached != null) return cached;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.GET_PARAMETER);
		request.i0 = pname;
		__run(request);
		var value:Dynamic = request.resultV;

		if (__isImmutableParameter(pname))
		{
			if (__parameterCache == null) __parameterCache = new Map<Int, Dynamic>();
			__parameterCache.set(pname, value);
		}

		return value;
	}

	override public function getString(name:Int):String
	{
		if (!recording) return super.getString(name);

		if (__stringCache != null)
		{
			var cached:String = __stringCache.get(name);
			if (cached != null) return cached;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.GET_STRING);
		request.i0 = name;
		__run(request);
		var value:String = request.resultV;

		if (__stringCache == null) __stringCache = new Map<Int, String>();
		__stringCache.set(name, value);

		return value;
	}

	override public function getInteger(pname:Int):Int
	{
		if (!recording) return super.getInteger(pname);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_INTEGER);
		request.i0 = pname;
		__run(request);
		return request.resultI;
	}

	override public function getBoolean(pname:Int):Bool
	{
		if (!recording) return super.getBoolean(pname);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_BOOLEAN);
		request.i0 = pname;
		__run(request);
		return request.resultI != 0;
	}

	override public function getFloat(pname:Int):Float
	{
		if (!recording) return super.getFloat(pname);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_FLOAT);
		request.i0 = pname;
		__run(request);
		return request.resultF;
	}

	override public function getProgramParameter(program:GLProgram, pname:Int):Dynamic
	{
		if (!recording) return super.getProgramParameter(program, pname);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_PROGRAM_PARAMETER);
		request.i0 = __id(program);
		request.i1 = pname;
		__run(request);
		return request.resultI;
	}

	override public function getShaderParameter(shader:GLShader, pname:Int):Dynamic
	{
		if (!recording) return super.getShaderParameter(shader, pname);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_SHADER_PARAMETER);
		request.i0 = __id(shader);
		request.i1 = pname;
		__run(request);
		return request.resultI;
	}

	override public function getProgrami(program:GLProgram, pname:Int):Int
	{
		if (!recording) return super.getProgrami(program, pname);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_PROGRAMI);
		request.i0 = __id(program);
		request.i1 = pname;
		__run(request);
		return request.resultI;
	}

	override public function getShaderi(shader:GLShader, pname:Int):Int
	{
		if (!recording) return super.getShaderi(shader, pname);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_SHADERI);
		request.i0 = __id(shader);
		request.i1 = pname;
		__run(request);
		return request.resultI;
	}

	override public function getProgramInfoLog(program:GLProgram):String
	{
		if (!recording) return super.getProgramInfoLog(program);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_PROGRAM_INFO_LOG);
		request.i0 = __id(program);
		__run(request);
		return request.resultV;
	}

	override public function getShaderInfoLog(shader:GLShader):String
	{
		if (!recording) return super.getShaderInfoLog(shader);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_SHADER_INFO_LOG);
		request.i0 = __id(shader);
		__run(request);
		return request.resultV;
	}

	override public function getShaderSource(shader:GLShader):String
	{
		if (!recording) return super.getShaderSource(shader);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_SHADER_SOURCE);
		request.i0 = __id(shader);
		__run(request);
		return request.resultV;
	}

	override public function getAttribLocation(program:GLProgram, name:String):Int
	{
		if (!recording) return super.getAttribLocation(program, name);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_ATTRIB_LOCATION);
		request.i0 = __id(program);
		request.s0 = name;
		__run(request);
		return request.resultI;
	}

	override public function getUniformLocation(program:GLProgram, name:String):GLUniformLocation
	{
		if (!recording) return super.getUniformLocation(program, name);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_UNIFORM_LOCATION);
		request.i0 = __id(program);
		request.s0 = name;
		__run(request);
		return request.resultI;
	}

	override public function getActiveAttrib(program:GLProgram, index:Int):GLActiveInfo
	{
		if (!recording) return super.getActiveAttrib(program, index);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_ACTIVE_ATTRIB);
		request.i0 = __id(program);
		request.i1 = index;
		__run(request);
		return request.resultO;
	}

	override public function getActiveUniform(program:GLProgram, index:Int):GLActiveInfo
	{
		if (!recording) return super.getActiveUniform(program, index);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_ACTIVE_UNIFORM);
		request.i0 = __id(program);
		request.i1 = index;
		__run(request);
		return request.resultO;
	}

	override public function getExtension(name:String):Dynamic
	{
		if (!recording) return super.getExtension(name);

		if (__extensionCache != null)
		{
			var cached:Dynamic = __extensionCache.get(name);
			if (cached != null) return cached;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.GET_EXTENSION);
		request.s0 = name;
		__run(request);
		var value:Dynamic = request.resultV;

		if (__extensionCache == null) __extensionCache = new Map<String, Dynamic>();
		__extensionCache.set(name, value);

		return value;
	}

	override public function getSupportedExtensions():Array<String>
	{
		if (!recording) return super.getSupportedExtensions();

		var request:GLSyncRequest = __sync(GLSyncOp.GET_SUPPORTED_EXTENSIONS);
		__run(request);
		return request.resultO;
	}

	override public function getContextAttributes():GLContextAttributes
	{
		if (!recording) return super.getContextAttributes();

		var request:GLSyncRequest = __sync(GLSyncOp.GET_CONTEXT_ATTRIBUTES);
		__run(request);
		return (cast request.resultV:GLContextAttributes);
	}

	override public function getShaderPrecisionFormat(shadertype:Int, precisiontype:Int):GLShaderPrecisionFormat
	{
		if (!recording) return super.getShaderPrecisionFormat(shadertype, precisiontype);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_SHADER_PRECISION_FORMAT);
		request.i0 = shadertype;
		request.i1 = precisiontype;
		__run(request);
		return request.resultO;
	}

	override public function getAttachedShaders(program:GLProgram):Array<GLShader>
	{
		if (!recording) return super.getAttachedShaders(program);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_ATTACHED_SHADERS);
		request.i0 = __id(program);
		__run(request);
		return request.resultO;
	}

	override public function getBufferParameter(target:Int, pname:Int):Dynamic
	{
		if (!recording) return super.getBufferParameter(target, pname);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_BUFFER_PARAMETER);
		request.i0 = target;
		request.i1 = pname;
		request.bindBufferTarget = target;
		request.bindBufferId = (target == 0x8892) ? __boundArrayBuffer : __boundElementArrayBuffer;
		__run(request);
		return request.resultI;
	}

	override public function getTexParameter(target:Int, pname:Int):Dynamic
	{
		if (!recording) return super.getTexParameter(target, pname);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_TEX_PARAMETER);
		request.i0 = target;
		request.i1 = pname;
		request.activeTexture = __activeTexture;
		request.bindTextureTarget = target;
		request.bindTextureId = __textureBinding(target);
		__run(request);
		return request.resultI;
	}

	override public function getTexParameterf(target:Int, pname:Int):Float
	{
		if (!recording) return super.getTexParameterf(target, pname);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_TEX_PARAMETERF);
		request.i0 = target;
		request.i1 = pname;
		request.activeTexture = __activeTexture;
		request.bindTextureTarget = target;
		request.bindTextureId = __textureBinding(target);
		__run(request);
		return request.resultF;
	}

	override public function getTexParameteri(target:Int, pname:Int):Int
	{
		if (!recording) return super.getTexParameteri(target, pname);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_TEX_PARAMETERI);
		request.i0 = target;
		request.i1 = pname;
		request.activeTexture = __activeTexture;
		request.bindTextureTarget = target;
		request.bindTextureId = __textureBinding(target);
		__run(request);
		return request.resultI;
	}

	override public function checkFramebufferStatus(target:Int):Int
	{
		if (!recording) return super.checkFramebufferStatus(target);

		var request:GLSyncRequest = __sync(GLSyncOp.CHECK_FRAMEBUFFER_STATUS);
		request.i0 = target;
		request.bindFramebufferTarget = target;
		request.bindFramebufferId = __boundFramebuffer;
		__run(request);
		return request.resultI;
	}

	override public function isEnabled(cap:Int):Bool
	{
		if (!recording) return super.isEnabled(cap);

		var request:GLSyncRequest = __sync(GLSyncOp.IS_ENABLED);
		request.i0 = cap;
		__run(request);
		return request.resultI != 0;
	}

	override public function isTexture(texture:GLTexture):Bool
	{
		if (!recording) return super.isTexture(texture);

		var request:GLSyncRequest = __sync(GLSyncOp.IS_TEXTURE);
		request.i0 = __id(texture);
		__run(request);
		return request.resultI != 0;
	}

	override public function isBuffer(buffer:GLBuffer):Bool
	{
		if (!recording) return super.isBuffer(buffer);

		var request:GLSyncRequest = __sync(GLSyncOp.IS_BUFFER);
		request.i0 = __id(buffer);
		__run(request);
		return request.resultI != 0;
	}

	override public function isFramebuffer(framebuffer:GLFramebuffer):Bool
	{
		if (!recording) return super.isFramebuffer(framebuffer);

		var request:GLSyncRequest = __sync(GLSyncOp.IS_FRAMEBUFFER);
		request.i0 = __id(framebuffer);
		__run(request);
		return request.resultI != 0;
	}

	override public function isProgram(program:GLProgram):Bool
	{
		if (!recording) return super.isProgram(program);

		var request:GLSyncRequest = __sync(GLSyncOp.IS_PROGRAM);
		request.i0 = __id(program);
		__run(request);
		return request.resultI != 0;
	}

	override public function isShader(shader:GLShader):Bool
	{
		if (!recording) return super.isShader(shader);

		var request:GLSyncRequest = __sync(GLSyncOp.IS_SHADER);
		request.i0 = __id(shader);
		__run(request);
		return request.resultI != 0;
	}

	override public function isRenderbuffer(renderbuffer:GLRenderbuffer):Bool
	{
		if (!recording) return super.isRenderbuffer(renderbuffer);

		var request:GLSyncRequest = __sync(GLSyncOp.IS_RENDERBUFFER);
		request.i0 = __id(renderbuffer);
		__run(request);
		return request.resultI != 0;
	}

	override public function getUniformf(program:GLProgram, location:GLUniformLocation):Float
	{
		if (!recording) return super.getUniformf(program, location);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_UNIFORMF);
		request.i0 = __id(program);
		request.i1 = location;
		__run(request);
		return request.resultF;
	}

	override public function getUniformi(program:GLProgram, location:GLUniformLocation):Int
	{
		if (!recording) return super.getUniformi(program, location);

		var request:GLSyncRequest = __sync(GLSyncOp.GET_UNIFORMI);
		request.i0 = __id(program);
		request.i1 = location;
		__run(request);
		return request.resultI;
	}

	// ---------------------------------------------------------------------------
	// uploads that carry a live client pointer
	// (async stream-copy experiment reverted: the Haxe-side byte count has to
	// match what the C++/GL unpacking reads exactly, and a mismatch corrupts the
	// texture instead of failing loudly. Back to the sync round-trip, where the
	// C++ side derives the size itself.)
	// ---------------------------------------------------------------------------

	/**
		Exact byte count for the two format/type combinations openfl actually
		uploads with (BGRA/RGBA + UNSIGNED_BYTE): 4 bytes per pixel, row-aligned
		by construction (width * 4 is always a multiple of any GL alignment), so
		the size is provably `width * height * 4` with no alignment variable.
		Returns -1 for any other combination → caller falls back to the sync path.
	**/
	static function __exactTexBytes(width:Int, height:Int, format:Int, type:Int):Int
	{
		if (width <= 0 || height <= 0) return -1;
		if (type != 0x1401) return -1; // UNSIGNED_BYTE only
		if (format != 0x80E1 && format != 0x1908) return -1; // BGRA | RGBA only
		return width * height * 4;
	}

	// ---------------------------------------------------------------------------
	// payload texture uploads: the two openfl-used combinations (BGRA/RGBA +
	// UNSIGNED_BYTE) are recorded into the stream with an exact-size arena copy —
	// the game thread no longer blocks for the whole upload. Every other
	// format/type combination stays on the synchronous round-trip (the C++ side
	// derives its own unpacking size), so correctness never depends on the Haxe
	// byte math. A null pointer (texImage2D storage allocation) is recorded as
	// payload offset -1 and replayed as a null DataPointer.
	// ---------------------------------------------------------------------------

	override public function texImage2D(target:Int, level:Int, internalformat:Int, width:Int, height:Int, border:Int, format:Int, type:Int, data:DataPointer):Void
	{
		if (!recording)
		{
			super.texImage2D(target, level, internalformat, width, height, border, format, type, data);
			return;
		}

		final exactBytes:Int = __exactTexBytes(width, height, format, type);
		if (exactBytes < 0)
		{
			var request:GLSyncRequest = __sync(GLSyncOp.TEX_IMAGE_2D);
			request.i0 = target;
			request.i1 = level;
			request.i2 = internalformat;
			request.i3 = width;
			request.i4 = height;
			request.i5 = border;
			request.i6 = format;
			request.i7 = type;
			request.p0 = data;
			request.activeTexture = __activeTexture;
			request.bindTextureTarget = target;
			request.bindTextureId = __textureBinding(target);
			request.unpackAlignment = __unpackAlignment;
			__run(request);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.TEX_IMAGE_2D_DATA);
		c.wInt(target);
		c.wInt(level);
		c.wInt(internalformat);
		c.wInt(width);
		c.wInt(height);
		c.wInt(border);
		c.wInt(format);
		c.wInt(type);
		c.wInt(c.writeData(data, exactBytes));
	}

	override public function texSubImage2D(target:Int, level:Int, xoffset:Int, yoffset:Int, width:Int, height:Int, format:Int, type:Int, pixels:DataPointer):Void
	{
		if (!recording)
		{
			super.texSubImage2D(target, level, xoffset, yoffset, width, height, format, type, pixels);
			return;
		}

		final exactBytes:Int = __exactTexBytes(width, height, format, type);
		if (exactBytes < 0)
		{
			var request:GLSyncRequest = __sync(GLSyncOp.TEX_SUB_IMAGE_2D);
			request.i0 = target;
			request.i1 = level;
			request.i2 = xoffset;
			request.i3 = yoffset;
			request.i4 = width;
			request.i5 = height;
			request.i6 = format;
			request.i7 = type;
			request.p0 = pixels;
			request.activeTexture = __activeTexture;
			request.bindTextureTarget = target;
			request.bindTextureId = __textureBinding(target);
			request.unpackAlignment = __unpackAlignment;
			__run(request);
			return;
		}

		var c:GLCommandBuffer = __begin(GLCommand.TEX_SUB_IMAGE_2D_DATA);
		c.wInt(target);
		c.wInt(level);
		c.wInt(xoffset);
		c.wInt(yoffset);
		c.wInt(width);
		c.wInt(height);
		c.wInt(format);
		c.wInt(type);
		c.wInt(c.writeData(pixels, exactBytes));
	}

	override public function compressedTexImage2D(target:Int, level:Int, internalformat:Int, width:Int, height:Int, border:Int, imageSize:Int, data:DataPointer):Void
	{
		if (!recording)
		{
			super.compressedTexImage2D(target, level, internalformat, width, height, border, imageSize, data);
			return;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.COMPRESSED_TEX_IMAGE_2D);
		request.i0 = target;
		request.i1 = level;
		request.i2 = internalformat;
		request.i3 = width;
		request.i4 = height;
		request.i5 = border;
		request.i6 = imageSize;
		request.p0 = data;
		request.activeTexture = __activeTexture;
		request.bindTextureTarget = target;
		request.bindTextureId = __textureBinding(target);
		__run(request);
	}

	override public function compressedTexSubImage2D(target:Int, level:Int, xoffset:Int, yoffset:Int, width:Int, height:Int, format:Int, imageSize:Int, data:DataPointer):Void
	{
		if (!recording)
		{
			super.compressedTexSubImage2D(target, level, xoffset, yoffset, width, height, format, imageSize, data);
			return;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.COMPRESSED_TEX_SUB_IMAGE_2D);
		request.i0 = target;
		request.i1 = level;
		request.i2 = xoffset;
		request.i3 = yoffset;
		request.i4 = width;
		request.i5 = height;
		request.i6 = format;
		request.i7 = imageSize;
		request.p0 = data;
		request.activeTexture = __activeTexture;
		request.bindTextureTarget = target;
		request.bindTextureId = __textureBinding(target);
		__run(request);
	}

	override public function getBufferSubData(target:Int, offset:DataPointer, size:Int, data:DataPointer):Void
	{
		if (!recording)
		{
			super.getBufferSubData(target, offset, size, data);
			return;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.GET_BUFFER_SUB_DATA);
		request.i0 = target;
		request.i1 = size;
		request.p0 = offset;
		request.p1 = data;
		request.bindBufferTarget = target;
		request.bindBufferId = (target == 0x8892) ? __boundArrayBuffer : __boundElementArrayBuffer;
		__run(request);
	}

	override public function drawBuffers(buffers:Array<Int>):Void
	{
		if (!recording)
		{
			super.drawBuffers(buffers);
			return;
		}

		var request:GLSyncRequest = __sync(GLSyncOp.DRAW_BUFFERS);
		request.arr0 = buffers;
		request.bindFramebufferTarget = 0x8D40; // GL.FRAMEBUFFER
		request.bindFramebufferId = __boundFramebuffer;
		__run(request);
	}

	// ---------------------------------------------------------------------------
	// readback
	// ---------------------------------------------------------------------------

	override public function readPixels(x:Int, y:Int, width:Int, height:Int, format:Int, type:Int, pixels:DataPointer):Void
	{
		if (!recording)
		{
			super.readPixels(x, y, width, height, format, type, pixels);
			return;
		}

		// The caller wants the pixels that the commands recorded so far produce,
		// so hand the render thread everything that is still queued before the
		// readback runs. This is the one place where the pipeline has to drain.
		var request:GLSyncRequest = __sync(GLSyncOp.READ_PIXELS);
		request.i0 = x;
		request.i1 = y;
		request.i2 = width;
		request.i3 = height;
		request.i4 = format;
		request.i5 = type;
		request.p0 = pixels;
		request.bindFramebufferTarget = 0x8D40; // GL.FRAMEBUFFER
		request.bindFramebufferId = __boundFramebuffer;
		request.packAlignment = __packAlignment;
		request.flushFrame = thread.prepareFlush();
		__run(request);
	}

	// ---------------------------------------------------------------------------
	// misc
	// ---------------------------------------------------------------------------

	private function __isImmutableParameter(pname:Int):Bool
	{
		return switch (pname)
		{
			// VENDOR / RENDERER / VERSION / SHADING_LANGUAGE_VERSION
			case 0x1F00, 0x1F01, 0x1F02, 0x8B8C: true;
			// MAX_* limits
			case 0x0D33, 0x851C, 0x0D3A, 0x8869, 0x8DFB, 0x8DFC, 0x8DFD, 0x8B4D, 0x8B4C, 0x8872, 0x84E8, 0x8D57: true;
			// framebuffer / depth / stencil bit depths
			case 0x0D52, 0x0D53, 0x0D54, 0x0D55, 0x0D56, 0x0D57: true;
			default: false;
		}
	}
}

#end
