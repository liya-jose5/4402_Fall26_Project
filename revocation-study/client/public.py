#!/usr/bin/env python3
"""Visit public test pages (revoked, valid, expired) and record the browser's reaction.

Usage
-----
    python public.py BROWSER

Reads public.txt (one URL per line, lines starting with # are ignored) and appends
to results/public-<machine>.csv. The browser profile is kept between runs (folder
public-profile-<browser>) so that background list updates stay in place.
"""
import csv
import os
import platform
import socket
import sys
import time

from selenium.common.exceptions import WebDriverException

from runner import B, ERR, make_driver


def check(drv, url):
    """Load one URL and classify the result.

    Parameters
    ----------
    drv : WebDriver
        Browser to use.
    url : str
        Page to load.

    Returns
    -------
    tuple
        (outcome, detail, seconds).
    """
    start = time.time()
    try:
        drv.get(url)
        hit = sorted(set(ERR.findall(drv.page_source)))
        outcome, detail = ('error_page', ' '.join(hit)) if hit else ('loaded', drv.title)
    except WebDriverException as e:
        found = sorted(set(ERR.findall(str(e))))
        outcome, detail = 'exception', ' '.join(found) or str(e)[:120]
    return outcome, detail.replace(chr(10), ' '), round(time.time() - start, 2)


def main(browser):
    """Check every URL in public.txt with one browser.

    Parameters
    ----------
    browser : str
        Browser name.
    """
    os.makedirs(B + '/results', exist_ok=True)
    drv, _ = make_driver(browser, profile='%s/public-profile-%s' % (B, browser), lab_root=False)
    ver = drv.capabilities.get('browserVersion', '')
    path = '%s/results/public-%s.csv' % (B, socket.gethostname())
    with open(path, 'a', newline='') as handle:
        out = csv.writer(handle)
        for line in open(B + '/public.txt'):
            url = line.strip()
            if url and not url.startswith('#'):
                out.writerow([browser, ver, platform.platform(), url, time.time()] + list(check(drv, url)))
                handle.flush()
    drv.quit()


if __name__ == '__main__':
    main(sys.argv[1])