#!/usr/bin/env python3
"""Cache scenario: does a browser reuse a revoked OCSP status after the responder fails?

Run only on the lab server and only while no other test is running, because the
script changes the responder's behaviour for case KA0 (revoked, responder answers).

Usage
-----
    python cache_test.py BROWSER RUN_ID
"""
import csv
import json
import socket
import sys
import time

from runner import B, make_driver, visit


def set_fault(case, fault):
    """Change how the OCSP responder answers one case.

    Parameters
    ----------
    case : str
        Case id, for example KA0.
    fault : str
        none, http500, garbage, trylater, stale, wrongsigner, wrongserial or future.
    """
    path = B + '/cases.json'
    cfg = json.load(open(path))
    cfg[case]['fault'] = fault
    json.dump(cfg, open(path, 'w'), indent=1)


def main(browser, run):
    """Visit KA0 with a healthy responder, break the responder, then visit again.

    Parameters
    ----------
    browser : str
        Browser name.
    run : str
        Run identifier (use c1 or c2, which are reserved for this test).
    """
    host = 'ka0-' + run + '.revtest.test'
    path = '%s/results/cache-%s.csv' % (B, socket.gethostname())
    try:
        with open(path, 'a', newline='') as handle:
            out = csv.writer(handle)
            set_fault('KA0', 'none')
            drv, _ = make_driver(browser)
            ver = drv.capabilities.get('browserVersion', '')
            out.writerow([browser, ver, run, 'healthy_responder', time.time()] + list(visit(drv, host)))
            set_fault('KA0', 'http500')
            time.sleep(2)
            out.writerow([browser, ver, run, 'broken_same_session', time.time()] + list(visit(drv, host)))
            drv.quit()
            drv, _ = make_driver(browser)
            out.writerow([browser, ver, run, 'broken_new_session', time.time()] + list(visit(drv, host)))
            drv.quit()
    finally:
        set_fault('KA0', 'none')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])