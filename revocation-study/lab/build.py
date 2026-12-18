#!/usr/bin/env python3
"""Issue test certificates for one or more runs and write all server configuration.

Usage
-----
    python3 build.py RUN_ID [RUN_ID ...]
"""
import csv
import glob
import json
import os
import subprocess
import sys

B = os.path.expanduser(os.environ.get('REVTEST_HOME', '~/revtest'))
CA = B + '/ca'
OCSP_PORT = {'ok': 8080, 'down': 8091, 'hole': 8090}
CRL_PORT = {'ok': 8081, 'down': 8091, 'hole': 8090}


def sh(cmd, ca_dir=None, check=True):
    """Run a shell command inside the CA folder.

    Parameters
    ----------
    cmd : str
        Command line to run.
    ca_dir : str, optional
        Name of the CA folder (root, intA or intB), exported as CA_DIR.
    check : bool, optional
        If True, stop the build when the command fails.

    Returns
    -------
    int
        The command's exit status.
    """
    env = dict(os.environ)
    if ca_dir:
        env['CA_DIR'] = CA + '/' + ca_dir
    res = subprocess.run(cmd, shell=True, cwd=CA, env=env, capture_output=True, text=True)
    if res.returncode != 0 and check:
        print(res.stderr)
        raise SystemExit('command failed: ' + cmd)
    return res.returncode


def load_cases():
    """Read every case file in the cases folder.

    Returns
    -------
    list of dict
        One dictionary per test certificate.
    """
    rows = []
    for path in sorted(glob.glob(B + '/cases/*.csv')):
        rows += list(csv.DictReader(open(path)))
    return rows


def make_config(rows):
    """Build the responder's behaviour table (cases.json).

    Parameters
    ----------
    rows : list of dict
        Cases from load_cases().

    Returns
    -------
    dict
        Maps a case id (and the case id plus -staple) to responder behaviour.
    """
    cfg = {'root': {'issuer': 'root', 'status': 'good', 'fault': 'none'},
           'rootB': {'issuer': 'root', 'status': 'revoked', 'fault': 'none'}}
    for r in rows:
        cfg[r['id']] = {'issuer': r['issuer'], 'status': r['leaf_ocsp'],
                        'fault': r['ocsp_fault'], 'delay': int(r['delay'])}
        if r['staple'] != 'none':
            cfg[r['id'] + '-staple'] = {
                'issuer': r['issuer'],
                'status': 'revoked' if r['staple'] == 'revoked' else 'good',
                'fault': 'stale' if r['staple'] == 'stale' else 'none', 'delay': 0}
    return cfg


def issue(run, r):
    """Issue one leaf certificate for one run, and revoke it if the case requires.

    Parameters
    ----------
    run : str
        Run identifier, used in the host name.
    r : dict
        One case row.
    """
    cid = r['id']
    host = cid.lower() + '-' + run + '.revtest.test'
    aia = '' if r['aia'] == 'none' else 'http://ocsp.revtest.test:%d/ocsp/%s' % (OCSP_PORT[r['aia']], cid)
    cdp = '' if r['cdp'] == 'none' else 'http://crl.revtest.test:%d/%s/%s.crl?c=%s' % (
        CRL_PORT[r['cdp']], r['crl_fault'], r['issuer'], cid)
    sh('./mkleaf.sh %s %s "%s" "%s" %s' % (host, r['issuer'], aia, cdp, r['must_staple']))
    if r['leaf_crl'] == 'revoked':
        sh('openssl ca -config openssl.cnf -revoke ../pki/%s/leaf.crt -crl_reason keyCompromise' % host,
           r['issuer'])


def make_crls():
    """Write DER CRLs (and a stale copy of each) for the root and both intermediates."""
    for n in ('root', 'intA', 'intB'):
        sh('openssl ca -config openssl.cnf -gencrl -out ../www/crl/%s.pem' % n, n)
        sh('openssl crl -in ../www/crl/%s.pem -outform DER -out ../www/crl/%s.crl' % (n, n))
        ok = sh('openssl ca -config openssl.cnf -gencrl -crl_lastupdate 20261001000000Z '
                '-crl_nextupdate 20261002000000Z -out ../www/crl/%s.stale.pem' % n, n, check=False)
        if ok == 0:
            sh('openssl crl -in ../www/crl/%s.stale.pem -outform DER -out ../www/crl/%s.stale.crl' % (n, n))


def write_nginx(run, rows):
    """Fetch the staples and write the nginx server blocks and host names for one run.

    Parameters
    ----------
    run : str
        Run identifier.
    rows : list of dict
        Cases from load_cases().
    """
    blocks, names = [], []
    for r in rows:
        cid = r['id']
        host = cid.lower() + '-' + run + '.revtest.test'
        stap = ''
        if r['staple'] != 'none':
            path = '%s/staples/%s-%s.der' % (B, run, cid)
            sh('openssl ocsp -issuer %s/ca.crt -cert ../pki/%s/leaf.crt '
               '-url http://127.0.0.1:8080/ocsp/%s-staple -noverify -no_nonce -respout %s' % (
                   r['issuer'], host, cid, path))
            stap = 'ssl_stapling on; ssl_stapling_file %s; ssl_stapling_verify off;' % path
        blocks.append('server { listen 443 ssl; server_name %s; ssl_certificate %s/pki/%s/chain.pem; '
                      'ssl_certificate_key %s/pki/%s/leaf.key; %s default_type text/html; '
                      'location = / { return 200 "<h1 id=ok>%s</h1>"; } }' % (host, B, host, B, host, stap, cid))
        names.append(host)
    open('%s/nginx/%s.conf' % (B, run), 'w').write(chr(10).join(blocks) + chr(10))
    open('%s/hosts/%s.names' % (B, run), 'w').write(chr(10).join(names) + chr(10))


def main(runs):
    """Build every requested run.

    Parameters
    ----------
    runs : list of str
        Run identifiers.
    """
    rows = load_cases()
    json.dump(make_config(rows), open(B + '/cases.json', 'w'), indent=1)
    for d in ('nginx', 'hosts', 'staples', 'www/crl'):
        os.makedirs(B + '/' + d, exist_ok=True)
    for run in runs:
        for r in rows:
            issue(run, r)
    make_crls()
    for run in runs:
        write_nginx(run, rows)
    print('built %d certificates per run for: %s' % (len(rows), ' '.join(runs)))


if __name__ == '__main__':
    main(sys.argv[1:])