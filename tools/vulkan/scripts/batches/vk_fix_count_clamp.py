"""Fix the count-clamping code that batch 17 already spliced into ExternalInterface.cpp.

When two arrays in one command share a length (vkGetCalibratedTimestampsKHR passes
`timestampCount` three times, `vkCmdBindTransformFeedbackBuffersEXT` passes
`bindingCount` twice), the old generator declared the same clamped local once per
array -> `uint32_t xClamped` redefined, which does not compile.

Old shape (per array):
    uint32_t XClamped = (uint32_t)(packedV.size () / N);
    if ((uint32_t)XIn < XClamped) XClamped = (uint32_t)XIn;

New shape (first array declares, every later one only tightens):
    uint32_t XClamped = (uint32_t)XIn;
    if (XClamped > (packedV.size () / N)) XClamped = (uint32_t)(packedV.size () / N);

The `seen` set is reset at every neko / HashLink signature so the two dialect copies
of a function never share it (each half declares its own locals).
"""

import io
import re
import sys

CPP = sys.argv[1] if len(sys.argv) > 1 else r"D:\Lime-8.4.0-preview\project\src\ExternalInterface.cpp"

BODY_START = re.compile(r"\t(?:bool|value|void|int|double|hl_varray\*) lime_vk_\w+ \(|"
                        r"\tHL_PRIM .*HL_NAME\(hl_vk_\w+\) \(")
DECL = re.compile(r"^(\t*)uint32_t (\w+Clamped) = \(uint32_t\)\(packed(\w+)\.size \(\) / (\d+)\);\s*$")
TIGHTEN = re.compile(r"^\t*if \(\(uint32_t\)(\w+)In < \1Clamped\) \1Clamped = \(uint32_t\)\1In;\s*$")


def main():
    with io.open(CPP, encoding="utf-8") as f:
        text = f.read()
    assert text.startswith("\ufeff"), "BOM missing - refusing to rewrite"
    lines = text.split("\n")

    out = []
    seen = {}
    i = 0
    changed = 0
    while i < len(lines):
        line = lines[i]
        if BODY_START.match(line):
            seen = {}
            out.append(line)
            i += 1
            continue

        m = DECL.match(line)
        if m and i + 1 < len(lines):
            t = TIGHTEN.match(lines[i + 1])
            if t and t.group(1) == m.group(2)[:-len("Clamped")]:
                indent, local, var, slots = m.group(1), m.group(2), m.group(3), m.group(4)
                size_expr = "packed%s.size () / %s" % (var, slots)
                if local in seen:
                    # later array: keep only the tightening
                    out.append("%sif (%s > (%s)) %s = (uint32_t)(%s);"
                               % (indent, local, size_expr, local, size_expr))
                else:
                    seen[local] = True
                    out.append("%suint32_t %s = (uint32_t)%sIn;" % (indent, local, t.group(1)))
                    out.append("%sif (%s > (%s)) %s = (uint32_t)(%s);"
                               % (indent, local, size_expr, local, size_expr))
                changed += 1
                i += 2
                continue

        out.append(line)
        i += 1

    io.open(CPP, "w", encoding="utf-8", newline="").write("\n".join(out))
    print("rewrote %d count block(s) in %s" % (changed, CPP))


if __name__ == "__main__":
    main()
