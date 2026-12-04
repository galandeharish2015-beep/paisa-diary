# WSGI adapter (PythonAnywhere etc.). Reuses server.py handler logic unchanged.
import io, os, http
os.makedirs(os.path.dirname(os.environ.get('DB_PATH', 'app.db')) or '.', exist_ok=True)
import server

class _Hdr:
    def __init__(s, env): s.env = env
    def get(s, k, default=None):
        key = {'content-type': 'CONTENT_TYPE', 'content-length': 'CONTENT_LENGTH'}.get(k.lower()) or 'HTTP_' + k.upper().replace('-', '_')
        return s.env.get(key, default)

class _Req(server.H):
    def __init__(s, env):
        s.env = env; s.headers = _Hdr(env); s.rfile = env['wsgi.input']; s.wfile = io.BytesIO()
        s.path = env.get('PATH_INFO', '/'); s.command = env['REQUEST_METHOD']; s.request_version = 'HTTP/1.1'
        s.client_address = (env.get('REMOTE_ADDR', '0.0.0.0'), 0); s.status = 500; s.out = []; s._headers_buffer = []
    def send_response(s, code, message=None): s.status = code
    def send_header(s, k, v): s.out.append((k, v))
    def flush_headers(s): pass

def application(env, start):
    if env['REQUEST_METHOD'] not in ('GET', 'POST'):
        start('405 Method Not Allowed', [('Content-Length', '0')]); return [b'']
    r = _Req(env)
    try: (r.do_GET if r.command == 'GET' else r.do_POST)()
    except Exception:
        r.status = 500; r.out = [('Content-Type', 'text/plain')]; r.wfile = io.BytesIO(b'Server error')
    body = r.wfile.getvalue()
    hdrs = [h for h in r.out if h[0].lower() != 'content-length'] + [('Content-Length', str(len(body)))]
    start('%d %s' % (r.status, http.HTTPStatus(r.status).phrase), hdrs); return [body]
