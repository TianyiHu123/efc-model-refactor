"""Bounded review diagnostics from saved combined normalized products."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import xarray as xr
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .accepted_raw import AcceptedRaw
from .combined import digest
from .joint_normalization import load_reference, normalized_path, _write_json_atomic


def _describe(values: np.ndarray) -> dict:
    a = np.asarray(values, dtype=np.float64).reshape(-1)
    return {"count": int(a.size), "min": float(a.min()), "q025": float(np.quantile(a, .025)),
            "median": float(np.median(a)), "mean": float(a.mean()),
            "sd": float(a.std()), "q975": float(np.quantile(a, .975)),
            "max": float(a.max())}


def _write_csv(path: Path, columns: list[str], rows: list[list]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns); writer.writerows(rows)


def diagnose(population: AcceptedRaw, attempt: Path, *, consumer: dict | None = None) -> dict:
    """Read only validated normalized files, plus raw extrema cells for exact values."""
    ref, ref_sha = load_reference(population, attempt, consumer=consumer)
    summary_path = attempt / "normalization_summary.json"
    summary = json.loads(summary_path.read_text())
    if (summary.get("members_completed") != len(population.campaign.ids) or
        summary.get("members_failed") != 0 or summary.get("reference_sha256") != ref_sha or
        digest(attempt / "result_index.json") != summary.get("index_sha256")):
        raise ValueError("complete validated normalized index is required for diagnostics")
    members = population.campaign.ids
    index_rows = json.loads((attempt / "result_index.json").read_text())
    if (len(index_rows) != len(members) or
        [row.get("member_id") for row in index_rows] != members or
        any(row.get("state") != "completed" for row in index_rows)):
        raise ValueError("ordered complete normalized index required for diagnostics")
    ntime = ref["prediction_days"]
    nlayer = len(ref["soil_layer"])
    array = np.empty((len(members), ntime, nlayer), dtype=np.float64)
    for k, member in enumerate(members):
        product = normalized_path(attempt, member)
        if (index_rows[k].get("normalized") != str(product) or
            index_rows[k].get("normalized_sha256") != digest(product)):
            raise ValueError(f"{member}: normalized file differs from validated index")
        with xr.open_dataset(product, decode_times=True) as ds:
            array[k] = np.asarray(ds.lignin_mean_minmax.values)
    out = attempt / "diagnostics"
    out.mkdir(parents=True, exist_ok=True)
    layer_rows = []
    member_rows = []
    transition_rows = []
    representatives = [m for m in ("g00001", "g00513", "g01024") if m in members]
    if not representatives:
        representatives = [members[i] for i in sorted({0, len(members)//2, len(members)-1})]
    findings = {"site": population.campaign.site, "reference_sha256": ref_sha,
                "normalized_index_sha256": summary["index_sha256"],
                "diagnostics_implementation_sha256": digest(Path(__file__)),
                "phase_slices": ref["phase_slices"], "layers": [],
                "representative_members": representatives}
    for j in range(nlayer):
        layer = j + 1
        phase_extrema = {}
        phase_stats = {}
        for phase, (begin, stop) in ref["phase_slices"].items():
            values = array[:, begin:stop, j]
            phase_stats[phase] = {**_describe(values),
                                  "occupied_joint_range": float(values.max()-values.min()),
                                  "fraction_at_zero": float(np.mean(values == 0)),
                                  "fraction_at_one": float(np.mean(values == 1))}
            for kind, fn in (("min", np.argmin), ("max", np.argmax)):
                k, day = np.unravel_index(int(fn(values)), values.shape)
                member = members[k]; index = begin + int(day)
                with xr.open_dataset(population.raw_path(member)) as ds:
                    raw = float(ds.lignin_mean.values[index, j])
                    date = str(ds.time.values[index])[:10]
                source_year = next(row for row in ref["year_map"]
                                   if row["predictor_year"] == int(date[:4]))
                phase_extrema[f"{phase}_{kind}"] = {"raw": raw,
                    "normalized": float(values[k, day]), "member_id": member,
                    "sample_row": population.campaign.handoff.member(member).sample_row,
                    "predictor_date": date,
                    "source_model_date": f"{source_year['source_model_year']}-{date[5:]}",
                    "meteorological_year": source_year["meteorological_year"],
                    "prediction_index": index}
            for k, member in enumerate(members):
                segment = values[k]
                member_rows.append([member, k+1, layer, phase,
                                    float(segment.mean()), float(np.ptp(segment)),
                                    float(segment.min()), float(segment.max())])
        within = {phase: {"member_mean": _describe(array[:, b:e, j].mean(axis=1)),
                          "member_range": _describe(np.ptp(array[:, b:e, j], axis=1))}
                  for phase, (b, e) in ref["phase_slices"].items()}
        spin = ref["phase_slices"]["spinup"]
        hist = ref["phase_slices"]["historical"]
        wrap = array[:, spin[0], j] - array[:, spin[1]-1, j]
        transition = array[:, hist[0], j] - array[:, spin[1]-1, j]
        adjacent = np.concatenate((np.diff(array[:, spin[0]:spin[1], j], axis=1).reshape(-1),
                                   np.diff(array[:, hist[0]:hist[1], j], axis=1).reshape(-1)))
        ordinary_absolute = _describe(np.abs(adjacent))
        boundary = {"cycle_wrap_signed": _describe(wrap),
                    "cycle_wrap_absolute": _describe(np.abs(wrap)),
                    "historical_transition_signed": _describe(transition),
                    "historical_transition_absolute": _describe(np.abs(transition)),
                    "ordinary_adjacent_signed": _describe(adjacent),
                    "ordinary_adjacent_absolute": ordinary_absolute,
                    "fraction_wrap_above_ordinary_q975": float(np.mean(np.abs(wrap) > ordinary_absolute["q975"])),
                    "fraction_transition_above_ordinary_q975": float(np.mean(np.abs(transition) > ordinary_absolute["q975"])),
                    "largest_cycle_wrap": {"member_id": members[int(np.argmax(np.abs(wrap)))],
                                            "value": float(wrap[np.argmax(np.abs(wrap))])},
                    "largest_transition": {"member_id": members[int(np.argmax(np.abs(transition)))],
                                           "value": float(transition[np.argmax(np.abs(transition))])}}
        for k, member in enumerate(members):
            transition_rows.append([member, k+1, layer, float(wrap[k]), abs(float(wrap[k])),
                                    float(transition[k]), abs(float(transition[k]))])
        joint = {"soil_layer": layer, "depth_cm": ref["soil_node_depth_cm"][j],
                 "joint_lower": ref["lower"][j], "joint_upper": ref["upper"][j],
                 "joint_lower_at": ref["lower_at"][j], "joint_upper_at": ref["upper_at"][j],
                 "bound_phases": sorted({ref["lower_at"][j]["phase"], ref["upper_at"][j]["phase"]}),
                 "phase_extrema": phase_extrema, "phase_distributions": phase_stats,
                 "within_member": within, "boundaries": boundary}
        findings["layers"].append(joint)
        for phase in ("spinup", "historical"):
            p = phase_stats[phase]
            layer_rows.append([layer, ref["soil_node_depth_cm"][j], phase,
                               ref["lower"][j], ref["upper"][j],
                               phase_extrema[f"{phase}_min"]["raw"],
                               phase_extrema[f"{phase}_max"]["raw"],
                               p["mean"], p["sd"], p["q025"], p["median"], p["q975"],
                               p["occupied_joint_range"],
                               p["fraction_at_zero"], p["fraction_at_one"],
                               ref["lower_at"][j]["phase"], ref["upper_at"][j]["phase"]])
    _write_csv(out / "layer_phase_summary.csv",
               ["soil_layer", "depth_cm", "phase", "joint_lower", "joint_upper",
                "phase_raw_min", "phase_raw_max", "normalized_mean", "normalized_sd",
                "normalized_q025", "normalized_median", "normalized_q975", "occupied_joint_range",
                "fraction_at_zero", "fraction_at_one", "lower_bound_phase", "upper_bound_phase"], layer_rows)
    _write_csv(out / "member_layer_phase.csv",
               ["member_id", "sample_row", "soil_layer", "phase", "normalized_mean",
                "normalized_range", "normalized_min", "normalized_max"], member_rows)
    _write_csv(out / "boundary_changes.csv",
               ["member_id", "sample_row", "soil_layer", "cycle_wrap_signed",
                "cycle_wrap_absolute", "historical_transition_signed",
                "historical_transition_absolute"], transition_rows)
    representative_rows = []
    seasonal_rows = []
    month_lengths = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    starts = np.cumsum((0, *month_lengths))
    for member in findings["representative_members"]:
        k = members.index(member)
        for layer in (1, 5, nlayer):
            j = layer - 1
            for phase, (begin, stop) in ref["phase_slices"].items():
                segment = array[k, begin:stop, j]
                years = (stop-begin)//365
                for i, value in enumerate(segment):
                    year = int(ref["start"][:4]) + (begin+i)//365
                    doy = i%365
                    month = int(np.searchsorted(starts, doy, side="right"))
                    day = doy - starts[month-1] + 1
                    representative_rows.append([member, layer, phase, year,
                                                f"{year:04d}-{month:02d}-{day:02d}",
                                                "synthetic predictor label" if phase == "spinup" else "historical model date",
                                                float(value)])
                matrix = segment.reshape(years, 365)
                for month in range(1, 13):
                    values = matrix[:, starts[month-1]:starts[month]]
                    seasonal_rows.append([member, layer, phase, month,
                                          float(values.mean()), float(values.std()),
                                          float(values.min()), float(values.max())])
    _write_csv(out / "representative_series.csv",
               ["member_id", "soil_layer", "phase", "predictor_year", "predictor_date",
                "date_kind", "lignin_mean_minmax"], representative_rows)
    _write_csv(out / "representative_monthly.csv",
               ["member_id", "soil_layer", "phase", "month", "mean", "sd", "min", "max"], seasonal_rows)
    representatives = findings["representative_members"]
    if representatives:
        fig, axes = plt.subplots(len(representatives), 3,
                                 figsize=(13, 2.6*len(representatives)),
                                 sharex=True, sharey=True, squeeze=False)
        begin, stop = ref["phase_slices"]["spinup"]
        for row, member in enumerate(representatives):
            k = members.index(member)
            for col, layer in enumerate((1, 5, nlayer)):
                ax = axes[row, col]
                ax.plot(np.arange(begin, stop), array[k, begin:stop, layer-1],
                        lw=.55, label="spinup (synthetic predictor dates)")
                ax.plot(np.arange(stop, ntime), array[k, stop:, layer-1],
                        lw=.55, label="historical (model dates)")
                ax.axvline(stop-.5, color="black", lw=.65, ls="--")
                ax.set_title(f"{member}, layer {layer}")
                ax.set_ylim(-.02, 1.02)
                if row == 0 and col == 0: ax.legend(fontsize=7)
        for ax in axes[-1]: ax.set_xlabel("combined predictor day (0-based)")
        for row in axes: row[0].set_ylabel("joint min–max")
        fig.tight_layout()
        fig.savefig(out / "representative_series.png", dpi=130)
        plt.close(fig)
    names = ["layer_phase_summary.csv", "member_layer_phase.csv", "boundary_changes.csv",
             "representative_series.csv", "representative_monthly.csv"]
    if representatives:
        names.append("representative_series.png")
    findings["files"] = {name: str(out / name) for name in names}
    findings["file_sha256"] = {name: digest(Path(path)) for name, path in findings["files"].items()}
    _write_json_atomic(out / "diagnostic_summary.json", findings)
    return findings
