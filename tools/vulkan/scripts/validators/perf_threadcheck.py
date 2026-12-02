#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""perf_threadcheck.py -- static verification for the 2026-10-17 threading batch.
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

# 1. Future.hx: pool default 4 + public setter
p = "src/lime/app/Future.hx"
t = read(p)
check("public static var maxThreads(default, set):Int = 4;" in t,
      p + ": maxThreads default = 4", p + ": maxThreads default not 4")
check("@:noCompletion public static inline function set_maxThreads" in t,
      p + ": maxThreads setter is public (runtime-configurable)",
      p + ": maxThreads setter still private")
check("private static inline function set_maxThreads" not in t,
      p + ": old private setter removed", p + ": duplicate private setter remains")

# 2/3/4. pool-decode pattern per file
for p, cls, fromfn in (
    ("src/lime/media/AudioBuffer.hx", "AudioBuffer", "AudioBuffer.fromFile(path)"),
    ("src/lime/graphics/Image.hx", "Image", "Image.fromFile(path)"),
    ("src/lime/text/Font.hx", "Font", "Font.fromFile(path)"),
):
    t = read(p)
    m = re.search(r"public static function loadFromFile\(path:String\):Future<%s>\s*\{(.*?)\n\t\}" % cls, t, re.S)
    check(m is not None, p + ": loadFromFile located", p + ": loadFromFile not found")
    if m is None:
        continue
    body = m.group(1)
    check("#if (lime_cffi && !macro)" in body,
          p + ": pool path guarded for native targets", p + ": missing lime_cffi guard")
    check("new Future(function():%s" % cls in body and ", true);" in body,
          p + ": local files decode on FutureWork pool", p + ": pool decode call missing")
    check(fromfn in body, p + ": decode uses " + fromfn, p + ": decode call unexpected")
    check('path.indexOf("http://") != 0' in body and 'path.indexOf("https://") != 0' in body,
          p + ": remote URLs fall through to HTTPRequest", p + ": remote-path check missing")
    check("new HTTPRequest<%s>()" % cls in body,
          p + ": HTTPRequest fallback retained", p + ": HTTPRequest fallback missing")
    b, q = body.count("{") - body.count("}"), body.count("(") - body.count(")")
    check(b == 0 and q == 0, p + ": loadFromFile braces/parens balanced (%d/%d)" % (b, q),
          p + ": loadFromFile braces/parens unbalanced (%d/%d)" % (b, q))

print("")
print("perf_threadcheck: %d failure(s)" % len(fails))
sys.exit(len(fails))
