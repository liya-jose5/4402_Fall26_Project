#!/usr/bin/env python3
"""Make the report figures from results_labelled.csv (output of analyze.py).

Usage
-----
    python plots.py [RESULTS_LABELLED_CSV] [OUTPUT_DIR]

Defaults: data/processed/results_labelled.csv and figures/. Works for Kali and
macOS rows together: every browser, version and operating system found in the
file gets its own panel or column, so re-run it after the macOS data is added.

Figures written
---------------
    core_matrix.png     one 4x4 grid per browser/version/OS (Allowed or Blocked per core case)
    extended_cases.png  extended cases (R, O, U) per browser/version/OS
    latency.png         median page-load time per latency case, with min-max range
    handshake.png       median TLS handshake time per latency case (log scale)
    outcomes_by_run.png number of blocked visits per run (shows run-to-run consistency)
"""
import os
import sys

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

SRC = sys.argv[1] if len(sys.argv) > 1 else 'data/processed/results_labelled.csv'
OUT = sys.argv[2] if len(sys.argv) > 2 else 'figures'
os.makedirs(OUT, exist_ok=True)

BLUE, ORANGE, GRAY = '#257de0', '#f47230', '#d9d9d9'   # blocked, allowed, mixed
INK, MUTED = '#191919', '#666666'
LATENCY_CASES = ['KN0', 'KS1', 'KL0', 'KL1', 'KL2', 'KL3', 'KT0']
LATENCY_NAMES = {'KN0': 'no info', 'KS1': 'staple', 'KL0': 'OCSP\ninstant', 'KL1': 'OCSP\n1 s',
                 'KL2': 'OCSP\n3 s', 'KL3': 'OCSP\n6 s', 'KT0': 'OCSP\nnever'}
SERIES = ['#257de0', '#f47230', '#00b894', '#6a4ce2']   # fixed colour order for series


def load():
    df = pd.read_csv(SRC).fillna('')
    df['os_short'] = np.where(df['os'].str.contains('mac|darwin', case=False), 'macOS', 'Linux')
    df['config'] = df['browser'].str.capitalize() + ' ' + df['version'].str.split('.').str[0] + ' / ' + df['os_short']
    df['blocked'] = df['label'].str.startswith('BLOCKED')
    for c in ('seconds', 'tls_ms'):
        df[c] = pd.to_numeric(df[c], errors='coerce')
    return df


def style(ax):
    for s in ('top', 'right', 'left'):
        ax.spines[s].set_visible(False)
    ax.spines['bottom'].set_color('#bbbbbb')
    ax.tick_params(length=0, colors=MUTED)
    ax.grid(axis='y', color='#e6e6e6', lw=0.8, zorder=0)
    ax.set_axisbelow(True)


def cell_state(g):
    """Return (text, colour) for a group of visits of one case."""
    if g.blocked.all():
        txt, col = 'Blocked', BLUE
    elif (~g.blocked).all():
        txt, col = 'Allowed', ORANGE
    else:
        return 'Mixed', GRAY
    if (g['ocsp_fetches'] > 0).any() or (g['crl_fetches'] > 0).any():
        txt += '*'
    return txt, col


def grid_panel(ax, cases, rows, cols, data, title):
    ax.set_xlim(0, len(cols))
    ax.set_ylim(len(rows), 0)
    for i, r in enumerate(rows):
        for j, c in enumerate(cols):
            case = 'K%s%s' % (r, c)
            g = data[data['case'] == case]
            if g.empty:
                continue
            txt, col = cell_state(g)
            ax.add_patch(plt.Rectangle((j + 0.03, i + 0.03), 0.94, 0.94, color=col, zorder=2))
            ax.text(j + 0.5, i + 0.4, case, ha='center', va='center', fontsize=8, color='white', weight='bold')
            ax.text(j + 0.5, i + 0.68, txt, ha='center', va='center', fontsize=8, color='white')
    ax.set_xticks(np.arange(len(cols)) + 0.5)
    ax.set_xticklabels(['0 no staple', '1 staple', '2 staple +\nMust-Staple', '3 Must-Staple,\nno staple'], fontsize=7.5)
    ax.set_yticks(np.arange(len(rows)) + 0.5)
    ax.set_yticklabels(['A responder\nsays revoked', 'B responder\nrefused', 'C no responder\nnamed', 'G control\n(not revoked)'], fontsize=7.5)
    ax.xaxis.tick_top()
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title(title, fontsize=9.5, color=INK, pad=34, loc='left')


def plot_core(df):
    core = df[df['case'].str.match('^K[ABCG][0-3]$') & (df['phase'] == 'cold')]
    configs = sorted(core['config'].unique())
    if not configs:
        return
    n = len(configs)
    ncol = 2 if n > 1 else 1
    nrow = int(np.ceil(n / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(5.6 * ncol, 3.9 * nrow), squeeze=False)
    for k, ax in enumerate(axes.flat):
        if k >= n:
            ax.axis('off')
            continue
        d = core[core['config'] == configs[k]]
        runs = d['run'].nunique()
        grid_panel(ax, None, ['A', 'B', 'C', 'G'], ['0', '1', '2', '3'], d, '%s  (%d runs)' % (configs[k], runs))
    fig.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=BLUE), plt.Rectangle((0, 0), 1, 1, color=ORANGE),
                        plt.Rectangle((0, 0), 1, 1, color=GRAY)],
               labels=['Blocked', 'Allowed', 'Runs disagree'], loc='lower center', ncol=3, frameon=False, fontsize=8, bbox_to_anchor=(0.5, 0.025))
    fig.text(0.5, 0.012, '* the browser asked the OCSP responder during the visit', ha='center', fontsize=7.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(OUT + '/core_matrix.png', dpi=200, facecolor='white')
    plt.close(fig)


def plot_extended(df):
    ext = df[df['case'].str.match('^[ROU][0-9][0-9]$') & (df['phase'] == 'cold')]
    configs = sorted(ext['config'].unique())
    if not configs:
        return
    cases = sorted(ext['case'].unique())
    fig, ax = plt.subplots(figsize=(1.6 * len(configs) + 2.4, 0.3 * len(cases) + 1.4))
    ax.set_xlim(0, len(configs))
    ax.set_ylim(len(cases), 0)
    for i, c in enumerate(cases):
        for j, cfg in enumerate(configs):
            g = ext[(ext['case'] == c) & (ext['config'] == cfg)]
            if g.empty:
                continue
            txt, col = cell_state(g)
            ax.add_patch(plt.Rectangle((j + 0.03, i + 0.04), 0.94, 0.92, color=col, zorder=2))
            ax.text(j + 0.5, i + 0.52, txt, ha='center', va='center', fontsize=7.5, color='white')
    ax.set_xticks(np.arange(len(configs)) + 0.5)
    ax.set_xticklabels(configs, fontsize=8)
    ax.set_yticks(np.arange(len(cases)) + 0.5)
    ax.set_yticklabels(cases, fontsize=8)
    ax.xaxis.tick_top()
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.text(0.01, 0.005, '* the browser asked the OCSP responder.  R = CRL cases, O = OCSP answer cases, U = servers unavailable.',
             fontsize=7, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(OUT + '/extended_cases.png', dpi=200, facecolor='white')
    plt.close(fig)


def latency_stats(df, col):
    lat = df[df['case'].isin(LATENCY_CASES) & (df['phase'] == 'cold')]
    lat = lat[lat['case'].isin(LATENCY_CASES)]
    # only configurations that have the full latency set (older runs only have KG0 and KG1)
    have = lat.groupby('config')['case'].nunique()
    lat = lat[lat['config'].isin(have[have >= 5].index)]
    return lat.groupby(['config', 'case'])[col].agg(['median', 'min', 'max']).reset_index()


def plot_latency(df, col, fname, ylabel, log=False):
    st = latency_stats(df, col)
    if st.empty:
        return
    configs = sorted(st['config'].unique())
    fig, ax = plt.subplots(figsize=(8.6, 4.2))
    w = 0.8 / len(configs)
    x = np.arange(len(LATENCY_CASES))
    for k, cfg in enumerate(configs):
        s = st[st['config'] == cfg].set_index('case').reindex(LATENCY_CASES)
        pos = x + (k - (len(configs) - 1) / 2) * w
        med = s['median'].values
        ax.bar(pos, med, w - 0.03, color=SERIES[k % 4], label=cfg, zorder=3)
        ax.errorbar(pos, med, yerr=[med - s['min'].values, s['max'].values - med], fmt='none', ecolor='#555555',
                    elinewidth=0.9, capsize=2, zorder=4)
    ax.set_xticks(x)
    ax.set_xticklabels([LATENCY_NAMES[c] for c in LATENCY_CASES], fontsize=8)
    ax.set_ylabel(ylabel, fontsize=9, color=MUTED)
    if log:
        ax.set_yscale('log')
    style(ax)
    ax.legend(frameon=False, fontsize=8, loc='upper left')
    fig.text(0.01, 0.005, 'Bars: median of cold visits. Whiskers: min to max across runs.', fontsize=7, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(OUT + '/' + fname, dpi=200, facecolor='white')
    plt.close(fig)


def plot_runs(df):
    core = df[df['case'].str.match('^K[ABCG][0-3]$') & (df['phase'] == 'cold')]
    s = core.groupby(['config', 'run'])['blocked'].sum().reset_index()
    configs = sorted(s['config'].unique())
    fig, ax = plt.subplots(figsize=(8.6, 3.6))
    pos = 0
    ticks, labels = [], []
    for k, cfg in enumerate(configs):
        d = s[s['config'] == cfg].sort_values('run')
        xs = np.arange(len(d)) + pos
        ax.bar(xs, d['blocked'], 0.7, color=SERIES[k % 4], label=cfg, zorder=3)
        ticks += list(xs)
        labels += list(d['run'])
        pos += len(d) + 1
    ax.set_xticks(ticks)
    ax.set_xticklabels(labels, fontsize=7.5)
    ax.set_ylim(0, 16)
    ax.set_ylabel('Blocked cases (of 16)', fontsize=9, color=MUTED)
    style(ax)
    ax.legend(frameon=False, fontsize=8, ncol=2, loc='upper right')
    fig.tight_layout()
    fig.savefig(OUT + '/outcomes_by_run.png', dpi=200, facecolor='white')
    plt.close(fig)


def main():
    df = load()
    plot_core(df)
    plot_extended(df)
    plot_latency(df, 'seconds', 'latency.png', 'Page-load time, cold visit (s)')
    plot_latency(df, 'tls_ms', 'handshake.png', 'TLS handshake time (ms, log scale)', log=True)
    plot_runs(df)
    print('figures written to', OUT)


if __name__ == '__main__':
    main()
