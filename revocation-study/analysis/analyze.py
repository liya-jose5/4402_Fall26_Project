import json, pandas as pd

COLS = ['browser', 'version', 'os', 'run', 'case', 'phase', 'outcome', 'detail', 'seconds', 't0', 't1', 'shot']
res = pd.read_csv('results.csv', names=COLS).fillna('')
ocsp = [json.loads(l) for l in open('logs/ocsp.log') if l.startswith('{')]
crl = [json.loads(l) for l in open('logs/crl.log') if l.startswith('{')]

def seen(row):
    o = [e for e in ocsp if e['case'] == row.case and row.t0 - 1 <= e['t'] <= row.t1 + 1]
    c = [e for e in crl if e['query'] == 'c=' + row.case and row.t0 - 1 <= e['t'] <= row.t1 + 1]
    ua = ';'.join(sorted({e['ua'] for e in o + c}))[:80]
    return pd.Series({'ocsp_fetches': len(o), 'crl_fetches': len(c), 'fetch_ua': ua})

res = pd.concat([res, res.apply(seen, axis=1)], axis=1)

def label(r):
    if r.outcome == 'loaded':
        return 'ALLOWED (fetched)' if r.ocsp_fetches + r.crl_fetches else 'ALLOWED (no fetch)'
    if 'REVOKED' in str(r.detail):
        return 'BLOCKED: revoked'
    return 'BLOCKED: ' + str(r.detail)[:40]

res['label'] = res.apply(label, axis=1)
cold = res[res.phase == 'cold']
table = cold.pivot_table(index='case', columns='browser', values='label',
                         aggfunc=lambda s: ' / '.join(sorted(set(s))))
print(table.to_string())
res.to_csv('results_labelled.csv', index=False)
core = cold[cold['case'].str.startswith('K')].copy()
core['row'] = core['case'].str[1]
core['col'] = core['case'].str[2]
for (b, v), g in core.groupby(['browser', 'version']):
    print()
    print(b, v)
    print(g.pivot_table(index='row', columns='col', values='label', aggfunc='first').to_string())