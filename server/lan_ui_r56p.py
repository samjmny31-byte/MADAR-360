import html
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def page(address,port,policy):
    source=(ROOT/'lan56p.html').read_text(encoding='utf-8')
    return source.replace('@@ADDRESS@@',html.escape(address)).replace('@@PORT@@',str(port)).replace('@@MODE@@','LAN مقيدة — تشغيل تجريبي' if policy else 'محلي فقط').replace('@@PEERS@@',html.escape('، '.join(policy.clients) if policy else '127.0.0.1')).replace('@@COUNT@@',str(len(policy.clients) if policy else 1)).replace('@@NOTE@@','حالة من الخادم — إعداد الشبكة محلي فقط').encode()
