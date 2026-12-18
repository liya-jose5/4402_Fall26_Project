#!/usr/bin/env python3
"""Browser runner: visit every test certificate and record what the browser does.

Usage
-----
    python runner.py BROWSER RUN_ID [RUN_ID ...]

BROWSER is chrome, edge, firefox or safari. Set CASESET=latency to visit the
latency certificates instead of the core matrix. Set BROWSER_BIN and DRIVER_BIN
to test a specific browser build, REVTEST_HOME to change the data folder, and
ROOT_CERT to the path of the lab root certificate.
"""
import csv
import os
import platform
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By

B = os.path.expanduser(os.environ.get('REVTEST_HOME', '~/revtest'))
ROOT_CERT = os.path.expanduser(os.environ.get('ROOT_CERT', B + '/ca/root/ca.crt'))
ERR = re.compile('(NET::ERR_[A-Z_]+|ERR_[A-Z_]+|SEC_ERROR_[A-Z_]+|'
                 'MOZILLA_PKIX_ERROR_[A-Z_]+|SSL_ERROR_[A-Z_]+)')


def make_driver(browser, profile=None, lab_root=True):
    """Start a browser with a fresh or a persistent profile.

    Parameters
    ----------
    browser : str
        chrome, edge, firefox or safari.
    profile : str, optional
        Profile folder to keep between runs. A temporary folder is used if omitted.
    lab_root : bool, optional
        Import the lab root certificate into a Firefox profile on Linux.

    Returns
    -------
    tuple
        The WebDriver and the profile folder (delete it if it is temporary).
    """
    prof = profile or tempfile.mkdtemp(prefix='revprof-')
    os.makedirs(prof, exist_ok=True)
    binary = os.environ.get('BROWSER_BIN')
    driver = os.environ.get('DRIVER_BIN') or None
    if browser in ('chrome', 'edge'):
        opts = webdriver.ChromeOptions() if browser == 'chrome' else webdriver.EdgeOptions()
        opts.add_argument('--user-data-dir=' + prof)
        opts.add_argument('--no-first-run')
        if binary:
            opts.binary_location = binary
        if browser == 'chrome':
            drv = webdriver.Chrome(service=webdriver.ChromeService(executable_path=driver), options=opts)
        else:
            drv = webdriver.Edge(service=webdriver.EdgeService(executable_path=driver), options=opts)
    elif browser == 'firefox':
        opts = webdriver.FirefoxOptions()
        if binary:
            opts.binary_location = binary
        if sys.platform.startswith('linux'):
            if lab_root:
                subprocess.run(['certutil', '-N', '-d', 'sql:' + prof, '--empty-password'], check=True)
                subprocess.run(['certutil', '-A', '-d', 'sql:' + prof, '-n', 'revtest',
                                '-t', 'C,,', '-i', ROOT_CERT], check=True)
            opts.add_argument('-profile')
            opts.add_argument(prof)
        else:
            opts.set_preference('security.enterprise_roots.enabled', True)
        drv = webdriver.Firefox(service=webdriver.FirefoxService(executable_path=driver), options=opts)
    elif browser == 'safari':
        drv = webdriver.Safari()
    else:
        raise SystemExit('unknown browser: ' + browser)
    drv.set_page_load_timeout(120)
    return drv, prof


def handshake_ms(drv):
    """Read the TLS handshake time from the browser's Navigation Timing data.

    Parameters
    ----------
    drv : WebDriver
        Browser that has just loaded a page.

    Returns
    -------
    float or str
        Milliseconds, or an empty string if the browser reused a connection.
    """
    js = 'var n = performance.getEntriesByType("navigation")[0]; return [n.secureConnectionStart, n.connectEnd];'
    try:
        t = drv.execute_script(js)
        if t and t[0]:
            return round(t[1] - t[0], 1)
    except WebDriverException:
        pass
    return ''


def visit(drv, host):
    """Load https://host/ and classify the result.

    Parameters
    ----------
    drv : WebDriver
        Browser to use.
    host : str
        Host name of the test certificate.

    Returns
    -------
    tuple
        (outcome, detail, seconds, handshake_ms).
    """
    start = time.time()
    tls = ''
    try:
        drv.get('https://' + host + '/')
        try:
            drv.find_element(By.ID, 'ok')
            outcome, detail = 'loaded', ''
            tls = handshake_ms(drv)
        except WebDriverException:
            outcome = 'error_page'
            detail = ' '.join(sorted(set(ERR.findall(drv.page_source)))) or drv.title
    except WebDriverException as e:
        outcome = 'exception'
        detail = ' '.join(sorted(set(ERR.findall(str(e)))))
        if not detail:
            try:
                detail = ' '.join(sorted(set(ERR.findall(drv.page_source)))) or str(e)[:120]
            except WebDriverException:
                detail = str(e)[:120]
    return outcome, detail.replace(chr(10), ' '), round(time.time() - start, 2), tls


def run_one(browser, run, writer, handle):
    """Visit every case of the chosen set once cold and once warm.

    Parameters
    ----------
    browser : str
        Browser name.
    run : str
        Run identifier.
    writer : csv.writer
        Destination for the result rows.
    handle : file
        The open results file (flushed after every row).
    """
    rows = list(csv.DictReader(open('%s/cases/%s.csv' % (B, os.environ.get('CASESET', 'core')))))
    random.Random(run).shuffle(rows)
    os.makedirs(B + '/shots', exist_ok=True)
    for r in rows:
        host = r['id'].lower() + '-' + run + '.revtest.test'
        drv, prof = make_driver(browser)
        ver = drv.capabilities.get('browserVersion', '')
        for phase in ('cold', 'warm'):
            t0 = time.time()
            outcome, detail, secs, tls = visit(drv, host)
            t1 = time.time()
            shot = '%s/shots/%s-%s-%s-%s.png' % (B, browser, run, r['id'], phase)
            try:
                drv.save_screenshot(shot)
            except WebDriverException:
                shot = ''
            writer.writerow([browser, ver, platform.platform(), run, r['id'], phase, outcome,
                             detail, secs, t0, t1, shot, tls])
            handle.flush()
        drv.quit()
        shutil.rmtree(prof, ignore_errors=True)


def main(browser, runs):
    """Run the chosen case set for every run id.

    Parameters
    ----------
    browser : str
        Browser name.
    runs : list of str
        Run identifiers.
    """
    os.makedirs(B + '/results', exist_ok=True)
    handle = open('%s/results/results-%s.csv' % (B, socket.gethostname()), 'a', newline='')
    writer = csv.writer(handle)
    for run in runs:
        run_one(browser, run, writer, handle)
    handle.close()


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])