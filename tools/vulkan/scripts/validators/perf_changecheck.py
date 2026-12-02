#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""perf_changecheck.py -- static verification for the 2026-10-16 Lime perf batch.
Exit code = number of failures. Problem lines use the `!!` prefix convention."""
import io, os, re, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
fails = []

def read(rel):
    with io.open(os.path.join(ROOT, rel), "r", encoding="utf-8-sig") as f:
        return f.read()

def check(cond, ok_msg, fail_msg):
    if cond:
        print("ok  " + ok_msg)
    else:
        fails.append(fail_msg)
        print("!!  " + fail_msg)

def brace_balance(txt):
    # rough structural sanity for brace/paren pairs, ignoring strings/comments coarsely
    return txt.count("{") - txt.count("}"), txt.count("(") - txt.count(")")

# 1. EventMacro: lazy timestamp
p = "src/lime/_internal/macros/EventMacro.hx"
t = read(p)
check("__timestamp = -1;" in t and "= lime.system.System.getTimer();" not in t,
      p + ": dispatch uses lazy timestamp (no code-path getTimer)",
      p + ": dispatch still calls System.getTimer() in code")

# 2. Event.hx doc updated
p = "src/lime/app/Event.hx"
t = read(p)
check("resolve lazily" in t, p + ": doc updated", p + ": doc not updated")

# 3. NativeWindow: cached make-current
p = "src/lime/_internal/backend/native/NativeWindow.hx"
t = read(p)
check("public static var __currentContextHandle:Dynamic = null;" in t,
      p + ": static cache declared", p + ": static cache missing")
check(re.search(r"if \(__currentContextHandle != handle\)\s*\{[^}]*make_current", t, re.S) is not None,
      p + ": render() skips make_current when unchanged",
      p + ": render() conditional make_current missing")
check(t.count("NativeCFFI.lime_window_context_make_current(") == 1,
      p + ": exactly one make_current call site",
      p + ": unexpected make_current call count: %d" % t.count("NativeCFFI.lime_window_context_make_current("))
closeblk = t[t.index("public function close():Void"):t.index("public function contextFlip")]
check("__currentContextHandle = null;" in closeblk,
      p + ": close() invalidates cache", p + ": close() does not invalidate cache")
b, q = brace_balance(t)
check(b == 0 and q == 0, p + ": braces/parens balanced (%d/%d)" % (b, q),
      p + ": braces/parens unbalanced (%d/%d)" % (b, q))

# 4. NativeApplication: context-lost invalidation + in-place timer compaction
p = "src/lime/_internal/backend/native/NativeApplication.hx"
t = read(p)
check("lime._internal.backend.native.NativeWindow.__currentContextHandle = null;" in t,
      p + ": RENDER_CONTEXT_LOST invalidates cache", p + ": context-lost invalidation missing")
check(".filter(function(val)" not in t,
      p + ": updateTimer filter() removed", p + ": updateTimer still uses filter()")
check("Timer.sRunningTimers.splice(i, 1);" in t,
      p + ": in-place compaction present", p + ": in-place compaction missing")
b, q = brace_balance(t)
check(b == 0 and q == 0, p + ": braces/parens balanced (%d/%d)" % (b, q),
      p + ": braces/parens unbalanced (%d/%d)" % (b, q))

# 5. DataPointer: cpp fast path
p = "src/lime/utils/DataPointer.hx"
t = read(p)
m = re.search(r"private static function __withOffset.*?^\}", t, re.S | re.M)
check(m is not None and "#if (cpp && !cppia && !doc_gen)" in m.group(0)
      and "__cpp__" in m.group(0) and m.group(0).index("cpp && !cppia") < m.group(0).index("lime_cffi && !macro"),
      p + ": __withOffset has cpp inline fast path first",
      p + ": __withOffset cpp fast path missing/misordered")
b, q = brace_balance(t)
check(b == 0 and q == 0, p + ": braces/parens balanced (%d/%d)" % (b, q),
      p + ": braces/parens unbalanced (%d/%d)" % (b, q))

# 6. HTML5Application: onUpdate dispatched once per frame
p = "src/lime/_internal/backend/html5/HTML5Application.hx"
t = read(p)
blk = t[t.index("private function handleApplicationEvent(?__):Void"):]
blk = blk[:blk.index("public function setVSyncMode")]
check(blk.count("parent.onUpdate.dispatch") == 1,
      p + ": onUpdate dispatched exactly once per frame",
      p + ": onUpdate dispatch count = %d" % blk.count("parent.onUpdate.dispatch"))
b, q = brace_balance(t)
check(b == 0 and q == 0, p + ": braces/parens balanced (%d/%d)" % (b, q),
      p + ": braces/parens unbalanced (%d/%d)" % (b, q))

# 7. Assets: LibrarySymbol fast path
p = "src/lime/utils/Assets.hx"
t = read(p)
blk = t[t.index("private class LibrarySymbol"):]
check('libraryName = "default";' in blk and "colonIndex == -1" in blk,
      p + ": no-colon fast path present", p + ": LibrarySymbol fast path missing")
b, q = brace_balance(t)
check(b == 0 and q == 0, p + ": braces/parens balanced (%d/%d)" % (b, q),
      p + ": braces/parens unbalanced (%d/%d)" % (b, q))

# 8. SDLApplication: cached LIME_DEBUG
p = "project/src/backend/sdl/SDLApplication.cpp"
t = read(p)
check(t.count('getenv ("LIME_DEBUG")') == 1,
      p + ": getenv(LIME_DEBUG) queried exactly once",
      p + ": getenv(LIME_DEBUG) count = %d" % t.count('getenv ("LIME_DEBUG")'))
check("LimeDebugEnabled ()" in t and t.count("LimeDebugEnabled ()") == 3,
      p + ": both call sites use cached helper (helper + 2 uses)",
      p + ": LimeDebugEnabled usage count = %d" % t.count("LimeDebugEnabled ()"))
b, q = brace_balance(t)
check(b == 0 and q == 0, p + ": braces/parens balanced (%d/%d)" % (b, q),
      p + ": braces/parens unbalanced (%d/%d)" % (b, q))

# 9. OpenGLBindings: tex_parameteri fixed
p = "project/src/graphics/opengl/OpenGLBindings.cpp"
t = read(p)
# the four functions appear in this order; compare the text between consecutive
# name occurrences (segment after each name holds exactly that function's body)
order = ["lime_gl_tex_parameterf", "hl_gl_tex_parameterf",
         "lime_gl_tex_parameteri", "hl_gl_tex_parameteri"]
positions = [t.index(n) for n in order]
segments = {}
for i, n in enumerate(order):
    end = positions[i + 1] if i + 1 < len(order) else positions[i] + 400
    segments[n] = t[positions[i]:end]

for name in ("lime_gl_tex_parameteri", "hl_gl_tex_parameteri"):
    seg = segments[name]
    check("glTexParameteri (" in seg and "glTexParameterf" not in seg,
          p + ": %s -> glTexParameteri" % name,
          p + ": %s still wrong" % name)
for name in ("lime_gl_tex_parameterf", "hl_gl_tex_parameterf"):
    seg = segments[name]
    check("glTexParameterf (" in seg and "glTexParameteri" not in seg,
          p + ": %s unchanged" % name,
          p + ": %s unexpectedly changed" % name)

# 10. Font: SetSize cache
p = "project/include/text/Font.h"
th = read(p)
check("size_t mDPI;" in th, p + ": mDPI declared", p + ": mDPI missing in header")
p = "project/src/text/Font.cpp"
t = read(p)
check("mSize = 0;" in t and "mDPI = 0;" in t, p + ": cache fields initialized in ctor",
      p + ": ctor does not init cache fields")
check("if (size == mSize && dpi == mDPI) {" in t, p + ": SetSize cache guard present",
      p + ": SetSize cache guard missing")
dec = t[t.index("void* Font::Decompose"):t.index("int Font::GetAscender") :]
check("mSize = 0;" in dec and "mDPI = 0;" in dec,
      p + ": Decompose invalidates cache", p + ": Decompose does not invalidate cache")
check("mDPI = dpi;" in t, p + ": SetSize stores mDPI", p + ": SetSize does not store mDPI")
# absolute brace/paren balance is not meaningful for this file (pre-existing
# imbalance inside comments); require the edit to keep the baseline delta zero
bk = read(".workbuddy/backup/perf-2026-10-16/" + p)
check(t.count("{") - bk.count("{") == t.count("}") - bk.count("}")
      and t.count("(") - bk.count("(") == t.count(")") - bk.count(")"),
      p + ": brace/paren delta vs backup is symmetric",
      p + ": brace/paren delta vs backup is asymmetric")

# 11. SDLSound: grow-only decode buffer
p = "project/src/media/SDLSound.cpp"
t = read(p)
check("decodeBufferSize > sample->buffer_size && !Sound_SetBufferSize" in t,
      p + ": grow-only buffer condition", p + ": buffer condition not grow-only")
b, q = brace_balance(t)
check(b == 0 and q == 0, p + ": braces/parens balanced (%d/%d)" % (b, q),
      p + ": braces/parens unbalanced (%d/%d)" % (b, q))

print("")
print("perf_changecheck: %d failure(s)" % len(fails))
sys.exit(len(fails))
