import re
p='site/index.html'; s=open(p).read()
s = s.replace('<script src="/config.js"></script>', '')
s, n = re.subn(r'<link rel="preload"[^>]*chunks[^>]*/>', '', s, count=1)
i = s.find('<script>')
assert i > 0
s = s[:i] + '<script src="/config.js"></script>' + s[i:]
open(p,'w').write(s)
print('preload removed', n, re.findall(r'<script[^>]*>', s), 'chunks' in s)
