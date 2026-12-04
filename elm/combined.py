"""Accepted 06C3-A two-segment input contract and physical hourly reader.

This module is opt-in.  The historical-only reader in ``elm.io`` is unchanged.
"""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import cftime
import numpy as np
import pandas as pd
import xarray as xr

from .config import load_case_config
from .io import DailyCase, _noleap_dates

DRIVERS = ("H2OSOI", "TSOI", "NPP")
UNITS = {"H2OSOI": "mm3/mm3", "TSOI": "K", "NPP": "gC/m^2/s"}
SOURCE_SHA = "b04e2dfb57cdeb2f5654aec39409a2d0f57647be59e7dedb9f4b6c79ca4e6a77"
MATRIX_SHA = "fc5524902e98b801f5130147779eb38f44695143b1f30e10555e7a8156905b23"
PARAM_SHA = "77faf93901e6cb0d7a8d8f31ed161161d573ac26f12515b36e61f979ecea87bf"
TOL = 1e-6  # days, zero relative tolerance


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def checked(path: Path, expected: str) -> Path:
    path = Path(path)
    if not path.is_file() or digest(path) != expected:
        raise ValueError(f"missing or changed accepted input: {path}")
    return path


@dataclass(frozen=True)
class Member:
    member_id: str
    sample_row: int
    spinup: Path
    historical: Path


@dataclass(frozen=True)
class Handoff:
    summary_path: Path
    summary_sha256: str
    site_path: Path
    site_sha256: str
    inventory_path: Path
    inventory_sha256: str
    site: str
    contract: dict
    members: tuple[Member, ...]

    def member(self, member_id: str) -> Member:
        return next(m for m in self.members if m.member_id == member_id)


def load_handoff(summary_path: str | Path, site: str) -> Handoff:
    """Verify the committed summary, site contract, ordered CSV and 06C2 audit."""
    summary_path = Path(summary_path).expanduser().resolve()
    summary = json.loads(summary_path.read_text())
    committed = summary_path.parents[1] / "log/06c3a_handoff_summary.json"
    if summary_path.read_bytes() != committed.read_bytes():
        raise ValueError("scratch handoff summary differs from committed 06C3-A summary")
    if (summary.get("contract_version") != "06c3a-v1" or
        summary.get("source_summary_sha256") != SOURCE_SHA or
        summary.get("site_order") != ["ABBY", "JERC", "OSBS", "SOAP"] or
        summary.get("accepted_members") != 4096 or
        [x.get("site") for x in summary.get("sites", [])] != summary.get("site_order") or
        [x.get("members") for x in summary.get("sites", [])] != [1024]*4):
        raise ValueError("unsupported 06C3-A summary identity")
    checked(Path(summary["source_summary"]), SOURCE_SHA)
    entry = next((x for x in summary["sites"] if x["site"] == site), None)
    if entry is None or entry["members"] != 1024:
        raise ValueError(f"no complete accepted handoff for {site}")
    site_path = checked(Path(entry["site_handoff"]), entry["site_handoff_sha256"])
    contract = json.loads(site_path.read_text())
    inventory_path = checked(Path(contract["accepted_inventory"]), entry["accepted_inventory_sha256"])
    csv_path = checked(Path(entry["members_csv"]), entry["members_csv_sha256"])
    if (contract["contract_version"] != "06c3a-v1" or contract["site"] != site or
        contract["count"] != 1024 or contract["members_csv"] != str(csv_path) or
        contract["members_csv_sha256"] != entry["members_csv_sha256"] or
        contract["accepted_inventory_sha256"] != entry["accepted_inventory_sha256"] or
        contract["sample_matrix_sha256"] != MATRIX_SHA or
        contract["parameter_list_sha256"] != PARAM_SHA or
        contract["surface_sha256"] != entry["surface_sha256"] or
        contract["neon_csv_sha256"] != entry["neon_csv_sha256"] or
        contract["current_upstream_loader_compatible"] is not False):
        raise ValueError(f"{site}: handoff contract mismatch")
    cfg_path = checked(Path(contract["source_config"]), contract["source_config_sha256"])
    surf_path = checked(Path(contract["surface_file"]), contract["surface_sha256"])
    checked(Path(contract["neon_csv"]), contract["neon_csv_sha256"])
    cfg = load_case_config(cfg_path)
    if (cfg.site != site or cfg.case_name != contract["control_case"] or
        cfg.surffile != surf_path or not cfg.use_vertsoilc):
        raise ValueError(f"{site}: source config/static identity mismatch")
    with csv_path.open(newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["site", "member_id", "sample_row", "spinup_run_dir", "historical_run_dir"]:
            raise ValueError("unexpected two-segment CSV schema")
        rows = list(reader)
    audited = [json.loads(line) for line in inventory_path.read_text().splitlines()]
    if len(rows) != 1024 or len(audited) != 1024:
        raise ValueError(f"{site}: incomplete accepted population")
    members = verify_member_rows(rows, audited, contract, site)
    return Handoff(summary_path, digest(summary_path), site_path,
                   entry["site_handoff_sha256"], inventory_path,
                   entry["accepted_inventory_sha256"], site, contract, members)


def verify_member_rows(rows: list[dict], audited: list[dict],
                       contract: dict, site: str) -> tuple[Member, ...]:
    """Check ordered CSV records against the accepted native inventory."""
    if len(rows) != len(audited) or not rows:
        raise ValueError(f"{site}: incomplete accepted population")
    members = []
    for i, (row, audit) in enumerate(zip(rows, audited), 1):
        member_id = f"g{i:05d}"
        if (row["site"] != site or row["member_id"] != member_id or
            int(row["sample_row"]) != i or audit["site"] != site or
            audit["member_id"] != member_id or audit["sample_row"] != i or
            not audit["success"]):
            raise ValueError(f"{site}: member identity/order mismatch at row {i}")
        dirs = []
        for stage, field, case in (("spinup", "spinup_run_dir", "final_case"),
                                   ("historical", "historical_run_dir", "historical_case")):
            path = Path(row[field])
            if (not path.is_absolute() or str(path) != audit[field] or
                path.name != member_id or path.parent.name != contract[case] or
                audit[case] != contract[case]):
                raise ValueError(f"{site}/{member_id}: wrong {stage} stage path")
            for driver in DRIVERS:
                source = path / f"{driver}.nc"
                if (not source.is_file() or
                    audit["products"][stage][driver]["path"] != str(source)):
                    raise ValueError(f"{site}/{member_id}: missing/swapped {stage} {driver}")
            dirs.append(path)
        members.append(Member(member_id, i, *dirs))
    if len({(m.spinup, m.historical) for m in members}) != len(members):
        raise ValueError(f"{site}: duplicate source directories")
    return tuple(members)


def _physical_number(date: str, units: str) -> float:
    year, month, day = map(int, date.split("-"))
    return float(cftime.date2num(cftime.DatetimeNoLeap(year, month, day), units, "noleap"))


def inspect_driver(path: Path, name: str, start: str, end: str,
                   full_start: str, full_end: str, expected_epoch: str,
                   expected_depths: np.ndarray | None,
                   read_data: bool) -> tuple[np.ndarray, np.ndarray | None, np.ndarray | None]:
    """Validate the full physical grid; read only the requested payload slice."""
    with xr.open_dataset(path, decode_times=False) as ds:
        var = ds[name]
        t = ds["time"]
        units = t.attrs.get("units")
        if (units != expected_epoch or t.attrs.get("calendar") != "noleap" or
            var.attrs.get("units") != UNITS[name] or
            var.attrs.get("cell_methods") != "time: mean"):
            raise ValueError(f"{path}: units/calendar/cell methods mismatch")
        bounds_name = t.attrs.get("bounds")
        if not bounds_name or bounds_name not in ds:
            raise ValueError(f"{path}: missing CF time bounds")
        bound_var = ds[bounds_name]
        if (t.dtype != np.dtype("float32") or bound_var.dtype != np.dtype("float64") or
            (bound_var.attrs.get("units") not in (None, units)) or
            (bound_var.attrs.get("calendar") not in (None, "noleap"))):
            raise ValueError(f"{path}: native time/bounds precision or CF metadata mismatch")
        bounds = np.asarray(bound_var.values, dtype=np.float64)
        native = np.asarray(t.values)
        if (bounds.shape != (len(native), 2) or native.dtype.kind != "f" or
            not np.isfinite(bounds).all() or not np.isfinite(native).all()):
            raise ValueError(f"{path}: invalid time/bounds values")
        first = _physical_number(full_start, units)
        last = _physical_number(full_end, units)
        count = round((last - first) * 24)
        if len(native) != count:
            raise ValueError(f"{path}: wrong complete physical coverage")
        expected_lo = first + np.arange(count, dtype=np.float64) / 24.0
        expected_hi = first + (np.arange(count, dtype=np.float64) + 1) / 24.0
        if (not np.allclose(bounds[:, 0], expected_lo, rtol=0, atol=TOL) or
            not np.allclose(bounds[:, 1], expected_hi, rtol=0, atol=TOL) or
            not np.array_equal(native, expected_hi.astype(native.dtype))):
            raise ValueError(f"{path}: shifted/gapped/overlapping hourly intervals")
        lo = _physical_number(start, units)
        hi = _physical_number(end, units)
        begin, stop = round((lo - first) * 24), round((hi - first) * 24)
        if begin < 0 or stop > count or stop <= begin or (stop - begin) % 24:
            raise ValueError(f"{path}: requested physical window unavailable")
        if (abs(bounds[begin, 0] - lo) > TOL or
            abs(bounds[stop-1, 1] - hi) > TOL):
            raise ValueError(f"{path}: physical window endpoint mismatch")
        dims = ("time", "lndgrid") if name == "NPP" else ("time", "levgrnd", "lndgrid")
        if var.dims != dims or ds.sizes.get("lndgrid") != 1:
            raise ValueError(f"{path}: unexpected driver shape")
        depths = None
        if name != "NPP":
            if ds.sizes.get("levgrnd") != 15 or ds.levgrnd.attrs.get("units") != "m":
                raise ValueError(f"{path}: invalid native depth geometry")
            depths = np.asarray(ds.levgrnd.values, dtype=np.float64)
            if (not np.isfinite(depths).all() or not np.all(np.diff(depths) > 0) or
                (expected_depths is not None and not np.array_equal(depths, expected_depths))):
                raise ValueError(f"{path}: depth mismatch")
        values = None
        if read_data:
            values = np.asarray(var.isel(time=slice(begin, stop), lndgrid=0).values,
                                dtype=np.float64)
            if not np.isfinite(values).all():
                raise ValueError(f"{path}: nonfinite/masked driver payload")
            values = values.reshape(-1, 24, *values.shape[1:]).mean(axis=1)
        return bounds[begin:stop], depths, values


def read_combined(member: Member, contract: dict) -> DailyCase:
    """Aggregate each physical stage, then join 13 noleap years in memory."""
    depths = np.asarray(contract["levgrnd_m"], dtype=np.float64)
    arrays = []
    for stage, run, window in (("spinup", member.spinup, "spinup_predictor_slice"),
                               ("historical", member.historical, "historical")):
        start, end, hours = contract["source_windows"][window]
        full_start, full_end, _ = contract["source_windows"]["spinup_full" if stage == "spinup" else "historical"]
        epoch = contract["source_epochs"][stage]
        stage_arrays, axes = {}, []
        for name in DRIVERS:
            axis, z, values = inspect_driver(run / f"{name}.nc", name, start, end,
                                              full_start, full_end, epoch, depths, True)
            if len(axis) != hours:
                raise ValueError(f"{run}: wrong selected hour count")
            axes.append(axis)
            stage_arrays[name] = values
        if any(not np.array_equal(axes[0], other) for other in axes[1:]):
            raise ValueError(f"{run}: driver physical intervals differ")
        arrays.append(stage_arrays)
    sm = np.concatenate([a["H2OSOI"] for a in arrays])
    st = np.concatenate([a["TSOI"] for a in arrays])
    npp = np.concatenate([a["NPP"] for a in arrays])
    first_year = int(contract["model_meteorology_synthetic_year_map"][0]["predictor_year"])
    dates = _noleap_dates(first_year, len(sm))
    if (len(sm) != contract["daily_input_days"] or len(sm) != 4745 or
        len(st) != len(sm) or len(npp) != len(sm) or
        str(dates[0].date()) != f"{first_year}-01-01" or
        str(dates[365].date()) != contract["prediction_calendar"][0] or
        str(dates[-1].date()) != contract["prediction_calendar"][1]):
        raise ValueError("combined daily coverage mismatch")
    return DailyCase(dates, sm, st, npp, depths * 100.0)
