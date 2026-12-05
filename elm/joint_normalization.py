"""One frozen site/layer reference for reviewed two-segment lignin predictions."""
from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import cftime
import netCDF4
import numpy as np
import scipy
import xarray as xr

from .accepted_raw import AcceptedRaw
from .combined import digest
from .normalize import VERSION, bounds

ROOT = Path(__file__).resolve().parents[1]
ALGORITHM = "shared-reference-minmax"
CODE_FILES = ("elm/joint_normalization.py", "elm/accepted_raw.py", "elm/normalize.py",
              "elm/combined_raw.py", "elm/campaign.py", "ensemble_efc.py")
PHASES = ("spinup", "historical")


def implementation_identity() -> dict:
    """Record actual consumer bytes, independent of the reviewed RF producer."""
    return {"git_head_at_run": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "python_executable": sys.executable, "python": platform.python_version(),
            "numpy": np.__version__, "xarray": xr.__version__,
            "cftime": cftime.__version__, "netCDF4": netCDF4.__version__,
            "scipy": scipy.__version__,
            "implementation_sha256": {name: digest(ROOT / name) for name in CODE_FILES}}


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def _same_consumer_code(recorded: dict, current: dict) -> bool:
    """The runtime HEAD is provenance; executed file hashes guard reuse."""
    old = {k: v for k, v in recorded.items() if k != "git_head_at_run"}
    new = {k: v for k, v in current.items() if k != "git_head_at_run"}
    return old == new


def _write_json_atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.partial")
    try:
        temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _lock(path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        return os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as exc:
        raise ValueError(f"concurrent or stale writer lock {path}; inspect before retry") from exc


def _year_provenance(contract: dict, day: int, predictor_date: str) -> dict:
    year = int(contract["prediction_calendar"][0][:4]) + day // 365
    match = [row for row in contract["model_meteorology_synthetic_year_map"]
             if row["predictor_year"] == year]
    _require(len(match) == 1, f"missing/duplicate source year mapping for {year}")
    row = match[0]
    historical_begin = contract["prediction_slices_zero_based_half_open"]["historical"][0]
    return {"phase": "spinup" if day < historical_begin else "historical",
            "source_model_year": row["source_model_year"],
            "source_model_date": f"{row['source_model_year']}-{predictor_date[5:]}",
            "meteorological_year": row["meteorological_year"],
            "predictor_year": year}


@lru_cache(maxsize=8)
def _cached_dates(first: str, last: str, days: int) -> tuple[cftime.DatetimeNoLeap, ...]:
    dates = [cftime.DatetimeNoLeap(year, month, day)
             for year in range(int(first[:4]), int(last[:4]) + 1)
             for month, length in enumerate((31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31), 1)
             for day in range(1, length + 1)]
    _require(len(dates) == days and
             str(dates[0])[:10] == first and str(dates[-1])[:10] == last,
             "invalid declared noleap prediction calendar")
    return tuple(dates)


def _expected_dates(contract: dict) -> list[cftime.DatetimeNoLeap]:
    first, last = contract["prediction_calendar"]
    return list(_cached_dates(first, last, contract["prediction_days"]))


def _reference_core(population: AcceptedRaw, consumer: dict) -> dict:
    h = population.campaign.handoff
    assert h is not None
    c = h.contract
    return {"reference_id": c["joint_reference_id"], "version": VERSION,
            "normalization": ALGORITHM, "normalization_period": "/".join(c["prediction_calendar"]),
            "site": h.site, "control_case": c["control_case"],
            "members": [{"member_id": m.member_id, "sample_row": m.sample_row} for m in h.members],
            "start": c["prediction_calendar"][0], "end": c["prediction_calendar"][1],
            "calendar": "noleap", "prediction_days": c["prediction_days"],
            "warmup_days": c["warmup_days"],
            "phase_slices": c["prediction_slices_zero_based_half_open"],
            "physical_windows": c["source_windows"],
            "year_map": c["model_meteorology_synthetic_year_map"],
            "soil_layer": list(range(1, population.campaign.layers + 1)),
            "soil_node_depth_cm": (np.asarray(c["levgrnd_m"][:population.campaign.layers]) * 100).tolist(),
            "all_source_depths_cm": (np.asarray(c["levgrnd_m"]) * 100).tolist(),
            "depth_units": "cm", "accepted_raw_summary_path": str(population.accepted_summary),
            "accepted_raw_summary_sha256": digest(population.accepted_summary),
            "accepted_raw_index_path": str(population.raw_index),
            "accepted_raw_index_sha256": digest(population.raw_index),
            "accepted_raw_site_summary_sha256": population.site_entry["raw_summary_sha256"],
            "accepted_native_completion_summary_sha256": population.summary["source_summary_sha256"],
            "handoff_summary_sha256": h.summary_sha256,
            "site_handoff_sha256": h.site_sha256,
            "accepted_inventory_sha256": h.inventory_sha256,
            "source_config": c["source_config"], "source_config_sha256": c["source_config_sha256"],
            "surface_file": c["surface_file"], "surface_sha256": c["surface_sha256"],
            "neon_csv": c["neon_csv"], "neon_csv_sha256": c["neon_csv_sha256"],
            "model_manifest_sha256": population.summary["manifest_sha256"],
            "lignin_bundle_sha256": population.summary["lignin_bundle_sha256"],
            "raw_producer_revision": population.authority.producer_commit,
            "raw_producer_environment": population.site_summary["producer"],
            "raw_producer_implementation_sha256": population.authority.producer_hashes,
            "normalization_consumer": consumer}


def freeze_reference(population: AcceptedRaw, attempt: Path, *, consumer: dict | None = None) -> dict:
    """Validate the full ordered population, then atomically freeze 40 site/layer bounds."""
    attempt = attempt.resolve()
    _require(attempt != population.raw_attempt and population.raw_attempt not in attempt.parents,
             "normalization attempt must be separate from accepted raw attempt")
    reference_path = attempt / "shared_reference.json"
    consumer = consumer or implementation_identity()
    core = _reference_core(population, consumer)
    layers = len(core["soil_layer"])
    low = np.full(layers, np.inf, dtype=np.float64)
    high = np.full(layers, -np.inf, dtype=np.float64)
    low_at: list[dict | None] = [None] * layers
    high_at: list[dict | None] = [None] * layers
    raw_sha: dict[str, str] = {}
    dates = _expected_dates(population.campaign.handoff.contract)
    for member in population.campaign.ids:
        details = population.verify_member(member)
        raw_sha[member] = details["sha256"]
        with xr.open_dataset(details["raw"], decode_times=True) as ds:
            values = np.asarray(ds.lignin_mean.values, dtype=np.float64)
        for j in range(layers):
            imin = int(np.argmin(values[:, j])); imax = int(np.argmax(values[:, j]))
            for kind, day, val, target, provenance in (
                ("min", imin, float(values[imin, j]), low, low_at),
                ("max", imax, float(values[imax, j]), high, high_at)):
                if (val < target[j] if kind == "min" else val > target[j]):
                    target[j] = val
                    provenance[j] = {"member_id": member,
                                     "sample_row": population.campaign.handoff.member(member).sample_row,
                                     "soil_layer": j + 1, "predictor_date": str(dates[day])[:10],
                                     "prediction_index": day, **_year_provenance(
                                         population.campaign.handoff.contract, day, str(dates[day])[:10])}
    reference = {**core, "lower": low.tolist(), "upper": high.tolist(),
                 "lower_at": low_at, "upper_at": high_at, "raw_sha256": raw_sha,
                 "tie_handling": "ordered member then earliest predictor day; first equal value wins",
                 "git_status_porcelain_at_freeze": subprocess.check_output(
                     ["git", "status", "--porcelain"], cwd=ROOT, text=True).splitlines()}
    bounds(np.empty((0, layers), dtype=np.float64), ALGORITHM, reference)
    if reference_path.exists():
        existing = json.loads(reference_path.read_text())
        expected = {**reference, "git_status_porcelain_at_freeze":
                    existing.get("git_status_porcelain_at_freeze")}
        expected["normalization_consumer"] = {**consumer, "git_head_at_run":
            existing.get("normalization_consumer", {}).get("git_head_at_run")}
        _require(existing == expected, f"differing immutable reference already exists: {reference_path}")
        return existing
    lock = reference_path.with_suffix(".lock")
    fd = _lock(lock)
    try:
        if reference_path.exists():
            existing = json.loads(reference_path.read_text())
            expected = {**reference, "git_status_porcelain_at_freeze":
                        existing.get("git_status_porcelain_at_freeze")}
            expected["normalization_consumer"] = {**consumer, "git_head_at_run":
                existing.get("normalization_consumer", {}).get("git_head_at_run")}
            _require(existing == expected, f"differing immutable reference already exists: {reference_path}")
            return existing
        _write_json_atomic(reference_path, reference)
    finally:
        os.close(fd); lock.unlink(missing_ok=True)
    return reference


def load_reference(population: AcceptedRaw, attempt: Path, *, consumer: dict | None = None) -> tuple[dict, str]:
    path = attempt / "shared_reference.json"
    ref = json.loads(path.read_text())
    expected = _reference_core(population, consumer or implementation_identity())
    for key, value in expected.items():
        if key == "normalization_consumer":
            _require(_same_consumer_code(ref.get(key, {}), value),
                     "reference normalization_consumer code/environment differs")
            continue
        _require(ref.get(key) == value, f"reference {key} differs from accepted population/consumer")
    _require(set(ref["raw_sha256"]) == set(population.campaign.ids) and
             all(ref["raw_sha256"][row["member_id"]] == row["sha256"] for row in population.rows),
             "reference raw SHA population differs from accepted index")
    _require(len(ref.get("lower_at", [])) == population.campaign.layers and
             len(ref.get("upper_at", [])) == population.campaign.layers,
             "reference extrema provenance incomplete")
    lo, hi = bounds(np.empty((0, population.campaign.layers)), ALGORITHM, ref)
    _require(lo.shape == hi.shape == (population.campaign.layers,), "reference bounds shape mismatch")
    return ref, digest(path)


def normalized_path(attempt: Path, member: str) -> Path:
    return attempt / "normalized" / member / "lignin.nc"


def _normalized_attrs(population: AcceptedRaw, member: str, reference: dict,
                      reference_sha: str, raw_sha: str) -> dict:
    h = population.campaign.handoff
    assert h is not None
    c = h.contract
    source = h.member(member)
    return {"input_mode": "two_segment", "site": h.site,
            "control_case": c["control_case"], "member_id": member,
            "sample_row": source.sample_row, "outcomes": "Lignin",
            "normalization": ALGORITHM, "normalization_version": VERSION,
            "normalization_period": reference["normalization_period"],
            "reference_id": reference["reference_id"], "reference_sha256": reference_sha,
            "raw_sha256": raw_sha, "raw_producer_revision": reference["raw_producer_revision"],
            "raw_producer_implementation_sha256_json": json.dumps(reference["raw_producer_implementation_sha256"], sort_keys=True),
            "normalization_consumer_json": json.dumps(reference["normalization_consumer"], sort_keys=True),
            "spinup_run_dir": str(source.spinup), "historical_run_dir": str(source.historical),
            "source_config": c["source_config"], "source_config_sha256": c["source_config_sha256"],
            "surface_file": c["surface_file"], "surface_sha256": c["surface_sha256"],
            "neon_csv": c["neon_csv"], "neon_csv_sha256": c["neon_csv_sha256"],
            "handoff_summary_sha256": h.summary_sha256,
            "site_handoff_sha256": h.site_sha256,
            "accepted_inventory_sha256": h.inventory_sha256,
            "accepted_raw_index_sha256": reference["accepted_raw_index_sha256"],
            "warmup_days": c["warmup_days"],
            "physical_windows_json": json.dumps(c["source_windows"], sort_keys=True),
            "year_map_json": json.dumps(c["model_meteorology_synthetic_year_map"], sort_keys=True),
            "phase_slices_json": json.dumps(c["prediction_slices_zero_based_half_open"], sort_keys=True),
            "all_source_depths_cm_json": json.dumps(reference["all_source_depths_cm"])}


def validate_normalized(path: Path, population: AcceptedRaw, member: str,
                        reference: dict, reference_sha: str,
                        *, raw_sha: str | None = None) -> dict:
    """Open the actual CF product and require bitwise float64 minmax arithmetic."""
    h = population.campaign.handoff
    assert h is not None
    raw_sha = raw_sha or reference["raw_sha256"][member]
    raw_path = population.raw_path(member)
    with xr.open_dataset(raw_path, decode_times=True) as source:
        original = np.asarray(source.lignin_mean.values, dtype=np.float64)
        raw_dates = source.time.values.tolist()
        raw_time_units = source.time.encoding.get("units")
    lo, hi = bounds(original, ALGORITHM, reference)
    expected_values = (original - lo) / (hi - lo)
    with xr.open_dataset(path, decode_times=True) as ds:
        _require(set(ds.data_vars) == {"lignin_mean_minmax"} and
                 ds.sizes.get("time") == h.contract["prediction_days"] and
                 ds.sizes.get("soil_layer") == population.campaign.layers,
                 f"{path}: wrong normalized schema/shape")
        expected_attrs = _normalized_attrs(population, member, reference, reference_sha, raw_sha)
        for key, value in expected_attrs.items():
            _require(ds.attrs.get(key) == value, f"{path}: wrong {key}")
        dates = ds.time.values.tolist()
        _require(dates == _expected_dates(h.contract) == raw_dates and
                 all(isinstance(x, cftime.DatetimeNoLeap) for x in dates) and
                 ds.time.encoding.get("calendar") == "noleap" and
                 ds.time.encoding.get("units") == raw_time_units,
                 f"{path}: wrong decoded CF noleap time axis")
        _require(np.array_equal(ds.soil_layer.values, reference["soil_layer"]) and
                 np.array_equal(ds.soil_node_depth_cm.values, reference["soil_node_depth_cm"]) and
                 ds.soil_node_depth_cm.attrs.get("units") == "cm",
                 f"{path}: wrong ordered soil layers/depths")
        scalar = ds.lignin_mean_minmax
        values = np.asarray(scalar.values)
        _require(scalar.dims == ("time", "soil_layer") and scalar.dtype == np.dtype("float64") and
                 scalar.attrs.get("units") == "1" and np.isfinite(values).all() and
                 np.all((values >= 0) & (values <= 1)) and
                 np.array_equal(values, expected_values),
                 f"{path}: normalized values differ from exact raw/reference arithmetic")
    return {"sha256": digest(path), "bytes": path.stat().st_size,
            "days": len(dates), "layers": population.campaign.layers,
            "start": str(dates[0])[:10], "end": str(dates[-1])[:10],
            "min": float(values.min()), "max": float(values.max())}


def normalize_one(population: AcceptedRaw, attempt: Path, member: str,
                  *, consumer: dict | None = None,
                  reference_pair: tuple[dict, str] | None = None) -> dict:
    reference, reference_sha = (reference_pair if reference_pair is not None else
                                load_reference(population, attempt, consumer=consumer))
    _require(digest(attempt / "shared_reference.json") == reference_sha,
             "frozen reference bytes changed during normalization")
    raw_details = population.verify_member(member)
    _require(raw_details["sha256"] == reference["raw_sha256"][member],
             f"{member}: accepted raw differs from frozen reference")
    target = normalized_path(attempt, member)
    record_path = target.with_suffix(".json")
    identity = {"site": population.campaign.site, "member_id": member,
                "sample_row": population.campaign.handoff.member(member).sample_row,
                "raw": str(population.raw_path(member)), "raw_sha256": raw_details["sha256"],
                "accepted_raw_index_sha256": reference["accepted_raw_index_sha256"],
                "reference": str(attempt / "shared_reference.json"),
                "reference_sha256": reference_sha,
                "consumer": reference["normalization_consumer"], "attempt": str(attempt.resolve())}
    if target.exists():
        _require(record_path.exists(),
                 f"{member}: incomplete normalized product; inspect and use fresh attempt")
        record = json.loads(record_path.read_text())
        _require(record.get("state") == "completed" and record.get("identity") == identity,
                 f"{member}: completion identity differs; inspect and use fresh attempt")
        details = validate_normalized(target, population, member, reference, reference_sha,
                                      raw_sha=raw_details["sha256"])
        _require(record.get("output") == details,
                 f"{member}: normalized completion checksum/schema differs; use fresh attempt")
        return details
    if record_path.exists():
        record = json.loads(record_path.read_text())
        _require(record.get("state") == "failed" and record.get("identity") == identity,
                 f"{member}: existing completion identity differs; inspect and use fresh attempt")
    lock = target.with_suffix(".lock")
    fd = _lock(lock)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.{os.getpid()}.partial")
    try:
        with xr.open_dataset(raw_details["raw"], decode_times=True) as source:
            values = np.asarray(source.lignin_mean.values, dtype=np.float64)
            lo, hi = bounds(values, ALGORITHM, reference)
            scalar = (values - lo) / (hi - lo)
            _require(np.isfinite(scalar).all() and np.all((scalar >= 0) & (scalar <= 1)),
                     f"{member}: normalized values outside exact joint bounds")
            result = xr.Dataset({"lignin_mean_minmax": (("time", "soil_layer"), scalar)},
                                coords={"time": source.time,
                                        "soil_layer": source.soil_layer,
                                        "soil_node_depth_cm": source.soil_node_depth_cm},
                                attrs=_normalized_attrs(population, member, reference, reference_sha,
                                                        raw_details["sha256"]))
            result.lignin_mean_minmax.attrs["units"] = "1"
            result.soil_node_depth_cm.attrs["units"] = "cm"
            result.time.encoding.update(calendar="noleap", units=source.time.encoding["units"])
            result.to_netcdf(temporary)
        details = validate_normalized(temporary, population, member, reference, reference_sha,
                                      raw_sha=raw_details["sha256"])
        _require(digest(attempt / "shared_reference.json") == reference_sha,
                 "frozen reference bytes changed before publication")
        _require(not target.exists() and
                 (not record_path.exists() or
                  (json.loads(record_path.read_text()).get("state") == "failed" and
                   json.loads(record_path.read_text()).get("identity") == identity)),
                 f"{member}: concurrent normalized publication detected")
        os.replace(temporary, target)
        _write_json_atomic(record_path, {"state": "completed", "identity": identity,
                                         "output": details})
        return details
    except Exception as exc:
        if not target.exists():
            _write_json_atomic(record_path, {"state": "failed", "identity": identity,
                                             "error": str(exc)})
        raise
    finally:
        temporary.unlink(missing_ok=True)
        os.close(fd); lock.unlink(missing_ok=True)


def result_index(population: AcceptedRaw, attempt: Path,
                 *, consumer: dict | None = None) -> dict:
    """Independent full-product arithmetic and completion audit."""
    reference, reference_sha = load_reference(population, attempt, consumer=consumer)
    rows = []
    layers = len(reference["soil_layer"])
    actual_low = np.full(layers, np.inf)
    actual_high = np.full(layers, -np.inf)
    actual_low_at: list[dict | None] = [None] * layers
    actual_high_at: list[dict | None] = [None] * layers
    dates = _expected_dates(population.campaign.handoff.contract)
    for member in population.campaign.ids:
        source = population.campaign.handoff.member(member)
        row = {"site": population.campaign.site, "member_id": member,
               "sample_row": source.sample_row, "raw": str(population.raw_path(member)),
               "normalized": str(normalized_path(attempt, member)), "state": "failed"}
        try:
            raw_details = population.verify_member(member)
            _require(raw_details["sha256"] == reference["raw_sha256"][member],
                     "raw differs from frozen reference")
            target = normalized_path(attempt, member)
            record = json.loads(target.with_suffix(".json").read_text())
            details = validate_normalized(target, population, member, reference, reference_sha,
                                          raw_sha=raw_details["sha256"])
            expected_identity = {"site": population.campaign.site, "member_id": member,
                                 "sample_row": source.sample_row, "raw": str(population.raw_path(member)),
                                 "raw_sha256": raw_details["sha256"],
                                 "accepted_raw_index_sha256": reference["accepted_raw_index_sha256"],
                                 "reference": str(attempt / "shared_reference.json"),
                                 "reference_sha256": reference_sha,
                                 "consumer": reference["normalization_consumer"],
                                 "attempt": str(attempt.resolve())}
            _require(record.get("state") == "completed" and
                     record.get("identity") == expected_identity and
                     record.get("output") == details,
                     "normalized completion identity/checksum mismatch")
            with xr.open_dataset(raw_details["raw"]) as source_ds:
                original = np.asarray(source_ds.lignin_mean.values, dtype=np.float64)
            for j in range(layers):
                imin = int(np.argmin(original[:, j])); imax = int(np.argmax(original[:, j]))
                for kind, day, val, target_values, target_at in (
                    ("min", imin, float(original[imin, j]), actual_low, actual_low_at),
                    ("max", imax, float(original[imax, j]), actual_high, actual_high_at)):
                    if (val < target_values[j] if kind == "min" else val > target_values[j]):
                        target_values[j] = val
                        target_at[j] = {"member_id": member, "sample_row": source.sample_row,
                                        "soil_layer": j + 1, "predictor_date": str(dates[day])[:10],
                                        "prediction_index": day,
                                        **_year_provenance(population.campaign.handoff.contract,
                                                           day, str(dates[day])[:10])}
            row.update(state="completed", raw_sha256=raw_details["sha256"],
                       reference_sha256=reference_sha, normalized_sha256=details["sha256"],
                       bytes=details["bytes"], days=details["days"], layers=details["layers"],
                       start=details["start"], end=details["end"],
                       min=details["min"], max=details["max"])
        except Exception as exc:
            row["error"] = str(exc)
        rows.append(row)
    complete = sum(row["state"] == "completed" for row in rows)
    if complete == len(rows):
        _require(np.array_equal(actual_low, reference["lower"]) and
                 np.array_equal(actual_high, reference["upper"]) and
                 actual_low_at == reference["lower_at"] and
                 actual_high_at == reference["upper_at"],
                 "reference bounds/extrema differ from independently rescanned raw population")
        min_by_layer = np.full(len(reference["soil_layer"]), np.inf)
        max_by_layer = np.full(len(reference["soil_layer"]), -np.inf)
        for member in population.campaign.ids:
            with xr.open_dataset(normalized_path(attempt, member)) as ds:
                array = np.asarray(ds.lignin_mean_minmax.values)
            min_by_layer = np.minimum(min_by_layer, array.min(axis=0))
            max_by_layer = np.maximum(max_by_layer, array.max(axis=0))
        _require(np.array_equal(min_by_layer, np.zeros(len(min_by_layer))) and
                 np.array_equal(max_by_layer, np.ones(len(max_by_layer))),
                 "joint normalized population fails to attain exact 0 and 1 in each layer")
    index_path = attempt / "result_index.json"
    if index_path.exists():
        previous = json.loads(index_path.read_text())
        if previous != rows:
            _require(len(previous) == len(rows) and all(
                old == new or (old.get("state") == "failed" and new.get("state") == "completed"
                                   and old.get("member_id") == new.get("member_id")
                                   and old.get("sample_row") == new.get("sample_row"))
                for old, new in zip(previous, rows)),
                "existing normalized index differs outside verified failed-member recovery")
            _write_json_atomic(index_path, rows)
    else:
        _write_json_atomic(index_path, rows)
    summary = {"site": population.campaign.site, "attempt": str(attempt),
               "reference": str(attempt / "shared_reference.json"),
               "reference_id": reference["reference_id"], "reference_sha256": reference_sha,
               "accepted_raw_index_sha256": reference["accepted_raw_index_sha256"],
               "accepted_raw_summary_sha256": reference["accepted_raw_summary_sha256"],
               "members_expected": len(rows), "members_completed": complete,
               "members_failed": len(rows)-complete, "index_sha256": digest(index_path),
               "normalized_bytes": sum(row.get("bytes", 0) for row in rows),
               "schema": {"variable": "lignin_mean_minmax", "dtype": "float64",
                          "shape": [reference["prediction_days"], len(reference["soil_layer"])],
                          "calendar": "noleap", "start": reference["start"], "end": reference["end"],
                          "phase_slices": reference["phase_slices"],
                          "soil_node_depth_cm": reference["soil_node_depth_cm"]},
               "consumer": reference["normalization_consumer"],
               "failures": [{"member_id": row["member_id"], "error": row["error"]}
                            for row in rows if row["state"] != "completed"]}
    summary_path = attempt / "normalization_summary.json"
    if summary_path.exists():
        previous = json.loads(summary_path.read_text())
        if previous != summary:
            _require(previous.get("members_failed", 0) > 0 and
                     previous.get("members_expected") == summary["members_expected"] and
                     previous.get("reference_sha256") == reference_sha and
                     previous.get("accepted_raw_index_sha256") == reference["accepted_raw_index_sha256"],
                     "existing normalization summary differs outside verified failed-member recovery")
            _write_json_atomic(summary_path, summary)
    else:
        _write_json_atomic(summary_path, summary)
    _require(complete == len(rows), f"{population.campaign.site}: {len(rows)-complete} normalized members failed")
    return summary
