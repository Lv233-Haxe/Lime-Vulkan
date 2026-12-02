#!/usr/bin/env python3
"""Static checks for Haxe compile errors across the vulkan package.

Every failure mode below only surfaces at compile time, so catching them
without a build is worth the effort:

1. Calling a private `VK.__xxx` without a matching `@:allow(...)` entry
   -> "Cannot access private field".
2. A `@:allow(lime.graphics.vulkan.X)` target whose class no longer exists
   -> migration debris (harmless but noisy).
3. Referencing `VK.FOO` / `VKStructureType.FOO` where FOO is not declared
   -> "Field FOO not found" / "has no field".
4. Calling / reading a member that a known receiver type does not declare
   -> "<Type> has no field FOO".
5. An unqualified instance-field access inside a `static function`
   -> "Cannot access FOO in static function".
6. A `static` member declared twice on the same class
   -> "Duplicate class field declaration : FOO".
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vk_fix_static_field_access as staticfix

ROOT = r"D:\Lime-8.4.0-preview"
SRC = os.path.join(ROOT, "src")
PKG = os.path.join(SRC, "lime", "graphics", "vulkan")
VK_HX = os.path.join(PKG, "VK.hx")

PRIVATE_MEMBERS = ["__makeHandle", "__isZero", "__scorePhysicalDevice", "__toInt64"]

# Directories outside the vulkan package that consume the API and need the same checks
EXTRA_ROOTS = [os.path.join(ROOT, "tests", "vulkan-smoke", "Source")]

# Classes whose static members are referenced as `<Class>.<MEMBER>` in this package.
STATIC_HOLDERS = ["VK", "VKStructureType"]


def allow_list(vk_src, member):
    m = re.search(r"((?:[ \t]*@:allow\([^)]+\)\n)+)[ \t]*(?:@:allow[^\n]*\n[ \t]*)*"
                  r"private\s+static\s+(?:inline\s+)?function\s+%s\b" % re.escape(member), vk_src)
    return set(re.findall(r"@:allow\(([^)]+)\)", m.group(1))) if m else set()


def declared_members(path):
    """Static members (vars + functions) declared on a class, public or private.

    Private ones are included so the reference check does not flag them; whether
    they are *reachable* is check 1's job.
    """
    if not os.path.exists(path):
        return None
    src = open(path, encoding="utf-8").read()
    names = set(re.findall(r"(?:public|private)\s+static\s+(?:inline\s+)?var\s+(\w+)", src))
    names |= set(re.findall(r"(?:public|private)\s+static\s+(?:inline\s+)?function\s+(\w+)", src))
    return names


def strip_haxe(text):
    """Blank out comments and string literals while preserving line count.

    Line numbers are reported to the user, so the stripped text must keep a 1:1
    line mapping with the original (a block comment must leave its newlines
    behind, not vanish them).
    """
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    text = re.sub(r'"(\\.|[^"\\])*"', '""', text)
    return text


def line_scopes(src):
    """line index -> unique key of the enclosing function, or None at class level."""
    scopes = []
    for _i, (name, is_static, _d, open_line) in staticfix.enclosing_functions(src.split("\n")):
        scopes.append((name, open_line) if name is not None else None)
    return scopes


def line_of(src, pos):
    return src.count("\n", 0, pos)


def haxe_files():
    for dirpath, _dirs, files in os.walk(SRC):
        for f in files:
            if f.endswith(".hx"):
                yield os.path.join(dirpath, f)


# --------------------------------------------------------------------------
# check 4 / 5: instance-method existence, and missing well-known imports
# --------------------------------------------------------------------------

TYPE_HINT = re.compile(r"(?:public|private)\s+var\s+(\w+)\s*(?:\([^)]*\))?\s*:\s*([\w.]+)")
PARAM_LIST = re.compile(r"function\s+\w+\s*\(([^)]*)\)")
LOCAL_DECL = re.compile(r"\bvar\s+(\w+)\s*:\s*([\w.]+)")
CALL_RE = re.compile(r"(?<![\w.])([a-z_]\w*)\.(\w+)\s*\(")

WELL_KNOWN_IMPORT = {
    "Int64": "haxe.Int64",
    "Bytes": "haxe.io.Bytes",
    "Map": None,          # built-in, no import needed
    "Array": None,
}


def member_names(pkg_dir):
    """class -> (member names, {function name -> declared return type})."""
    out = {}
    returns = {}
    for f in os.listdir(pkg_dir):
        if not f.endswith(".hx"):
            continue
        src = open(os.path.join(pkg_dir, f), encoding="utf-8").read()
        names = set(re.findall(r"(?:public|private)\s+(?:static\s+)?(?:inline\s+)?function\s+(\w+)", src))
        names |= set(re.findall(r"(?:public|private)\s+(?:static\s+)?var\s+(\w+)", src))
        cls = f[:-3]
        out[cls] = names
        returns[cls] = dict(re.findall(
            r"(?:public|private)\s+(?:static\s+)?(?:inline\s+)?function\s+(\w+)\s*\([^)]*\)\s*:\s*([\w.]+)", src))
    return out, returns


# `recv.field` that is NOT a call (`recv.field(`) and NOT part of a longer
# chain (`a.b.c` - the leading `.` is excluded by the lookbehind).
FIELD_ACCESS_RE = re.compile(r"(?<![\w.])([a-z_]\w*)\.(\w+)(?![.\w(])")

# `var x = recv.factory (...)` - a local initialised from a factory call.
FACTORY_RE = re.compile(r"\bvar\s+(\w+)\s*=\s*(\w+)\.(\w+)\s*\(")


def check_members_and_imports(pkg_dir, classes, problems):
    members, returns = member_names(pkg_dir)
    known = set(members)
    calls = 0
    field_reads = 0

    targets = [(cls, os.path.join(pkg_dir, cls + ".hx")) for cls in classes]
    for extra in EXTRA_ROOTS:
        for dirpath, _dirs, files in os.walk(extra):
            for f in files:
                if f.endswith(".hx"):
                    targets.append((f[:-3], os.path.join(dirpath, f)))

    for cls, path in targets:
        raw = open(path, encoding="utf-8").read()
        src = strip_haxe(raw)
        scopes = line_scopes(src)

        # ---- resolve receiver -> type, scoped per function -------------------
        # A per-file table is wrong: two methods in the same class routinely
        # name locals the same way (`pool:VKQueryPool` in one, a `VKCommandPool`
        # field in another), and a merged table then reports phantom missing
        # members. Keys are `(function_key, ident)`, with class fields stored
        # under `None` as a method-visible fallback.
        types = {}
        ambiguous = set()

        def add(scope, ident, tp):
            key = (scope, ident)
            prev = types.get(key)
            if prev is not None and prev != tp:
                ambiguous.add(key)
            else:
                types.setdefault(key, tp)

        def lookup(recv, pos):
            sc = scopes[line_of(src, pos)]
            for key in ((sc, recv), (None, recv)):
                if key in ambiguous:
                    return None
                if key in types:
                    return types[key]
            return None

        for m in TYPE_HINT.finditer(src):
            add(None, m.group(1), m.group(2))
        for m in PARAM_LIST.finditer(src):
            sc = scopes[line_of(src, m.start())]
            for part in m.group(1).split(","):
                if ":" in part:
                    nm, tp = part.split(":", 1)
                    add(sc, nm.strip(), tp.strip())
        for m in LOCAL_DECL.finditer(src):
            add(scopes[line_of(src, m.start())], m.group(1), m.group(2))
        # `var x = SomeClass.someFactory (...)` / `var x = recv.someFactory (...)`:
        # propagate the factory's declared return type onto the new local. This is
        # how the feature / property accessors and the device factory methods are
        # consumed, so it is what makes the checks below bite. Runs to a fixed
        # point because one factory's result often feeds the next call.
        def propagate():
            changed = 0
            for m in FACTORY_RE.finditer(src):
                sc = scopes[line_of(src, m.start())]
                ident, owner, fn = m.group(1), m.group(2), m.group(3)
                before = types.get((sc, ident))
                if owner in known and fn in returns.get(owner, {}):
                    add(sc, ident, returns[owner][fn])
                else:
                    otp = lookup(owner, m.start())
                    if otp is not None:
                        otp = otp.split(".")[-1]
                        if otp in known and fn in returns.get(otp, {}):
                            add(sc, ident, returns[otp][fn])
                if types.get((sc, ident)) != before:
                    changed += 1
            return changed

        for _round in range(4):
            if not propagate():
                break

        # ---- check calls on receivers whose type we know and that live in-package
        for m in CALL_RE.finditer(src):
            recv, meth = m.group(1), m.group(2)
            tp = lookup(recv, m.start())
            if tp is None:
                continue
            tp = tp.split(".")[-1]
            if tp not in known:
                continue
            calls += 1
            if meth not in members[tp]:
                line = line_of(src, m.start()) + 1
                problems.append(("%s.hx" % cls,
                                 "line %d: %s.%s() - %s has no such member" % (line, recv, meth, tp)))

        # ---- check plain field reads on the same known receivers
        for m in FIELD_ACCESS_RE.finditer(src):
            recv, fld = m.group(1), m.group(2)
            tp = lookup(recv, m.start())
            if tp is None:
                continue
            tp = tp.split(".")[-1]
            if tp not in known:
                continue
            field_reads += 1
            if fld not in members[tp]:
                line = line_of(src, m.start()) + 1
                problems.append(("%s.hx" % cls,
                                 "line %d: %s.%s - %s has no such field" % (line, recv, fld, tp)))

        # ---- missing well-known imports
        for ident, mod in WELL_KNOWN_IMPORT.items():
            if mod is None:
                continue
            if re.search(r"(?<![\w.])%s\b" % ident, src) and ("import %s;" % mod) not in raw:
                problems.append(("%s.hx" % cls, "uses %s but does not import %s" % (ident, mod)))

    return calls, field_reads


# --------------------------------------------------------------------------
# check 5 / 6: static-context field access, duplicate static members
# --------------------------------------------------------------------------

def check_static_field_access(pkg_dir, problems):
    """Bare `field = ...` inside a `static function` is a hard compile error."""
    sites = 0
    for f in sorted(os.listdir(pkg_dir)):
        if not f.endswith(".hx"):
            continue
        n, changes = staticfix.fix_file(os.path.join(pkg_dir, f), apply=False)
        if not n:
            continue
        sites += n
        lines = ", ".join(str(ln) for ln, _o, _n2 in changes[:6])
        problems.append((f, "%d unqualified instance-field access(es) inside a static function (line%s %s)"
                         % (n, "" if n == 1 else "s", lines)))
    return sites


TYPE_HOLDER_RE = re.compile(r"^\tpublic\s+static\s+(?:inline\s+)?(?:var|function)\s+(\w+)", re.M)


CLASS_HEAD_RE = re.compile(r"^(?:private\s+|extern\s+)?class\s+(\w+)", re.M)
# any member declaration inside a class: Haxe has no overloading, so the same name
# twice in one class is always "Duplicate class field declaration" - whether it is a
# constant, a var or a function with a different parameter list.
MEMBER_DECL_RE = re.compile(
    r"^[ \t]*(?:@:\w+(?:\([^)]*\))?\s*)*"
    r"(?:public|private)\s+(?:static\s+)?(?:inline\s+)?(?:override\s+)?"
    r"(?:function\s+(\w+)|var\s+(\w+))", re.M)


def _class_chunks(src):
    """Split a file into (class_name, start_offset, chunk) per top-level class."""
    heads = list(CLASS_HEAD_RE.finditer(src))
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(src)
        yield h.group(1), h.start(), src[h.start():end]


def check_duplicate_members(pkg_dir, problems):
    """Duplicate declarations: static members AND instance members / functions.

    The instance half was added after a real compile error: VKDevice already had
    `getBufferMemoryRequirements2(buffer:VKBuffer)` and a new maintenance4 method
    of the same name was silently accepted by the old check (it only looked at
    `static ... var`), while Haxe reported "Duplicate class field declaration".
    """
    checked = 0
    files = []
    for d in (pkg_dir, *EXTRA_ROOTS):
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if f.endswith(".hx"):
                files.append(os.path.join(d, f))

    for path in files:
        src = open(path, encoding="utf-8", errors="replace").read()
        for class_name, base, chunk in _class_chunks(src):
            seen = {}
            for m in MEMBER_DECL_RE.finditer(chunk):
                name = m.group(1) or m.group(2)
                line = src.count("\n", 0, base + m.start()) + 1
                checked += 1
                if name in seen:
                    problems.append((os.path.basename(path),
                                     "line %d: duplicate member %s.%s (first declared at line %d)"
                                     % (line, class_name, name, seen[name])))
                else:
                    seen[name] = line
    return checked


# --------------------------------------------------------------------------
# check 6: out-of-package private access on VulkanRenderContext
# --------------------------------------------------------------------------

def check_context_private_access(problems):
    """Files outside lime/graphics/vulkan that touch __windowHandle need
    @:access(lime.graphics.VulkanRenderContext) (the owner is exempt)."""
    owner = os.path.join(SRC, "lime", "graphics", "VulkanRenderContext.hx")
    checked = 0

    for dirpath, _dirs, files in os.walk(os.path.join(SRC, "lime")):
        for f in files:
            if not f.endswith(".hx"):
                continue
            path = os.path.join(dirpath, f)
            if os.path.normcase(path) == os.path.normcase(owner):
                continue
            if os.path.normcase(os.path.dirname(path)).startswith(os.path.normcase(PKG)):
                continue
            src = open(path, encoding="utf-8", errors="replace").read()
            if "__windowHandle" not in src:
                continue
            checked += 1
            if "@:access(lime.graphics.VulkanRenderContext)" not in src:
                problems.append((os.path.relpath(path, ROOT),
                                 "touches __windowHandle without @:access(lime.graphics.VulkanRenderContext)"))

    return checked


# --------------------------------------------------------------------------
# check 7: null misuse around haxe.Int64
# --------------------------------------------------------------------------
#
# On static targets (cpp / hl) `haxe.Int64` is a value type, so null cannot be
# compared against it nor returned in its place:
#
#     public function f(value:Int64):Bool { if (value == null) ... }  -> error
#     public function g():Int64 { return null; }                      -> error
#
# ...but an *optional* parameter typed `Int64 = null` IS fine (Haxe types it as
# Null<Int64>), which is why the rest of the package uses `offset:Int64 = null`
# everywhere. Getting this wrong only shows up when the user compiles.

FUNC_START_RE = re.compile(
    r"^[ \t]*(?:(?:public|private|static|inline|override|extern)[ \t]+)*function[ \t]+(\w+)[ \t]*\(", re.M)


def split_params(block):
    """Split a parameter list on top-level commas -> [(name, type, optional)]."""
    parts, depth, cur = [], 0, ""
    for ch in block:
        if ch in "(<[":
            depth += 1
        elif ch in ")>]":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)

    out = []
    for p in parts:
        m = re.match(r"\s*(\w+)\s*:\s*([A-Za-z_][\w.<>]*)\s*(?:=(.*))?$", p, re.S)
        if m:
            out.append((m.group(1), m.group(2), m.group(3) is not None))
    return out


def check_int64_null(paths, problems):
    """C3864-free equivalent of the compiler's 'null can't be used as basic type'."""
    checked = 0
    for path in paths:
        rel = os.path.relpath(path, ROOT)
        src = strip_haxe(open(path, encoding="utf-8", errors="replace").read())

        for fm in FUNC_START_RE.finditer(src):
            brace = src.find("{", fm.end() - 1)
            if brace < 0:
                continue
            depth, end = 0, None
            for j in range(brace, len(src)):
                if src[j] == "{":
                    depth += 1
                elif src[j] == "}":
                    depth -= 1
                    if depth == 0:
                        end = j
                        break
            if end is None:
                continue

            head = src[fm.start():brace]
            body = src[brace:end]
            body_start = brace

            ret = None
            rm = re.search(r"\)\s*:\s*([A-Za-z_][\w.<>]*)", head)
            if rm:
                ret = rm.group(1)

            pb = re.search(r"\((.*)\)\s*(?::[\s\S]*)?$", head, re.S)
            for name, typ, optional in split_params(pb.group(1) if pb else ""):
                if typ != "Int64" or optional:
                    continue
                checked += 1
                for m in re.finditer(r"(?<![.\w])%s\s*(?:==|!=)\s*null" % re.escape(name), body):
                    line = src.count("\n", 0, body_start + m.start()) + 1
                    problems.append((rel, "line %d: %s is a required Int64 - comparing it to null "
                                          "breaks static targets (make it `Int64? / = null` or compare "
                                          "high/low)" % (line, name)))

            if ret == "Int64":
                checked += 1
                for m in re.finditer(r"return\s+null\s*;", body):
                    line = src.count("\n", 0, body_start + m.start()) + 1
                    problems.append((rel, "line %d: returning null from an Int64 function breaks static "
                                          "targets - return Int64.ofInt(0) like VKSemaphore.getCounterValue() "
                                          "does" % line))

            for m in re.finditer(r"var\s+(\w+)\s*:\s*Int64\s*=\s*null", body):
                line = src.count("\n", 0, body_start + m.start()) + 1
                problems.append((rel, "line %d: %s typed Int64 cannot hold null on static targets"
                                      % (line, m.group(1))))
    return checked


def main():
    vk_src = open(VK_HX, encoding="utf-8").read()
    classes = sorted(f[:-3] for f in os.listdir(PKG) if f.endswith(".hx"))

    declared = {}
    for holder in STATIC_HOLDERS:
        declared[holder] = declared_members(os.path.join(PKG, holder + ".hx"))

    problems = []
    private_sites = 0
    member_refs = 0

    # ---- 1 + 2: private access & stale @:allow --------------------------------
    for member in PRIVATE_MEMBERS:
        allows = allow_list(vk_src, member)
        if not allows:
            continue
        for cls in classes:
            if cls == "VK":
                continue
            src = open(os.path.join(PKG, cls + ".hx"), encoding="utf-8").read()
            if "VK." + member not in src:
                continue
            private_sites += 1
            fq = "lime.graphics.vulkan." + cls
            if fq not in allows:
                problems.append(("%s.hx" % cls,
                                 "calls VK.%s but is missing @:allow(%s) on that member in VK.hx" % (member, fq)))

    existing = set("lime.graphics.vulkan." + c for c in classes) | {"lime.graphics.VulkanRenderContext"}
    for m in re.finditer(r"@:allow\(([^)]+)\)", vk_src):
        target = m.group(1).strip()
        if target.startswith("lime.graphics.vulkan.") and target not in existing:
            problems.append(("VK.hx", "stale @:allow target (no such class): %s" % target))

    # ---- 3: static member references resolve ---------------------------------
    scanned = list(haxe_files())
    for extra in EXTRA_ROOTS:
        for dirpath, _dirs, files in os.walk(extra):
            for f in files:
                if f.endswith(".hx"):
                    scanned.append(os.path.join(dirpath, f))

    for path in scanned:
        rel = os.path.relpath(path, ROOT)
        src = strip_haxe(open(path, encoding="utf-8", errors="replace").read())
        for holder in STATIC_HOLDERS:
            if holder == "VK":
                # avoid matching `VKStructureType.` when looking for `VK.`
                pattern = r"(?<![A-Za-z0-9_])VK\.(\w+)"
            else:
                pattern = r"(?<![A-Za-z0-9_])%s\.(\w+)" % holder
            for m in re.finditer(pattern, src):
                name = m.group(1)
                member_refs += 1
                if name not in declared[holder]:
                    line = src.count("\n", 0, m.start()) + 1
                    problems.append((rel, "line %d: %s.%s is not declared" % (line, holder, name)))

    instance_calls, field_reads = check_members_and_imports(PKG, classes, problems)
    context_sites = check_context_private_access(problems)
    static_sites = check_static_field_access(PKG, problems)
    static_members = check_duplicate_members(PKG, problems)
    _before = len(problems)
    int64_sites = check_int64_null(scanned, problems)
    int64_bad = len(problems) - _before

    print("vulkan classes scanned              : %d" % len(classes))
    print("private-member call sites checked   : %d" % private_sites)
    print("VK. / VKStructureType. refs checked : %d" % member_refs)
    for holder in STATIC_HOLDERS:
        print("  %-16s declared members           : %d" % (holder, len(declared[holder] or [])))
    print("instance calls with known receiver  : %d" % instance_calls)
    print("field reads on known receivers      : %d" % field_reads)
    print("out-of-package __windowHandle sites : %d" % context_sites)
    print("static functions scanned (field acc): %d violations" % static_sites)
    print("static members scanned (duplicates) : %d" % static_members)
    print("Int64 entries checked               : %d, null misuse violations: %d" % (int64_sites, int64_bad))

    if problems:
        print("\n!! %d problem(s):" % len(problems))
        for where, msg in problems:
            print("  %s\n      %s" % (where, msg))
        return 1
    print("\nOK: no inaccessible private members, no stale @:allow targets,")
    print("    no unknown static members, no unknown instance members, no missing imports.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
