# -*- coding: utf-8 -*-
import sys, re
path, kw = sys.argv[1], sys.argv[2].encode()
d = open(path,'rb').read()
print("file size", len(d), "hits:", d.count(kw))
for m in re.finditer(re.escape(kw), d):
    s = max(0, m.start()-120); e = min(len(d), m.end()+120)
    chunk = d[s:e]
    txt = ''.join(chr(c) if 32<=c<127 else '.' for c in chunk)
    print("@%d: %s" % (m.start(), txt))
    if d.count(kw) > 30: break
