package lime.graphics.render;

#if (lime_cffi && (lime_opengl || lime_opengles) && (cpp || hl) && !macro && !lime_doc_gen)

import haxe.io.Bytes;
import lime.utils.DataPointer;

/**
	One recorded chunk of a frame: a flat command stream plus the data arena that
	payload commands point into.

	Both halves are **grow-only and pooled**. A slot's buffer survives across
	frames, so in steady state a frame allocates nothing: `reset()` rewinds the
	write positions, the same `Bytes` objects are reused, and only a frame that
	outgrows the high-water mark pays for a reallocation (which is then kept).

	Layout of a command:

	```
	[ opcode : int32 ][ arg0 ][ arg1 ] ...
	```

	`Int32` arguments and opcodes occupy 4 bytes; `Float64` values (floats,
	`DataPointer` addresses) occupy 8. The decoder knows the width of every
	argument from the opcode, so the stream carries no sizes or counts. See
	`GLCommand` for the argument list of every opcode.
**/
@:noDebug
class GLCommandBuffer
{
	/** Command stream. Grows by doubling; never shrinks. **/
	public var ops:Bytes;

	/** Write position in `ops` (always a multiple of 8). **/
	public var opsLength:Int;

	/** Payload arena for `bufferData` / uniform arrays. Grows by doubling. **/
	public var data:Bytes;

	/** Write position in `data`. **/
	public var dataLength:Int;

	/** Number of `begin()` calls since the last reset - the frame's draw-command count. **/
	public var commandCount:Int;

	/** Decoder position in `ops`. Only touched by the render thread. **/
	public var readPos:Int;

	public function new()
	{
		ops = Bytes.alloc(64 * 1024);
		data = Bytes.alloc(256 * 1024);
		opsLength = 0;
		dataLength = 0;
		commandCount = 0;
		readPos = 0;
	}

	// ------------------------------------------------------------------ write --

	public function reset():Void
	{
		opsLength = 0;
		dataLength = 0;
		commandCount = 0;
		readPos = 0;

		// Shrink a payload arena that a large texture upload inflated: a 50MB
		// upload would otherwise leave every frame slot holding its high-water
		// Bytes forever (3 slots = O(150MB) resident). Only fires when the last
		// frame actually used a small fraction of a large arena, so steady-state
		// frames never pay for a reallocation.
		if (data != null && data.length > 16 * 1024 * 1024 && dataLength < 2 * 1024 * 1024)
		{
			data = Bytes.alloc(16 * 1024 * 1024);
		}
	}

	public inline function begin(command:Int):Void
	{
		if (opsLength + 4 > ops.length) __growOps(opsLength + 4);
		ops.setInt32(opsLength, command);
		opsLength += 4;
		commandCount++;
	}

	public inline function wInt(value:Int):Void
	{
		if (opsLength + 4 > ops.length) __growOps(opsLength + 4);
		ops.setInt32(opsLength, value);
		opsLength += 4;
	}

	public inline function wFloat(value:Float):Void
	{
		if (opsLength + 8 > ops.length) __growOps(opsLength + 8);
		ops.setDouble(opsLength, value);
		opsLength += 8;
	}

	public inline function wBool(value:Bool):Void
	{
		wInt(value ? 1 : 0);
	}

	/**
		Copies `size` bytes from a client pointer into the arena and returns the
		arena offset. Returns 0 (a valid, empty offset) when `size <= 0`, and
		**-1** when the source pointer is null — openfl uploads a null pointer
		for texImage2D storage allocations (`RectangleTexture` constructor), and
		memcpying from address 0 is a hard SEH. The replayer turns offset -1 back
		into a null DataPointer so the GL call keeps its allocation semantics.
	**/
	public function writeData(src:DataPointer, size:Int):Int
	{
		if (size <= 0) return 0;

		// null-pointer upload: record -1, do not copy. uintptr_t first — MSVC
		// rejects `(void*)(double)` outright (C2440).
		if (untyped __cpp__('(uintptr_t)({0}) == 0', src)) return -1;

		__ensureData(size);

		var offset:Int = dataLength;
		var base:DataPointer = data;
		var dst:DataPointer = base + offset;

		untyped __cpp__('memcpy((void*)(uintptr_t)({0}), (const void*)(uintptr_t)({1}), (size_t)({2}))', dst, src, size);

		dataLength += size;
		return offset;
	}

	/** Copies `count` 4-byte elements (the layout of every `Float32Array` upload). **/
	public inline function writeFloats(src:DataPointer, count:Int):Int
	{
		return writeData(src, count * 4);
	}

	// ------------------------------------------------------------------- read --

	public inline function rInt():Int
	{
		var value:Int = ops.getInt32(readPos);
		readPos += 4;
		return value;
	}

	public inline function rFloat():Float
	{
		var value:Float = ops.getDouble(readPos);
		readPos += 8;
		return value;
	}

	public inline function rBool():Bool
	{
		return rInt() != 0;
	}

	/** Arena base address, resolved once per replay (after any growth). **/
	public function dataPointer():DataPointer
	{
		if (data == null) data = Bytes.alloc(1024);
		var base:DataPointer = data;
		return base;
	}

	/** True when nothing was recorded since the last reset. **/
	public inline function isEmpty():Bool
	{
		return opsLength == 0;
	}

	// ------------------------------------------------------------------ grow --

	private function __growOps(needed:Int):Void
	{
		var size:Int = ops.length << 1;
		if (size < needed) size = needed;
		if (size < 1024) size = 1024;

		var next:Bytes = Bytes.alloc(size);
		next.blit(0, ops, 0, opsLength);
		ops = next;
	}

	private function __ensureData(extra:Int):Void
	{
		if (data == null) data = Bytes.alloc(1024);

		if (dataLength + extra > data.length)
		{
			var size:Int = data.length << 1;
			if (size < dataLength + extra) size = dataLength + extra;

			var next:Bytes = Bytes.alloc(size);
			next.blit(0, data, 0, dataLength);
			data = next;
		}
	}
}

#end
