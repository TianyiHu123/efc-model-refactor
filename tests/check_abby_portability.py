"""Compare one isolated ABBY configured prediction with accepted products."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from elm.normalize import sha256  # noqa: E402


def main(attempt: Path, accepted: Path) -> None:
    member = 'g00001'
    raw = attempt / 'raw' / member / 'lignin.nc'
    old_raw = accepted / 'raw' / member / 'lignin.nc'
    old_norm = accepted / 'normalized' / member / 'lignin.nc'
    ref = json.loads((accepted / 'shared_reference.json').read_text())
    report = {'member_id': member, 'accepted_reference_sha256': sha256(accepted/'shared_reference.json')}
    with xr.open_dataset(raw) as current, xr.open_dataset(old_raw) as original, xr.open_dataset(old_norm) as normalized:
        dates = [str(d)[:10] for d in current.time.values]
        assert dates == [str(d)[:10] for d in original.sel(time=slice(dates[0],dates[-1])).time.values]
        assert dates[0] == '2020-01-01' and dates[-1] == '2020-01-31'
        report['dates'] = [dates[0], dates[-1]]
        report['n_days'] = len(dates)
        report['layers'] = current.soil_layer.values.tolist()
        report['max_abs_difference'] = {}
        for name in current.data_vars:
            expected = original[name].sel(time=slice(dates[0], dates[-1])).values
            actual = current[name].values
            delta = float(np.max(np.abs(actual-expected)))
            report['max_abs_difference'][name] = delta
            assert np.array_equal(actual, expected), f'{name}: max difference {delta}'
        lo, hi = np.asarray(ref['lower']), np.asarray(ref['upper'])
        calculated = (current.lignin_mean.values-lo)/(hi-lo)
        saved = normalized.lignin_mean_minmax.sel(time=slice(dates[0], dates[-1])).values
        report['accepted_normalized_max_abs_difference'] = float(np.max(np.abs(calculated-saved)))
        assert np.array_equal(calculated, saved)
    provenance = json.loads((attempt/'working'/member/f'{member}_provenance.json').read_text())
    report['source_first_date'] = provenance['date_first']
    report['feature_first_date'] = provenance['feature_first_date']
    assert report['source_first_date'] == '2018-01-01'
    assert report['feature_first_date'] == '2019-01-01'
    path = attempt/'comparison.json'
    path.write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')
    print(json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
