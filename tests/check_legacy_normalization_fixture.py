"""Read-only regression for the accepted historical-only ABBY PPE2 product.

Usage: python tests/check_legacy_normalization_fixture.py ACCEPTED_ATTEMPT
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from elm.normalize import sha256, validate_raw  # noqa: E402


def main(attempt: Path) -> dict:
    member = "g00001"
    raw = attempt / "raw" / member / "lignin.nc"
    normalized = attempt / "normalized" / member / "lignin.nc"
    ref_path = attempt / "shared_reference.json"
    ref = json.loads(ref_path.read_text())
    raw_details = validate_raw(raw, member, ref["start"], ref["end"], len(ref["soil_layer"]))
    ref_sha = sha256(ref_path)
    with xr.open_dataset(raw) as source, xr.open_dataset(normalized) as result:
        lo = np.asarray(ref["lower"], dtype=np.float64)
        hi = np.asarray(ref["upper"], dtype=np.float64)
        expected = (np.asarray(source.lignin_mean.values, dtype=np.float64)-lo)/(hi-lo)
        actual = np.asarray(result.lignin_mean_minmax.values, dtype=np.float64)
        if (result.attrs.get("reference_sha256") != ref_sha or
            result.attrs.get("raw_sha256") != raw_details["sha256"] or
            result.attrs.get("normalization") != "shared-reference-minmax" or
            [str(date)[:10] for date in source.time.values] !=
            [str(date)[:10] for date in result.time.values] or
            not np.array_equal(source.soil_layer.values, result.soil_layer.values) or
            not np.array_equal(source.soil_node_depth_cm.values, result.soil_node_depth_cm.values) or
            not np.array_equal(actual, expected)):
            raise ValueError("accepted historical-only normalization fixture changed")
        discrepancy = float(np.max(np.abs(actual-expected)))
        days, layers = actual.shape
    return {"attempt": str(attempt), "member_id": member, "days": days,
            "layers": layers, "raw_sha256": raw_details["sha256"],
            "reference_sha256": ref_sha, "normalized_sha256": sha256(normalized),
            "maximum_absolute_discrepancy": discrepancy}


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]).resolve()), sort_keys=True))
