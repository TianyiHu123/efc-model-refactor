#!/usr/bin/env python
"""ABBY PPE2 two-pass coordinator; workers receive explicit member IDs."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import xarray as xr

from elm.normalize import VERSION, apply, sha256, validate_raw

ROOT = Path(__file__).resolve().parent
SOURCE = Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc/ABBY')
RUNS = SOURCE / 'UQ/ABBY_ppe2_vertc_I20TRCNPRDCTCBC'
CONFIG = SOURCE / 'config/ABBY_ppe2_vertc.cfg'
OUTPUT = Path('/pscratch/sd/t/tianyihu/efc-prediction/ABBY/ABBY_ppe2_lignin_ensemble')
PYTHON = '/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python'
IDS = [f'g{i:05d}' for i in range(1, 1025)]
START, END, LAYERS = '2019-01-01', '2024-12-31', 10


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.partial.json')
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')
    os.replace(tmp, path)


def paths(attempt: Path, member: str) -> tuple[Path, Path]:
    return attempt / 'raw' / member / 'lignin.nc', attempt / 'normalized' / member / 'lignin.nc'


def identity(member: str) -> dict:
    run = RUNS / member
    files = [run / f'{x}.nc' for x in ('H2OSOI', 'TSOI', 'NPP')]
    if not all(f.is_file() for f in files):
        raise FileNotFoundError(str([str(f) for f in files if not f.is_file()]))
    manifest = ROOT / 'model_artifacts/cumulative70_bootstrap500/manifest.json'
    bundle = manifest.parent / 'cumulative70_lignin_bootstrap500.joblib'
    return {'member_id': member, 'run_dir': str(run), 'source_files':
            {f.name: [f.stat().st_size, f.stat().st_mtime_ns] for f in files},
            'config_sha256': sha256(CONFIG), 'manifest_sha256': sha256(manifest),
            'lignin_bundle': [bundle.stat().st_size, bundle.stat().st_mtime_ns],
            'outcomes': 'Lignin', 'period': [START, END], 'layers': LAYERS}


def inventory(attempt: Path, members: list[str]) -> None:
    rows = []
    reference_depths = None
    for member in members:
        raw, norm = paths(attempt, member)
        row = {'member_id': member, 'source_run_dir': str(RUNS / member),
               'source_configuration': str(CONFIG), 'raw_product': str(raw),
               'normalized_product': str(norm), 'status': 'unprocessed',
               'coverage': f'{START}/{END}'}
        row['status'] = 'inputs_present' if all((RUNS / member / f'{x}.nc').is_file()
                                                  for x in ('H2OSOI', 'TSOI', 'NPP')) else 'inputs_missing'
        if row['status'] == 'inputs_present':
            try:
                axes = []
                for name, units in (('H2OSOI', 'mm3/mm3'), ('TSOI', 'K'), ('NPP', 'gC/m^2/s')):
                    with xr.open_dataset(RUNS / member / f'{name}.nc', decode_times=False) as ds:
                        if ds[name].attrs.get('units') != units or ds.time.attrs.get('calendar') != 'noleap':
                            raise ValueError(f'{name}: units/calendar mismatch')
                        if ds.time.attrs.get('units', '').split('since ')[-1][:10] != '2018-01-01':
                            raise ValueError(f'{name}: unexpected time origin')
                        axes.append((len(ds.time), float(ds.time.values[0]), float(ds.time.values[-1])))
                        if name != 'NPP':
                            z = np.asarray(ds.levgrnd.values)
                            if ds.levgrnd.attrs.get('units') != 'm' or len(z) < LAYERS or not np.all(np.diff(z) > 0):
                                raise ValueError(f'{name}: invalid levgrnd')
                            if reference_depths is None: reference_depths = z
                            if not np.array_equal(reference_depths, z): raise ValueError(f'{name}: depth mismatch')
                if len(set(axes)) != 1 or axes[0] != (61320, 0.0, axes[0][2]) or abs(axes[0][2] - 2554.9583) > .001:
                    raise ValueError('driver time coverage mismatch')
                row['coverage'] = f'2018-01-01/2024-12-31; 24 hourly samples/day; {axes[0][0]} samples'
            except Exception as exc:
                row['status'] = 'inputs_invalid'; row['error'] = str(exc)
        rows.append(row)
    write_json(attempt / 'source_inventory.json', rows)


def raw_one(attempt: Path, member: str, jobs: int) -> None:
    raw, _ = paths(attempt, member)
    record = raw.with_suffix('.json')
    ident = identity(member)
    if raw.exists() and record.exists():
        old = json.loads(record.read_text())
        if old.get('identity') == ident and old.get('state') == 'completed':
            if validate_raw(raw, member, START, END, LAYERS)['sha256'] == old.get('sha256'):
                return
    tmpdir = attempt / 'working' / member
    tmpdir.mkdir(parents=True, exist_ok=True)
    cmd = [PYTHON, str(ROOT / 'run_efc.py'), '--site', 'ABBY', '--case-name', member,
           '--member-id', member, '--config', str(CONFIG), '--run-dir', str(RUNS / member),
           '--neon-csv-root', '/pscratch/sd/t/tianyihu/CTSM_Hu/neon_surffiles',
           '--output-dir', str(tmpdir), '--mode', 'operational', '--stage', 'predict',
           '--outcomes', 'Lignin', '--active-layers', str(LAYERS), '--no-features',
           '--no-csv', '--jobs', str(jobs)]
    try:
        with (tmpdir / 'engine.log').open('w') as log:
            subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)
        candidate = tmpdir / f'{member}_EFC_predictions.nc'
        details = validate_raw(candidate, member, START, END, LAYERS)
        raw.parent.mkdir(parents=True, exist_ok=True)
        os.replace(candidate, raw)
        write_json(record, {'state': 'completed', 'identity': ident, **details})
    except Exception as exc:
        write_json(record, {'state': 'failed', 'identity': ident, 'error': str(exc)})
        raise


def freeze(attempt: Path, members: list[str]) -> None:
    if members != IDS:
        raise ValueError('production reference requires the complete declared population')
    out = attempt / 'shared_reference.json'
    if out.exists():
        raise FileExistsError(f'immutable reference already exists: {out}')
    low = np.full(LAYERS, np.inf); high = np.full(LAYERS, -np.inf)
    low_at = [None] * LAYERS; high_at = [None] * LAYERS
    inventory = {}; depths = None
    for member in members:
        raw, _ = paths(attempt, member)
        details = validate_raw(raw, member, START, END, LAYERS)
        rec = json.loads(raw.with_suffix('.json').read_text())
        if rec.get('state') != 'completed' or rec.get('sha256') != details['sha256']:
            raise ValueError(f'{member}: raw result index mismatch')
        inventory[member] = details['sha256']
        with xr.open_dataset(raw) as ds:
            z = np.asarray(ds.soil_node_depth_cm.values)
            if depths is None: depths = z
            if not np.array_equal(depths, z): raise ValueError(f'{member}: depth mismatch')
            data = ds.lignin_mean.values
            dates = [str(x)[:10] for x in ds.time.values]
        for j in range(LAYERS):
            a, b = int(np.argmin(data[:, j])), int(np.argmax(data[:, j]))
            if data[a,j] < low[j]: low[j] = data[a,j]; low_at[j] = [member, dates[a]]
            if data[b,j] > high[j]: high[j] = data[b,j]; high_at[j] = [member, dates[b]]
    if np.any(high <= low): raise ValueError('undefined shared reference bounds')
    ref = {'reference_id': 'ABBY-ppe2-1024-2019-2024-lignin-v1', 'version': VERSION,
           'site': 'ABBY', 'members': members, 'raw_sha256': inventory,
           'start': START, 'end': END, 'calendar': 'noleap',
           'soil_layer': list(range(1, LAYERS+1)), 'soil_node_depth_cm': depths.tolist(),
           'depth_units': 'cm', 'lower': low.tolist(), 'upper': high.tolist(),
           'lower_at': low_at, 'upper_at': high_at,
           'manifest_sha256': sha256(ROOT / 'model_artifacts/cumulative70_bootstrap500/manifest.json')}
    write_json(out, ref)


def normalized_one(attempt: Path, member: str) -> None:
    refpath = attempt / 'shared_reference.json'
    ref = json.loads(refpath.read_text()); digest = sha256(refpath)
    if ref['members'] != IDS or ref['version'] != VERSION: raise ValueError('reference identity mismatch')
    raw, norm = paths(attempt, member)
    details = validate_raw(raw, member, ref['start'], ref['end'], len(ref['soil_layer']))
    if details['sha256'] != ref['raw_sha256'][member]: raise ValueError('raw file differs from frozen reference')
    if norm.exists():
        with xr.open_dataset(norm) as ds:
            with xr.open_dataset(raw) as source:
                values = source.lignin_mean.values
                expected = (values - np.asarray(ref['lower'])) / (np.asarray(ref['upper']) - np.asarray(ref['lower']))
            if (ds.attrs.get('raw_sha256') == details['sha256'] and
                ds.attrs.get('reference_sha256') == digest and
                ds.attrs.get('normalization_version') == VERSION and
                np.array_equal(ds.soil_layer.values, np.asarray(ref['soil_layer'])) and
                np.array_equal(ds.soil_node_depth_cm.values, np.asarray(ref['soil_node_depth_cm'])) and
                np.array_equal(ds.lignin_mean_minmax.values, expected)):
                write_json(norm.with_suffix('.json'), {'state': 'completed', 'member_id': member,
                           'raw_sha256': details['sha256'], 'reference_sha256': digest,
                           'normalized_sha256': sha256(norm)})
                return
    apply(raw, norm, member, 'shared-reference-minmax', ref, digest)
    write_json(norm.with_suffix('.json'), {'state': 'completed', 'member_id': member,
               'raw_sha256': details['sha256'], 'reference_sha256': digest,
               'normalized_sha256': sha256(norm)})


def result_index(attempt: Path, members: list[str]) -> None:
    rows = []
    for m in members:
        raw, norm = paths(attempt, m)
        record = raw.with_suffix('.json')
        row = {'member_id': m, 'raw': str(raw), 'normalized': str(norm),
               'raw_state': 'incomplete', 'normalized_state': 'incomplete'}
        if record.exists():
            state = json.loads(record.read_text()).get('state', 'incomplete')
            row['raw_state'] = state if state != 'completed' or raw.exists() else 'incomplete'
        if norm.exists() and norm.with_suffix('.json').exists():
            row['normalized_state'] = json.loads(norm.with_suffix('.json').read_text()).get('state', 'incomplete')
        rows.append(row)
    write_json(attempt / 'result_index.json', rows)


def diagnostics(attempt: Path) -> None:
    """Small saved-product summary; no T/W scalar files or RF inference."""
    import csv
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    ref = json.loads((attempt / 'shared_reference.json').read_text())
    out = attempt / 'diagnostics'; out.mkdir(exist_ok=True)
    with (out / 'layer_bounds.csv').open('w', newline='') as f:
        w = csv.writer(f); w.writerow(['soil_layer','depth_cm','lower','lower_member','lower_date',
                                      'upper','upper_member','upper_date'])
        for j in range(LAYERS):
            w.writerow([j+1, ref['soil_node_depth_cm'][j], ref['lower'][j],
                        *ref['lower_at'][j], ref['upper'][j], *ref['upper_at'][j]])
    rows = []
    for member in IDS:
        raw, norm = paths(attempt, member)
        with xr.open_dataset(raw) as ds: values = ds.lignin_mean.values
        with xr.open_dataset(norm) as ds: scalar = ds.lignin_mean_minmax.values
        for j in range(LAYERS):
            member_range = float(np.ptp(values[:,j]))
            common_range = ref['upper'][j]-ref['lower'][j]
            rows.append([member, j+1, float(values[:,j].mean()), member_range,
                         member_range/common_range, float(scalar[:,j].mean()),
                         float(scalar[:,j].min()), float(scalar[:,j].max())])
    with (out / 'member_layer_summary.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['member_id','soil_layer','raw_mean','raw_range',
                                    'member_range_over_common_range','scalar_mean','scalar_min','scalar_max'])
        w.writerows(rows)
    arr=np.asarray([r[2:] for r in rows], dtype=float)
    fig,axes=plt.subplots(1,3,figsize=(11,3))
    for ax, k, title in zip(axes,(0,1,2),('raw member mean','raw member range','member/common range')):
        ax.hist(arr[:,k],bins=40);ax.set_title(title)
    fig.tight_layout();fig.savefig(out/'summary.png',dpi=130);plt.close(fig)
    with (out/'representative_modes.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['member_id','soil_layer','date','shared_reference_minmax','member_minmax'])
        for member in ('g00001','g00512','g01024'):
            raw,norm=paths(attempt,member)
            with xr.open_dataset(raw) as ds: values=ds.lignin_mean.values; dates=[str(d)[:10] for d in ds.time.values]
            with xr.open_dataset(norm) as ds: shared=ds.lignin_mean_minmax.values
            for j in (0,4,9):
                r=np.ptp(values[:,j]); local=(values[:,j]-values[:,j].min())/r if r>0 else np.full(len(dates),np.nan)
                for i in range(0,len(dates),365):w.writerow([member,j+1,dates[i],shared[i,j],local[i]])
    fig, axes = plt.subplots(3, 2, figsize=(11, 7), sharex=True, sharey=True)
    for row, member in enumerate(('g00001', 'g00512', 'g01024')):
        raw, norm = paths(attempt, member)
        with xr.open_dataset(raw) as ds: values = ds.lignin_mean.values
        with xr.open_dataset(norm) as ds: shared = ds.lignin_mean_minmax.values
        for col, j in enumerate((0, 9)):
            ax = axes[row, col]; series = values[:, j]
            span = np.ptp(series)
            local = (series - series.min()) / span if span > 0 else np.full(len(series), np.nan)
            ax.plot(shared[:, j], lw=.7, label='shared reference')
            ax.plot(local, lw=.7, alpha=.7, label='member min–max')
            ax.set_title(f'{member}, layer {j+1}')
            ax.set_ylim(-.03, 1.03)
            if row == 0 and col == 0: ax.legend(fontsize=8)
    for ax in axes[-1]: ax.set_xlabel('day since 2019-01-01')
    fig.tight_layout(); fig.savefig(out/'representative_modes.png', dpi=130); plt.close(fig)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument('command', choices=['inventory', 'raw', 'freeze', 'normalize', 'index', 'diagnostics'])
    p.add_argument('--attempt', type=Path, required=True)
    p.add_argument('--members', default='all', help='all or comma-separated original IDs')
    p.add_argument('--jobs', type=int, default=1)
    a = p.parse_args()
    members = IDS if a.members == 'all' else a.members.split(',')
    if any(m not in IDS for m in members) or len(set(members)) != len(members):
        p.error('invalid or duplicate member ID')
    if a.command == 'inventory': inventory(a.attempt, members)
    elif a.command == 'raw':
        for m in members: raw_one(a.attempt, m, a.jobs)
    elif a.command == 'freeze': freeze(a.attempt, members)
    elif a.command == 'index': result_index(a.attempt, members)
    elif a.command == 'diagnostics': diagnostics(a.attempt)
    else:
        for m in members:
            try:
                normalized_one(a.attempt, m)
            except Exception as exc:
                _, product = paths(a.attempt, m)
                write_json(product.with_suffix('.json'), {'state': 'failed', 'member_id': m,
                           'error': str(exc)})
                raise


if __name__ == '__main__': main()
