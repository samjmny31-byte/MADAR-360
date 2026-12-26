"""Madar warm gold palette for legacy style sheets."""
import re
from functools import lru_cache
HEX = re.compile(r'#([A-Fa-f0-9]{8}|[A-Fa-f0-9]{6}|[A-Fa-f0-9]{4}|[A-Fa-f0-9]{3})(?![\w-])')
BYC = '805124 efc77c e6b960 882f23 b96421 513112 382f25 695640 aa8d67 dfcaa6 f5e7cc fbf6ec ffffff fff1ce ffeae4 000000'.split()
SPECIAL = dict.fromkeys('344f44 315c43 8f683c 805124 784c24 b58a54 99601d'.split(),'805124')
SPECIAL.update(dict.fromkeys('d9e9dc b9c2ad c6d2c3 edd7ae e6c895'.split(),'f5e7cc'))
SPECIAL.update(dict.fromkeys('943f32 a34c35 8c512d 674620'.split(),'882f23'))
SPECIAL.update({'243e34':'513112','f6ecd8':'fff1ce','f0dfcf':'fff1ce','b48244':'efc77c','fffaf0':'ffffff','fffcf6':'ffffff','fffdf8':'ffffff','fffdfa':'ffffff'})
@lru_cache(maxsize=2048)
def tone(code):
    if len(code)<5:code=''.join(c*2 for c in code)
    base,alpha=code[:6],code[6:]
    if base in BYC or base in ('8f683c','fffaf0','e6c895','eae4d8','fffcf6','edd7ae','f4efe5'):return '#'+code
    r,g,b=bytes.fromhex(base)
    light=(r*3+g*6+b)/10
    if base in SPECIAL:value=SPECIAL[base]
    elif r>g*1.6 and r>b*1.6:value='882f23' if light<158 else 'ffeae4'
    elif light<58:value='382f25'
    elif light<100:value='805124'
    elif light<157:value='695640'
    elif light<185:value='aa8d67'
    elif light<215:value='dfcaa6'
    elif light<233:value='f5e7cc'
    elif light<249:value='fbf6ec'
    else:value='ffffff'
    return '#'+value+alpha
def palette(css):
    return HEX.sub(lambda m:tone(m[1].lower()),css)
BLOCK=re.compile(r'(<style\b[^>]*>)(.*?)(</style>)',re.I|re.S)
def theme_html(html):
    return BLOCK.sub(lambda m:m[1]+palette(m[2])+m[3],html)
