"""Belqees Yemen College SVG palette for legacy style sheets."""
import re
from functools import lru_cache
HEX = re.compile(r'#([A-Fa-f0-9]{8}|[A-Fa-f0-9]{6}|[A-Fa-f0-9]{4}|[A-Fa-f0-9]{3})(?![\w-])')
BYC = '000d9a ffcd00 ffc21a 6e0008 ff6a00 00096b 101c46 455379 8395bf c8d4ee e4ecff f4f7ff ffffff fff5cd ffe9e8 000000'.split()
SPECIAL = dict.fromkeys('344f44 315c43 8f683c 805124 784c24 b58a54 99601d'.split(),'000d9a')
SPECIAL.update(dict.fromkeys('d9e9dc b9c2ad c6d2c3 edd7ae e6c895'.split(),'e4ecff'))
SPECIAL.update(dict.fromkeys('943f32 a34c35 8c512d 674620'.split(),'6e0008'))
SPECIAL.update({'243e34':'00096b','f6ecd8':'fff5cd','f0dfcf':'fff5cd','b48244':'ffcd00','fffaf0':'ffffff','fffcf6':'ffffff','fffdf8':'ffffff','fffdfa':'ffffff'})
@lru_cache(maxsize=2048)
def tone(code):
    if len(code)<5:code=''.join(c*2 for c in code)
    base,alpha=code[:6],code[6:]
    if base in BYC:return '#'+code
    r,g,b=bytes.fromhex(base)
    light=(r*3+g*6+b)/10
    if base in SPECIAL:value=SPECIAL[base]
    elif r>g*1.6 and r>b*1.6:value='6e0008' if light<158 else 'ffe9e8'
    elif light<58:value='101c46'
    elif light<100:value='000d9a'
    elif light<157:value='455379'
    elif light<185:value='8395bf'
    elif light<215:value='c8d4ee'
    elif light<233:value='e4ecff'
    elif light<249:value='f4f7ff'
    else:value='ffffff'
    return '#'+value+alpha
def palette(css):
    return HEX.sub(lambda m:tone(m[1].lower()),css)
BLOCK=re.compile(r'(<style\b[^>]*>)(.*?)(</style>)',re.I|re.S)
def theme_html(html):
    return BLOCK.sub(lambda m:m[1]+palette(m[2])+m[3],html)
