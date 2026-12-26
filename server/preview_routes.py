"""Serve only the public, synthetic preview, independent of the session."""
import base64
from pathlib import Path

ASSETS = Path(__file__).parent / 'preview'
ROUTES = ('/preview', '/preview/', '/preview/download', '/preview/check')

def check_document(index):
    # Inline the test input so the sandbox never needs API or cookie access.
    doc = (ASSETS / 'interactions.html').read_text(encoding='utf8')
    actions = (ASSETS / 'actions.js').read_text(encoding='utf8')
    start = doc.index(' const response=await fetch(')
    end = doc.index(' modules=JSON.parse(',start)
    payload = base64.b64encode(index).decode('ascii')
    doc = (doc[:start] + ' const src=new TextDecoder().decode(Uint8Array.from(atob("' +
           payload + '"),c=>c.charCodeAt(0))),' + doc[end:])
    return doc.replace('<script src="./actions.js"></script>', '<script>'+actions+'</script>').replace(
        'href="../"', 'href="/preview"').encode()

def serve(handler):
    if handler.command != 'GET':
        return handler.send_error(405)
    data = (ASSETS / 'index.html').read_bytes()
    if handler.path == '/preview/check':
        data = check_document(data)
    handler.send_response(200)
    handler.send_header('Content-Type','text/html; charset=utf-8')
    if handler.path == '/preview/download':
        handler.send_header('Content-Disposition','attachment; filename="MADAR-360-Offline.html"')
    handler.send_header('Content-Length',str(len(data)))
    handler.send_header('Cache-Control','no-store')
    handler.send_header('X-Content-Type-Options','nosniff')
    handler.send_header('Referrer-Policy','no-referrer')
    handler.send_header('Strict-Transport-Security','max-age=86400')
    handler.send_header('Content-Security-Policy',
        "sandbox allow-scripts allow-forms allow-modals; default-src 'none'; "
        "frame-src about:; frame-ancestors 'none'; img-src data:; script-src 'unsafe-inline'; "
        "style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'")
    handler.end_headers()
    handler.wfile.write(data)
