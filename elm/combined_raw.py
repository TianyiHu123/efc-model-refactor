"""Strict raw-only validation for the accepted two-segment product."""
from __future__ import annotations

from pathlib import Path
import json

import cftime
import numpy as np
import xarray as xr

from .combined import digest
from .predict import SUMMARY_STATS


def validate(path: Path, member: str, contract: dict, sample_row: int,
             spinup_run_dir: Path | None = None,
             historical_run_dir: Path | None = None) -> dict:
    first, last = contract["prediction_calendar"]
    layers = len(contract["active_decomposition_layer_indices_zero_based"])
    days = contract["prediction_days"]
    with xr.open_dataset(path, decode_times=True) as ds:
        if (set(ds.data_vars) != {f"lignin_{s}" for s in SUMMARY_STATS} or
            ds.sizes.get("time") != days or ds.sizes.get("soil_layer") != layers or
            ds.attrs.get("input_mode") != "two_segment" or
            ds.attrs.get("site") != contract["site"] or
            ds.attrs.get("member_id") != member or
            ds.attrs.get("sample_row") != sample_row or
            ds.attrs.get("outcomes") != "Lignin" or
            "reference_sha256" in ds.attrs):
            raise ValueError(f"{path}: wrong combined raw schema/identity")
        expected = [cftime.DatetimeNoLeap(y, m, d)
                    for y in range(int(first[:4]), int(last[:4]) + 1)
                    for m, length in enumerate((31,28,31,30,31,30,31,31,30,31,30,31), 1)
                    for d in range(1, length + 1)]
        dates = ds.time.values.tolist()
        if (len(expected) != days or dates != expected or
            not all(isinstance(x, cftime.DatetimeNoLeap) for x in dates) or
            ds.time.encoding.get("calendar") != "noleap" or
            not str(ds.time.encoding.get("units", "")).startswith(f"days since {first}")):
            raise ValueError(f"{path}: wrong decoded CF noleap date axis: "
                             f"first={dates[0]!r} last={dates[-1]!r} "
                             f"calendar={ds.time.encoding.get('calendar')!r} "
                             f"units={ds.time.encoding.get('units')!r}")
        if not np.array_equal(ds.soil_layer.values, np.arange(1, layers + 1)):
            raise ValueError(f"{path}: wrong active layer IDs")
        depths = np.asarray(ds.soil_node_depth_cm.values)
        expected_depths = np.asarray(contract["levgrnd_m"][:layers]) * 100.0
        if (ds.soil_node_depth_cm.attrs.get("units") != "cm" or
            not np.array_equal(depths, expected_depths)):
            raise ValueError(f"{path}: wrong source depth geometry")
        for key, value in (("planned_joint_reference_id", contract["joint_reference_id"]),
                           ("warmup_days", contract["warmup_days"]),
                           ("control_case", contract["control_case"]),
                           ("source_config_sha256", contract.get("source_config_sha256")),
                           ("surface_sha256", contract.get("surface_sha256")),
                           ("neon_csv_sha256", contract.get("neon_csv_sha256"))):
            if value is None:
                continue
            if ds.attrs.get(key) != value:
                raise ValueError(f"{path}: wrong {key}")
        for key, value in (("spinup_run_dir", spinup_run_dir),
                           ("historical_run_dir", historical_run_dir)):
            if value is not None and ds.attrs.get(key) != str(value):
                raise ValueError(f"{path}: wrong {key}")
        for key, field in (("physical_windows_json", "source_windows"),
                           ("year_map_json", "model_meteorology_synthetic_year_map"),
                           ("phase_slices_json", "prediction_slices_zero_based_half_open")):
            if field in contract and json.loads(ds.attrs.get(key, "null")) != contract[field]:
                raise ValueError(f"{path}: wrong {key}")
        if ("levgrnd_m" in contract and
            not np.array_equal(np.asarray(json.loads(ds.attrs.get("all_source_depths_cm_json", "null"))),
                               np.asarray(contract["levgrnd_m"]) * 100.0)):
            raise ValueError(f"{path}: wrong full source depths")
        arrays = {}
        for stat in SUMMARY_STATS:
            var = ds[f"lignin_{stat}"]
            if var.dims != ("time", "soil_layer"):
                raise ValueError(f"{path}: wrong {stat} dimensions")
            arr = np.asarray(var.values)
            if arr.shape != (days, layers) or not np.isfinite(arr).all():
                raise ValueError(f"{path}: nonfinite/incomplete {stat}")
            arrays[stat] = arr
        if np.any(arrays["sd"] < 0) or np.any(arrays["q025"] > arrays["median"]) or np.any(arrays["median"] > arrays["q975"]):
            raise ValueError(f"{path}: invalid SD/quantile order")
        if (ds.attrs.get("phase_slices_json") is None or
            ds.attrs.get("year_map_json") is None or
            ds.attrs.get("physical_windows_json") is None):
            raise ValueError(f"{path}: missing phase/source provenance")
        cuts = contract.get("prediction_slices_zero_based_half_open",
                            {"spinup": [0, 1825], "historical": [1825, days]})
        extrema = {}
        for phase, (begin, stop) in cuts.items():
            segment = arrays["mean"][begin:stop]
            for kind, fn in (("min", np.argmin), ("max", np.argmax)):
                day, layer = np.unravel_index(int(fn(segment)), segment.shape)
                extrema[f"{phase}_{kind}"] = float(segment[day, layer])
                extrema[f"{phase}_{kind}_at"] = [str(dates[begin+day])[:10], int(layer+1)]
        return {"sha256": digest(path), "start": first, "end": last,
                "days": days, "layers": layers,
                **extrema,
                "bytes": path.stat().st_size}
