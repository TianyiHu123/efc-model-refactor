"""Production lignin normalization from validated prediction products."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

VERSION = "shared-minmax-v1"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def validate_raw(path: Path, member: str, start: str, end: str, layers: int) -> dict:
    with xr.open_dataset(path) as ds:
        if ds.attrs.get("member_id") != member or ds.attrs.get("outcomes", "").lower() != "lignin":
            raise ValueError(f"{path}: member/outcome mismatch")
        ids = np.asarray(ds.soil_layer.values)
        if not np.array_equal(ids, np.arange(1, layers + 1)):
            raise ValueError(f"{path}: invalid layer IDs")
        dates = pd.DatetimeIndex(ds.time.values)
        # Use day-by-day comparison with leap days removed.
        expected = pd.date_range(start, end)
        expected = expected[~((expected.month == 2) & (expected.day == 29))]
        if not dates.equals(expected):
            raise ValueError(f"{path}: incomplete or unordered noleap date axis")
        values = np.asarray(ds.lignin_mean.values)
        if values.shape != (len(expected), layers) or not np.isfinite(values).all():
            raise ValueError(f"{path}: missing/nonfinite predictions")
        depths = np.asarray(ds.soil_node_depth_cm.values)
        if depths.shape != (layers,) or not np.isfinite(depths).all() or not np.all(np.diff(depths) > 0):
            raise ValueError(f"{path}: invalid depths")
    return {"sha256": sha256(path), "start": start, "end": end, "layers": layers}


def bounds(values: np.ndarray, mode: str, reference: dict | None = None) -> tuple[np.ndarray, np.ndarray]:
    if mode == "member-minmax":
        lo, hi = np.min(values, axis=0), np.max(values, axis=0)
    elif mode == "shared-reference-minmax" and reference is not None:
        lo, hi = np.asarray(reference["lower"]), np.asarray(reference["upper"])
    else:
        raise ValueError("invalid normalization mode or missing reference")
    if not np.isfinite(lo).all() or not np.isfinite(hi).all() or np.any(hi <= lo):
        raise ValueError("undefined normalization bounds")
    return lo, hi


def apply(raw_path: Path, out_path: Path, member: str, mode: str, reference: dict | None = None,
          reference_sha256: str = "") -> None:
    with xr.open_dataset(raw_path) as source:
        ds = source.load()
    raw = np.asarray(ds.lignin_mean.values, dtype=np.float64)
    lo, hi = bounds(raw, mode, reference)
    scalar = (raw - lo) / (hi - lo)
    if not np.isfinite(scalar).all() or np.any(scalar < -1e-12) or np.any(scalar > 1 + 1e-12):
        raise ValueError(f"{member}: values outside frozen reference")
    result = xr.Dataset({"lignin_mean_minmax": (("time", "soil_layer"), scalar)},
                        coords={"time": ds.time, "soil_layer": ds.soil_layer,
                                "soil_node_depth_cm": ds.soil_node_depth_cm})
    result.lignin_mean_minmax.attrs["units"] = "1"
    result.soil_node_depth_cm.attrs["units"] = "cm"
    result.attrs.update(site=ds.attrs["site"], control_case=ds.attrs["control_case"],
                        member_id=member, normalization=mode,
                        normalization_period=f"{reference['start']}/{reference['end']}" if reference else
                                             f"{str(ds.time.values[0])[:10]}/{str(ds.time.values[-1])[:10]}",
                        reference_id=reference["reference_id"] if reference else "member",
                        reference_sha256=reference_sha256,
                        raw_sha256=sha256(raw_path), normalization_version=VERSION)
    result.time.encoding.update(units=f"days since {str(ds.time.values[0])[:10]} 00:00:00", calendar="noleap")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".partial.nc")
    result.to_netcdf(tmp)
    os.replace(tmp, out_path)
