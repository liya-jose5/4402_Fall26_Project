#!/usr/bin/env python3
# Fault-injecting OCSP responder on port 8080.
import base64, datetime as dt, json, os, time
from urllib.parse import unquote
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from cryptography import x509
from cryptography.x509 import ocsp
from cryptography.hazmat.primitives import hashes, serialization

B = os.path.expanduser('~/revtest')
DER = serialization.Encoding.DER

def load(name):
    cert = x509.load_pem_x509_certificate(open(B + '/ca/' + name + '/ca.crt', 'rb').read())
    key = serialization.load_pem_private_key(open(B + '/ca/' + name + '/ca.key', 'rb').read(), None)
    return cert, key

ISSUERS = {n: load(n) for n in ('root', 'intA', 'intB')}
ROGUE = serialization.load_pem_private_key(open(B + '/ca/rogue.key', 'rb').read(), None)
STATUS = {'good': ocsp.OCSPCertStatus.GOOD, 'revoked': ocsp.OCSPCertStatus.REVOKED,
          'unknown': ocsp.OCSPCertStatus.UNKNOWN}

class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # requests are logged explicitly below

    def _send(self, code, body=b''):
        self.send_response(code)
        self.send_header('Content-Type', 'application/ocsp-response')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve(self):
        parts = self.path.split('?')[0].strip('/').split('/')  # ocsp/<case>[/<base64 when GET>]
        if self.command == 'POST':
            der = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        else:
            b64 = unquote('/'.join(parts[2:]))
            b64 += '=' * (-len(b64) % 4)
            der = base64.b64decode(b64)
        case = parts[1]
        cases = json.load(open(B + '/cases.json'))
        cfg = cases.get(case, {'issuer': 'intA', 'status': 'good', 'fault': 'none', 'delay': 0})
        print(json.dumps({'t': time.time(), 'case': case, 'method': self.command,
                          'client': self.client_address[0], 'fault': cfg.get('fault'),
                          'ua': self.headers.get('User-Agent', '')}), flush=True)
        time.sleep(cfg.get('delay', 0))
        fault = cfg.get('fault', 'none')
        if fault == 'http500':
            return self._send(500)
        if fault == 'garbage':
            return self._send(200, b'this is not an OCSP response')
        if fault == 'trylater':
            resp = ocsp.OCSPResponseBuilder.build_unsuccessful(ocsp.OCSPResponseStatus.TRY_LATER)
            return self._send(200, resp.public_bytes(DER))
        req = ocsp.load_der_ocsp_request(der)
        cert, key = ISSUERS[cfg['issuer']]
        now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        this_up, next_up = now - dt.timedelta(minutes=1), now + dt.timedelta(days=4)
        if fault == 'stale':
            this_up, next_up = now - dt.timedelta(days=8), now - dt.timedelta(days=1)
        if fault == 'future':
            this_up, next_up = now + dt.timedelta(days=1), now + dt.timedelta(days=5)
        revoked = cfg['status'] == 'revoked'
        serial = req.serial_number + (1 if fault == 'wrongserial' else 0)
        builder = ocsp.OCSPResponseBuilder().add_response_by_hash(
            req.issuer_name_hash, req.issuer_key_hash, serial, req.hash_algorithm,
            STATUS[cfg['status']], this_up, next_up,
            now - dt.timedelta(hours=1) if revoked else None,
            x509.ReasonFlags.key_compromise if revoked else None)
        builder = builder.responder_id(ocsp.OCSPResponderEncoding.HASH, cert)
        signer = ROGUE if fault == 'wrongsigner' else key
        self._send(200, builder.sign(signer, hashes.SHA256()).public_bytes(DER))

    def do_GET(self):
        self._serve()

    def do_POST(self):
        self._serve()

ThreadingHTTPServer(('0.0.0.0', 8080), H).serve_forever()