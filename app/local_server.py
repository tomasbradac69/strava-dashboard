"""Loopback-only viewer; exposes final HTML and optimized images, never source ZIP."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
import webbrowser


def make_server(root):
    root = Path(root).resolve()
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,directory=str(root),**kwargs)

        def send_head(self):
            if self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}':
                self.send_error(403,'Only the local viewer origin is allowed'); return None
            requested = unquote(urlsplit(self.path).path)
            if requested in ('/','/Sportovni-prehled.html'):
                self.path = '/Sportovni-prehled.html'
            else:
                target = (root / requested.lstrip('/')).resolve()
                if (not requested.startswith('/assets/') or not target.is_relative_to(root/'assets')
                    or target.suffix.lower() not in ('.jpg','.jpeg','.png','.webp') or not target.is_file()):
                    self.send_error(404,'File not available'); return None
            return super().send_head()

        def end_headers(self):
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','strict-origin-when-cross-origin')
            self.send_header('Cache-Control','no-cache')
            super().end_headers()

        def log_message(self,*args):
            pass

    return ThreadingHTTPServer(('127.0.0.1',0),Handler)


def main():
    root=Path(__file__).resolve().parent.parent
    if not (root/'Sportovni-prehled.html').exists():
        raise SystemExit('Chybi Sportovni-prehled.html')
    server=make_server(root)
    url=f'http://127.0.0.1:{server.server_port}/'
    print('Sportovni prehled - pouze na tomto pocitaci.',flush=True)
    print(url,flush=True)
    print('Toto okno ponechte otevrene. Ukonceni: Ctrl+C nebo zavreni okna.',flush=True)
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__=='__main__':
    main()
