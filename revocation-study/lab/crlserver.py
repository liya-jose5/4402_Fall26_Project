#!/usr/bin/env python3
# CRL server with fault injection on port 8081.
import json, os, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

B = os.path.expanduser('~/revtest')

class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        path, _, query = self.path.partition('?')
        mode, name = path.strip('/').split('/')
        print(json.dumps({'t': time.time(), 'mode': mode, 'file': name, 'query': query,
                          'client': self.client_address[0],
                          'ua': self.headers.get('User-Agent', '')}), flush=True)
        fname = name.replace('.crl', '.stale.crl') if mode == 'stale' else name
        src = B + '/www/crl/' + fname
        body = open(src, 'rb').read() if os.path.exists(src) else b''
        code = 200
        if mode.startswith('slow'):
            time.sleep(int(mode[4:]))
        if mode == 'http404':
            code, body = 404, b''
        if mode == 'http500':
            code, body = 500, b''
        if mode == 'trunc':
            body = body[:len(body) // 2]
        if mode == 'garbage':
            body = b'this is not a CRL'
        self.send_response(code)
        self.send_header('Content-Type', 'application/pkix-crl')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

ThreadingHTTPServer(('0.0.0.0', 8081), H).serve_forever()