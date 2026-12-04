"""Real 06C2 ABBY combined versus independent segment inference regression.

Run on a compute node.  Numerical comparison tolerance is 1e-12 absolute;
the same arrays, feature equations and trained RF models should normally be
bitwise identical on their overlapping prediction dates.
"""
from __future__ import annotations

import argparse
import json
import resource
import time
from pathlib import Path

import numpy as np
import xarray as xr

from elm.build import build_feature_table
from elm.campaign import load_campaign
from elm.config import load_case_config
from elm.io import DailyCase
from elm.predict import SUMMARY_STATS, predict_case
from elm.surface import load_soil_properties
from elm.combined import read_combined

MODEL = Path(__file__).resolve().parents[1] / 'model_artifacts/cumulative70_bootstrap500'
TOL = 1e-12
FEATURES = ('SM_theta_res_Y_esm', 'A_Y_T', 'c/n', 'SM_tau_Y_esm', 'soil c (%)')


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument('--campaign', type=Path, required=True)
    p.add_argument('--attempt', type=Path, required=True)
    p.add_argument('--member-id', default='g00001')
    p.add_argument('--jobs', type=int, default=2)
    a = p.parse_args()
    campaign = load_campaign(a.campaign)
    if campaign.site != 'ABBY' or campaign.handoff is None:
        raise ValueError('ABBY two-segment campaign required')
    member = campaign.handoff.member(a.member_id)
    raw = a.attempt/'raw'/a.member_id/'lignin.nc'
    if not raw.is_file():
        raise FileNotFoundError(raw)
    t0 = time.perf_counter()
    daily = read_combined(member, campaign.handoff.contract)
    cfg = load_case_config(campaign.elm_config)
    soil = load_soil_properties(cfg.surffile,
                                campaign.handoff.contract['neon_csv'], cfg.site,
                                daily.depths_cm)
    def table(case):
        return build_feature_table(cfg, case, soil).query('soil_layer <= 10').copy()
    combined = table(daily)
    split = 2190
    spin_case = DailyCase(daily.dates[:split], daily.sm[:split], daily.st[:split],
                          daily.npp[:split], daily.depths_cm)
    hist_case = DailyCase(daily.dates[split:], daily.sm[split:], daily.st[split:],
                          daily.npp[split:], daily.depths_cm)
    spin = table(spin_case)
    hist = table(hist_case)
    report = {'member_id': a.member_id, 'tolerance_absolute': TOL,
              'input_days': len(daily.dates), 'combined_prediction_days': len(combined)//10,
              'spinup_prediction_days': len(spin)//10,
              'historical_independent_prediction_days': len(hist)//10,
              'feature_max_abs': {}, 'raw_max_abs': {}, 'raw_max_relative': {}}
    first_hist = combined.query('soil_layer == 1 and Date == "2018-01-01"').iloc[0]
    second_hist = combined.query('soil_layer == 1 and Date == "2018-01-02"').iloc[0]
    full_hist = combined.query('soil_layer == 1 and Date == "2019-01-01"').iloc[0]
    report['antecedent_windows'] = [[str(x.history_start.date()),str(x.history_end.date())]
                                    for x in (first_hist,second_hist,full_hist)]
    assert report['antecedent_windows'] == [
        ['2017-01-01','2017-12-31'],
        ['2017-01-02','2018-01-01'],
        ['2018-01-01','2018-12-31']]
    cspin = combined.loc[combined.Date < '2018-01-01'].reset_index(drop=True)
    chist = combined.loc[combined.Date >= '2019-01-01'].reset_index(drop=True)
    for label, one, two in (('spinup',cspin,spin.reset_index(drop=True)),
                            ('historical',chist,hist.reset_index(drop=True))):
        assert one[['Date','soil_layer']].equals(two[['Date','soil_layer']])
        for feature in FEATURES:
            delta = np.max(np.abs(one[feature].to_numpy()-two[feature].to_numpy()))
            report['feature_max_abs'][f'{label}/{feature}'] = float(delta)
            assert delta <= TOL
    report['feature_seconds'] = time.perf_counter()-t0
    out = a.attempt/'regression'/a.member_id
    out.mkdir(parents=True, exist_ok=True)
    paths = {}
    for label, table_ in (('spinup',spin), ('historical',hist)):
        paths[label] = Path(predict_case(table_, MODEL, out, label, 'ABBY',
                                         'regression', n_jobs=a.jobs,
                                         selected_outcomes='Lignin', noleap_output=True))
    with xr.open_dataset(raw) as combined_raw:
        for label, ind_path, date_slice in (
            ('spinup',paths['spinup'],slice('2013-01-01','2017-12-31')),
            ('historical',paths['historical'],slice('2019-01-01','2024-12-31'))):
            with xr.open_dataset(ind_path) as independent:
                original = combined_raw.sel(time=date_slice)
                assert original.time.values.tolist() == independent.time.values.tolist()
                np.testing.assert_array_equal(original.soil_layer, independent.soil_layer)
                np.testing.assert_array_equal(original.soil_node_depth_cm,
                                              independent.soil_node_depth_cm)
                for stat in SUMMARY_STATS:
                    x = original[f'lignin_{stat}'].values
                    y = independent[f'lignin_{stat}'].values
                    delta = np.abs(x-y)
                    absolute = float(np.max(delta))
                    relative = float(np.max(delta/np.maximum(np.abs(y),1e-30)))
                    report['raw_max_abs'][f'{label}/{stat}'] = absolute
                    report['raw_max_relative'][f'{label}/{stat}'] = relative
                    assert absolute <= TOL
    report['elapsed_seconds'] = time.perf_counter()-t0
    report['peak_rss_kb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    path = a.attempt/'regression.json'
    path.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps(report,sort_keys=True))


if __name__ == '__main__':
    main()
