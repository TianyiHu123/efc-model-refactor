#!/usr/bin/env python
"""Configuration-driven, two-pass EFC ensemble coordinator."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import platform
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from elm.campaign import Campaign, load_campaign
from elm.config import load_case_config
from elm.io import _EXPECTED_UNITS, _day_index, _noleap_dates, _parse_time_reference, _validate_daily_grid
from elm.normalize import VERSION, apply, sha256, validate_raw
from elm.combined import DRIVERS, inspect_driver
from elm.combined_raw import validate as validate_combined_raw

ROOT = Path(__file__).resolve().parent


def producer_info() -> dict:
    import joblib
    import sklearn
    return {'git_head_at_run': subprocess.check_output(
                ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
            'python_executable': sys.executable,
            'python': platform.python_version(),
            'numpy': np.__version__, 'pandas': pd.__version__,
            'xarray': xr.__version__, 'scikit_learn': sklearn.__version__,
            'joblib': joblib.__version__}


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.partial.json')
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')
    os.replace(tmp, path)


def paths(attempt: Path, member: str) -> tuple[Path, Path]:
    return attempt / 'raw' / member / 'lignin.nc', attempt / 'normalized' / member / 'lignin.nc'


def identity(campaign: Campaign, member: str, attempt: Path | None = None) -> dict:
    if campaign.handoff is not None:
        h = campaign.handoff
        item = h.member(member)
        files = [run / f'{name}.nc' for run in (item.spinup, item.historical)
                 for name in DRIVERS]
        manifest = ROOT / 'model_artifacts/cumulative70_bootstrap500/manifest.json'
        bundle = manifest.parent / 'cumulative70_lignin_bootstrap500.joblib'
        model = next(x for x in json.loads(manifest.read_text())['bundles'] if x['outcome'] == 'Lignin')
        if bundle.stat().st_size != model['bytes']:
            raise ValueError('frozen lignin bundle size mismatch')
        source = {str(f): [f.stat().st_size, f.stat().st_mtime_ns] for f in files}
        code = {name: sha256(ROOT / name) for name in
                ('elm/combined.py', 'elm/combined_raw.py', 'elm/features.py',
                 'elm/build.py', 'elm/predict.py', 'run_efc.py', 'ensemble_efc.py')}
        return {'input_mode': 'two_segment', 'site': h.site,
                'member_id': member, 'sample_row': item.sample_row,
                'spinup_run_dir': str(item.spinup),
                'historical_run_dir': str(item.historical), 'source_files': source,
                'handoff_summary_sha256': h.summary_sha256,
                'site_handoff_sha256': h.site_sha256,
                'accepted_inventory_sha256': h.inventory_sha256,
                'config_sha256': h.contract['source_config_sha256'],
                'surface_sha256': h.contract['surface_sha256'],
                'neon_csv_sha256': h.contract['neon_csv_sha256'],
                'physical_windows': h.contract['source_windows'],
                'year_map': h.contract['model_meteorology_synthetic_year_map'],
                'phase_slices': h.contract['prediction_slices_zero_based_half_open'],
                'layers': h.contract['active_decomposition_layer_indices_zero_based'],
                'manifest_sha256': sha256(manifest),
                'bundle_sha256_accepted': model['sha256'],
                'bundle_stat': [bundle.stat().st_size, bundle.stat().st_mtime_ns],
                'implementation_sha256': code,
                'attempt': str(attempt.resolve()) if attempt is not None else None}
    run = campaign.run_dir(member)
    files = [run / f'{x}.nc' for x in ('H2OSOI', 'TSOI', 'NPP')]
    if not all(f.is_file() for f in files):
        raise FileNotFoundError(str([str(f) for f in files if not f.is_file()]))
    manifest = ROOT / 'model_artifacts/cumulative70_bootstrap500/manifest.json'
    bundle = manifest.parent / 'cumulative70_lignin_bootstrap500.joblib'
    return {'member_id': member, 'run_dir': str(run), 'source_files':
            {f.name: [f.stat().st_size, f.stat().st_mtime_ns] for f in files},
            'config_sha256': sha256(campaign.elm_config), 'manifest_sha256': sha256(manifest),
            'lignin_bundle': [bundle.stat().st_size, bundle.stat().st_mtime_ns],
            'outcomes': 'Lignin', 'period': [campaign.start, campaign.end], 'layers': campaign.layers}


def inventory(campaign: Campaign, attempt: Path, members: list[str]) -> None:
    if campaign.handoff is not None:
        rows = []
        for member in members:
            item = campaign.handoff.member(member)
            row = {'site': campaign.site, 'member_id': member,
                   'sample_row': item.sample_row, 'status': 'inputs_present'}
            try:
                for stage, run, window in (('spinup', item.spinup, 'spinup_predictor_slice'),
                                           ('historical', item.historical, 'historical')):
                    c = campaign.handoff.contract
                    start, end, hours = c['source_windows'][window]
                    full_start, full_end, _ = c['source_windows']['spinup_full' if stage == 'spinup' else 'historical']
                    axes = []
                    for name in DRIVERS:
                        axis, _, _ = inspect_driver(run / f'{name}.nc', name, start, end,
                                                    full_start, full_end, c['source_epochs'][stage],
                                                    np.asarray(c['levgrnd_m']), False)
                        if len(axis) != hours: raise ValueError('wrong hour count')
                        axes.append(axis)
                    if any(not np.array_equal(axes[0], a) for a in axes[1:]):
                        raise ValueError('driver time axes differ')
                row['coverage'] = '0205-01-01/0211-01-01 + 2018-01-01/2025-01-01'
            except Exception as exc:
                row['status'] = 'inputs_invalid'; row['error'] = str(exc)
            rows.append(row)
        write_json(attempt / 'source_inventory.json', rows)
        if any(x['status'] != 'inputs_present' for x in rows):
            raise ValueError('combined source preflight failed')
        return
    rows = []
    reference_depths = None
    source_year = load_case_config(campaign.elm_config).trans_startyear
    for member in members:
        raw, norm = paths(attempt, member)
        run = campaign.run_dir(member)
        row = {'member_id': member, 'source_run_dir': str(run),
               'source_configuration': str(campaign.elm_config), 'raw_product': str(raw),
               'normalized_product': str(norm), 'status': 'unprocessed',
               'coverage': ''}
        row['status'] = 'inputs_present' if all((run / f'{x}.nc').is_file()
                                                  for x in ('H2OSOI', 'TSOI', 'NPP')) else 'inputs_missing'
        if row['status'] == 'inputs_present':
            try:
                axes = []
                for name in ('H2OSOI', 'TSOI', 'NPP'):
                    with xr.open_dataset(run / f'{name}.nc', decode_times=False) as ds:
                        if ds[name].attrs.get('units') not in _EXPECTED_UNITS[name] or ds.time.attrs.get('calendar') not in ('noleap', '365_day'):
                            raise ValueError(f'{name}: units/calendar mismatch')
                        epoch, month, day, _ = _parse_time_reference(ds.time.attrs)
                        if (epoch, month, day) != (source_year, 1, 1):
                            raise ValueError(f'{name}: time origin differs from ELM config Jan 1')
                        values = np.asarray(ds.time.values, dtype=float)
                        day_index = _day_index(values)
                        _validate_daily_grid(day_index, steps_per_day_expected=24)
                        axes.append(values)
                        if name != 'NPP':
                            z = np.asarray(ds.levgrnd.values)
                            if ds.levgrnd.attrs.get('units') != 'm' or len(z) < campaign.layers or not np.all(np.diff(z) > 0):
                                raise ValueError(f'{name}: invalid levgrnd')
                            if reference_depths is None: reference_depths = z
                            if not np.array_equal(reference_depths, z): raise ValueError(f'{name}: depth mismatch')
                if not all(np.array_equal(axes[0], axis) for axis in axes[1:]):
                    raise ValueError('driver time coverage mismatch')
                dates = _noleap_dates(source_year, len(axes[0]) // 24)
                if len(dates) <= 365 or dates[365] > pd.Timestamp(campaign.start) or dates[-1] < pd.Timestamp(campaign.end):
                    raise ValueError('source does not cover prediction interval plus 365-day warmup')
                row['coverage'] = f'{dates[0].date()}/{dates[-1].date()}; 24 hourly samples/day; {len(axes[0])} samples'
            except Exception as exc:
                row['status'] = 'inputs_invalid'; row['error'] = str(exc)
        rows.append(row)
    write_json(attempt / 'source_inventory.json', rows)


def raw_one(campaign: Campaign, attempt: Path, member: str, jobs: int, mode: str = 'test') -> None:
    raw, _ = paths(attempt, member)
    record = raw.with_suffix('.json')
    ident = identity(campaign, member, attempt)
    if campaign.handoff is not None:
        source_member = campaign.handoff.member(member)
        validator = lambda p: validate_combined_raw(
            p, member, campaign.handoff.contract, source_member.sample_row,
            source_member.spinup, source_member.historical)
    else:
        validator = lambda p: validate_raw(p, member, campaign.start, campaign.end, campaign.layers)
    if raw.exists() and record.exists():
        old = json.loads(record.read_text())
        if old.get('identity') == ident and old.get('state') == 'completed':
            if validator(raw)['sha256'] == old.get('sha256'):
                return
        if campaign.handoff is not None:
            raise ValueError(f'{member}: existing raw/completion differs; use a fresh attempt')
    tmpdir = attempt / 'working' / member
    tmpdir.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(ROOT / 'run_efc.py'), '--site', campaign.site, '--case-name', member,
           '--member-id', member, '--config', str(campaign.elm_config),
           '--neon-csv-root', str(campaign.neon_csv_root),
           '--output-dir', str(tmpdir), '--mode', mode, '--stage', 'predict',
           '--outcomes', 'Lignin', '--active-layers', str(campaign.layers),
           '--prediction-start', campaign.start, '--prediction-end', campaign.end, '--no-features',
           '--no-csv', '--jobs', str(jobs)]
    if campaign.handoff is not None:
        cmd.extend(['--handoff-summary', str(campaign.handoff.summary_path)])
    else:
        cmd.extend(['--run-dir', str(campaign.run_dir(member))])
    try:
        with (tmpdir / 'engine.log').open('w') as log:
            subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)
        candidate = tmpdir / f'{member}_EFC_predictions.nc'
        details = validator(candidate)
        raw.parent.mkdir(parents=True, exist_ok=True)
        os.replace(candidate, raw)
        completion = {'state': 'completed', 'identity': ident,
                      'command': cmd, **details}
        if campaign.handoff is not None:
            completion['producer'] = producer_info()
        write_json(record, completion)
    except Exception as exc:
        write_json(record, {'state': 'failed', 'identity': ident, 'error': str(exc)})
        raise


def freeze(campaign: Campaign, attempt: Path, members: list[str]) -> None:
    if campaign.handoff is not None:
        raise ValueError('two-segment work package is raw only; joint reference requires later authorization')
    if members != campaign.ids:
        raise ValueError('production reference requires the complete declared population')
    out = attempt / 'shared_reference.json'
    if out.exists():
        raise FileExistsError(f'immutable reference already exists: {out}')
    low = np.full(campaign.layers, np.inf); high = np.full(campaign.layers, -np.inf)
    low_at = [None] * campaign.layers; high_at = [None] * campaign.layers
    inventory = {}; depths = None
    for member in members:
        raw, _ = paths(attempt, member)
        details = validate_raw(raw, member, campaign.start, campaign.end, campaign.layers)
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
        for j in range(campaign.layers):
            a, b = int(np.argmin(data[:, j])), int(np.argmax(data[:, j]))
            if data[a,j] < low[j]: low[j] = data[a,j]; low_at[j] = [member, dates[a]]
            if data[b,j] > high[j]: high[j] = data[b,j]; high_at[j] = [member, dates[b]]
    if np.any(high <= low): raise ValueError('undefined shared reference bounds')
    ref = {'reference_id': campaign.reference_id, 'version': VERSION,
           'site': campaign.site, 'members': members, 'raw_sha256': inventory,
           'start': campaign.start, 'end': campaign.end, 'calendar': 'noleap',
           'soil_layer': list(range(1, campaign.layers+1)), 'soil_node_depth_cm': depths.tolist(),
           'depth_units': 'cm', 'lower': low.tolist(), 'upper': high.tolist(),
           'lower_at': low_at, 'upper_at': high_at,
           'manifest_sha256': sha256(ROOT / 'model_artifacts/cumulative70_bootstrap500/manifest.json')}
    write_json(out, ref)


def normalized_one(campaign: Campaign, attempt: Path, member: str) -> None:
    if campaign.handoff is not None:
        raise ValueError('two-segment work package is raw only; normalization requires later authorization')
    refpath = attempt / 'shared_reference.json'
    ref = json.loads(refpath.read_text()); digest = sha256(refpath)
    if (ref['members'] != campaign.ids or ref['version'] != VERSION or
        ref['reference_id'] != campaign.reference_id or ref['site'] != campaign.site or
        ref['start'] != campaign.start or ref['end'] != campaign.end or
        len(ref['soil_layer']) != campaign.layers):
        raise ValueError('reference identity mismatch')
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


def result_index(campaign: Campaign, attempt: Path, members: list[str]) -> None:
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


def raw_index(campaign: Campaign, attempt: Path, members: list[str]) -> None:
    if campaign.handoff is None:
        raise ValueError('index-raw requires two-segment campaign')
    if members != campaign.ids:
        raise ValueError('index-raw requires the complete ordered population')
    rows = []
    for member in members:
        raw, _ = paths(attempt, member)
        row = {'site': campaign.site, 'member_id': member,
               'sample_row': campaign.handoff.member(member).sample_row,
               'raw': str(raw), 'state': 'incomplete'}
        try:
            record = json.loads(raw.with_suffix('.json').read_text())
            source_member = campaign.handoff.member(member)
            details = validate_combined_raw(raw, member, campaign.handoff.contract,
                                            row['sample_row'], source_member.spinup,
                                            source_member.historical)
            if (record.get('state') != 'completed' or
                record.get('identity') != identity(campaign, member, attempt) or
                record.get('sha256') != details['sha256']):
                raise ValueError('completion identity/checksum mismatch')
            row.update(state='completed', **details)
        except Exception as exc:
            row['state'] = 'failed'; row['error'] = str(exc)
        rows.append(row)
    write_json(attempt / 'raw_result_index.json', rows)
    complete = sum(r['state'] == 'completed' for r in rows)
    summary = {'site': campaign.site, 'input_mode': 'two_segment',
               'attempt': str(attempt), 'members_expected': len(members),
               'members_completed': complete, 'members_failed': len(members)-complete,
               'raw_schema': {'statistics': ['mean','median','sd','q025','q975'],
                              'days': campaign.handoff.contract['prediction_days'],
                              'layers': campaign.layers,
                              'calendar': 'noleap',
                              'prediction_calendar': [campaign.start,campaign.end],
                              'phase_slices': campaign.handoff.contract['prediction_slices_zero_based_half_open']},
               'handoff_summary_sha256': campaign.handoff.summary_sha256,
               'site_handoff_sha256': campaign.handoff.site_sha256,
               'accepted_inventory_sha256': campaign.handoff.inventory_sha256,
               'index_sha256': sha256(attempt / 'raw_result_index.json'),
               'raw_bytes': sum(r.get('bytes', 0) for r in rows)}
    valid = [r for r in rows if r['state'] == 'completed']
    if valid:
        first_record = json.loads((paths(attempt, valid[0]['member_id'])[0]
                                   .with_suffix('.json')).read_text())
        summary['producer'] = first_record.get('producer')
        summary['model'] = {
            'manifest_sha256': first_record['identity']['manifest_sha256'],
            'lignin_bundle_sha256': first_record['identity']['bundle_sha256_accepted']}
    for phase in ('spinup','historical'):
        for kind, fn in (('min', min), ('max', max)):
            if valid:
                row = fn(valid, key=lambda x: x[f'{phase}_{kind}'])
                summary[f'{phase}_{kind}'] = row[f'{phase}_{kind}']
                summary[f'{phase}_{kind}_at'] = [row['member_id'], *row[f'{phase}_{kind}_at']]
    write_json(attempt / 'raw_result_summary.json', summary)
    if complete != len(members):
        raise ValueError(f'{campaign.site}: {len(members)-complete} raw members invalid/incomplete')


def diagnostics(campaign: Campaign, attempt: Path) -> None:
    """Small saved-product summary; no T/W scalar files or RF inference."""
    import csv
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    ref = json.loads((attempt / 'shared_reference.json').read_text())
    if ref['members'] != campaign.ids or ref['reference_id'] != campaign.reference_id:
        raise ValueError('diagnostic reference differs from campaign')
    nlayer = len(ref['soil_layer'])
    out = attempt / 'diagnostics'; out.mkdir(exist_ok=True)
    with (out / 'layer_bounds.csv').open('w', newline='') as f:
        w = csv.writer(f); w.writerow(['soil_layer','depth_cm','lower','lower_member','lower_date',
                                      'upper','upper_member','upper_date'])
        for j in range(nlayer):
            w.writerow([ref['soil_layer'][j], ref['soil_node_depth_cm'][j], ref['lower'][j],
                        *ref['lower_at'][j], ref['upper'][j], *ref['upper_at'][j]])
    rows = []
    for member in campaign.ids:
        raw, norm = paths(attempt, member)
        with xr.open_dataset(raw) as ds: values = ds.lignin_mean.values
        with xr.open_dataset(norm) as ds: scalar = ds.lignin_mean_minmax.values
        for j in range(nlayer):
            member_range = float(np.ptp(values[:,j]))
            common_range = ref['upper'][j]-ref['lower'][j]
            rows.append([member, ref['soil_layer'][j], float(values[:,j].mean()), member_range,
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
        for member in campaign.diagnostic_members:
            raw,norm=paths(attempt,member)
            with xr.open_dataset(raw) as ds: values=ds.lignin_mean.values; dates=[str(d)[:10] for d in ds.time.values]
            with xr.open_dataset(norm) as ds: shared=ds.lignin_mean_minmax.values
            for layer in campaign.diagnostic_layers:
                j = layer - 1
                r=np.ptp(values[:,j]); local=(values[:,j]-values[:,j].min())/r if r>0 else np.full(len(dates),np.nan)
                for i in np.unique(np.linspace(0,len(dates)-1,min(7,len(dates)),dtype=int)):
                    w.writerow([member,layer,dates[i],shared[i,j],local[i]])
    fig, axes = plt.subplots(len(campaign.diagnostic_members), len(campaign.diagnostic_layers),
                             figsize=(5.5*len(campaign.diagnostic_layers), 2.4*len(campaign.diagnostic_members)),
                             sharex=True, sharey=True, squeeze=False)
    for row, member in enumerate(campaign.diagnostic_members):
        raw, norm = paths(attempt, member)
        with xr.open_dataset(raw) as ds:
            values = ds.lignin_mean.values
            dates = pd.DatetimeIndex(ds.time.values)
        with xr.open_dataset(norm) as ds: shared = ds.lignin_mean_minmax.values
        for col, layer in enumerate(campaign.diagnostic_layers):
            j = layer - 1
            ax = axes[row, col]; series = values[:, j]
            span = np.ptp(series)
            local = (series - series.min()) / span if span > 0 else np.full(len(series), np.nan)
            ax.plot(dates, shared[:, j], lw=.7, label='shared reference')
            ax.plot(dates, local, lw=.7, alpha=.7, label='member min–max')
            ax.set_title(f'{member}, layer {layer}')
            ax.set_ylim(-.03, 1.03)
            if row == 0 and col == 0: ax.legend(fontsize=8)
    for ax in axes[-1]: ax.set_xlabel('date')
    fig.tight_layout(); fig.savefig(out/'representative_modes.png', dpi=130); plt.close(fig)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument('command', choices=['inventory', 'raw', 'freeze', 'normalize', 'index', 'index-raw', 'diagnostics',
                                       'freeze-combined', 'normalize-combined', 'index-combined',
                                       'diagnostics-combined'])
    p.add_argument('--campaign', type=Path, required=True, help='campaign JSON; relative paths resolve beside it')
    p.add_argument('--attempt', type=Path, required=True)
    p.add_argument('--members', default='all', help='all or comma-separated original IDs, in execution order')
    p.add_argument('--member-index', type=int, default=None,
                   help='zero-based ordinal into the campaign inventory; exclusive with --members')
    p.add_argument('--jobs', type=int, default=1, help='Joblib bootstrap workers per raw member')
    p.add_argument('--mode', choices=('test', 'operational'), default='test',
                   help='engine execution label for raw jobs (default: test)')
    p.add_argument('--accepted-raw-summary', type=Path,
                   help='exact committed 06C3-B raw closeout summary (combined normalization only)')
    p.add_argument('--raw-index', type=Path,
                   help='accepted site raw_result_index.json (combined normalization only)')
    a = p.parse_args()
    if a.jobs < 1:
        p.error('--jobs must be positive')
    campaign = load_campaign(a.campaign)
    members = campaign.select(a.members, a.member_index)
    attempt = a.attempt.expanduser().resolve()
    if a.command in ('freeze-combined', 'normalize-combined', 'index-combined', 'diagnostics-combined'):
        if campaign.handoff is None or a.accepted_raw_summary is None or a.raw_index is None:
            p.error('combined normalization requires two-segment campaign, --accepted-raw-summary and --raw-index')
        from elm.accepted_raw import load_accepted_raw
        from elm.joint_normalization import (freeze_reference, load_reference, normalize_one,
                                             result_index as combined_index)
        population = load_accepted_raw(campaign, a.accepted_raw_summary, a.raw_index)
        if (attempt == ROOT or ROOT in attempt.parents or attempt == population.raw_attempt or
            population.raw_attempt in attempt.parents):
            p.error('combined normalization attempt must be outside repository and accepted raw attempt')
        if a.command in ('freeze-combined', 'index-combined', 'diagnostics-combined') and members != campaign.ids:
            p.error(f'{a.command} requires the complete ordered accepted population')
        if a.command == 'freeze-combined': freeze_reference(population, attempt)
        elif a.command == 'index-combined': combined_index(population, attempt)
        elif a.command == 'diagnostics-combined':
            from elm.joint_diagnostics import diagnose
            diagnose(population, attempt)
        else:
            reference_pair = load_reference(population, attempt)
            for m in members: normalize_one(population, attempt, m,
                                            reference_pair=reference_pair)
        return
    if a.command == 'inventory': inventory(campaign, attempt, members)
    elif a.command == 'raw':
        for m in members: raw_one(campaign, attempt, m, a.jobs, a.mode)
    elif a.command == 'freeze': freeze(campaign, attempt, members)
    elif a.command == 'index': result_index(campaign, attempt, members)
    elif a.command == 'index-raw': raw_index(campaign, attempt, members)
    elif a.command == 'diagnostics': diagnostics(campaign, attempt)
    else:
        for m in members:
            try:
                normalized_one(campaign, attempt, m)
            except Exception as exc:
                _, product = paths(attempt, m)
                write_json(product.with_suffix('.json'), {'state': 'failed', 'member_id': m,
                           'error': str(exc)})
                raise


if __name__ == '__main__': main()
