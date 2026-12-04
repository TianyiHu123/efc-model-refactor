#!/usr/bin/env python
"""Root caller for the ELM EFC engine (one case per invocation).

Drives the ``elm`` engine end to end:

    config (.cfg)  ->  io (run-dir .nc, hourly->daily)  ->  surface (texture + C/N)
                   ->  features (trailing W/M/Y)         ->  build (Stage-1 table)
                   ->  predict (Stage-2 NetCDF)

Output location policy (README §6, AGENTS.md §1):
    {output-root}/{site}/{case-name}/{mode}/attempt{N}/

Example
-------
    run_efc.py \
        --site ABBY \
        --case-name ABBY_ctrlvertsoc \
        --config  /pscratch/.../ABBY/config/ABBY_ctrlvertsoc.cfg \
        --run-dir /pscratch/.../ABBY_ctrlvertsoc_I20TRCNPRDCTCBC/run \
        --neon-csv-root /pscratch/sd/t/tianyihu/CTSM_Hu/neon_surffiles \
        --output-root   /pscratch/sd/t/tianyihu/efc-prediction \
        --mode test --stage all
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import resource
from pathlib import Path

import pandas as pd

from elm import build as _build
from elm import io as _io
from elm import predict as _predict
from elm import surface as _surface
from elm.config import load_case_config
from elm.paths import VALID_MODES, next_attempt_dir
from elm.combined import load_handoff, read_combined

REPO_ROOT = Path(__file__).resolve().parent
MODEL_DIR = REPO_ROOT / "model_artifacts" / "cumulative70_bootstrap500"
DEFAULT_OUTPUT_ROOT = "/pscratch/sd/t/tianyihu/efc-prediction"


def _str2bool(value: str) -> bool:
    v = value.strip().lower().strip(".")
    if v in ("true", "t", "1", "yes", "y"):
        return True
    if v in ("false", "f", "0", "no", "n"):
        return False
    raise argparse.ArgumentTypeError(f"expected a boolean, got {value!r}")


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="ELM EFC engine (one case per run).")
    p.add_argument("--site", required=True)
    p.add_argument("--case-name", required=True)
    p.add_argument("--config", required=True, type=Path, help="path to elm-olmt .cfg")
    p.add_argument("--run-dir", type=Path,
                   help="case run directory containing H2OSOI.nc/TSOI.nc/NPP.nc")
    p.add_argument("--handoff-summary", type=Path, default=None,
                   help="accepted 06C3-A handoff summary for optional two-segment input")
    p.add_argument("--neon-csv-root", required=True, type=Path)
    p.add_argument("--output-root", type=Path, default=Path(DEFAULT_OUTPUT_ROOT))
    p.add_argument("--output-dir", type=Path, default=None,
                   help="explicit output dir (e.g. a pre-created attempt folder); "
                        "when set, overrides the auto-selected attempt under "
                        "--output-root. Used by Slurm runs so script/logs/outputs "
                        "co-locate in one attempt folder.")
    p.add_argument("--compset", default="I20TRCNPRDCTCBC",
                   help="placeholder; reserved for later multi-case use")
    p.add_argument("--mode", choices=VALID_MODES, default="test")
    p.add_argument("--use-vertsoilc", type=_str2bool, default=True)
    p.add_argument("--stage", choices=("inputs", "predict", "all"), default="all")
    p.add_argument("--keep-bootstraps", action="store_true",
                   help="retain full 500-member bootstrap dimension in the NetCDF")
    p.add_argument("--jobs", type=int, default=1,
                   help="parallel bootstrap-model predictions (each RF uses one thread); "
                        "use the number of allocated cores on a compute node")
    p.add_argument("--outcomes", default="all",
                   help="all (default) or comma-separated trained outcome names")
    p.add_argument("--member-id", default="", help="original ensemble member ID")
    p.add_argument("--active-layers", type=int, default=None,
                   help="predict only the first N validated soil layers")
    p.add_argument("--prediction-start", default=None,
                   help="first prediction date YYYY-MM-DD (source history is still read)")
    p.add_argument("--prediction-end", default=None,
                   help="last prediction date YYYY-MM-DD (inclusive)")
    p.add_argument("--no-features", action="store_true",
                   help="do not retain the Stage-1 table (prediction still builds it)")
    p.add_argument("--no-csv", action="store_true", help="skip CSV copy of the table")
    p.add_argument("--plot", action="store_true",
                   help="after the run, render PNG figures (EFC predictions + "
                        "driver features) into {output-dir}/plots")
    p.add_argument("--plot-only", action="store_true",
                   help="skip Stage 1/2; only render figures from existing "
                        "outputs in --output-dir (requires --output-dir).")
    p.add_argument("--plot-vars", default="all",
                   help="which EFC outcomes to plot: 'all' (default) or a "
                        "comma-separated list of outcome names/slugs "
                        "(e.g. 'lignin,carbohydrate').")
    p.add_argument("--plot-dir", type=Path, default=None,
                   help="destination root for figures (default {output-dir}/plots).")
    p.add_argument("--compare-scalars", action="store_true",
                   help="compare predicted EFC-lignin against ELM T_SCALAR/W_SCALAR "
                        "(and their product) read from --run-dir; writes a comparison "
                        "NetCDF, per-layer correlations (CSV+JSON), and Option A/B "
                        "figures into {output-dir}/scalar_comparison.")
    p.add_argument("--compare-only", action="store_true",
                   help="skip Stage 1/2; only run the EFC-lignin vs scalar comparison "
                        "from existing predictions in --output-dir (requires "
                        "--output-dir, --run-dir, and --config for the start year).")
    p.add_argument("--compare-dir", type=Path, default=None,
                   help="destination for comparison outputs (default "
                        "{output-dir}/scalar_comparison).")
    p.add_argument("--normalized-file", type=Path, default=None,
                   help="saved normalized lignin product to show in scalar diagnostics")
    return p.parse_args(argv)


def main(argv=None) -> int:
    started = time.perf_counter()
    timings = {}
    args = parse_args(argv)
    combined = args.handoff_summary is not None
    if not combined and args.run_dir is None:
        raise ValueError("historical-only mode requires --run-dir")
    if combined and (not args.member_id or args.run_dir is not None or args.stage != "predict" or
                     args.outcomes.lower() != "lignin" or args.keep_bootstraps or
                     args.plot or args.compare_scalars or args.plot_only or args.compare_only):
        raise ValueError("combined mode requires --member-id, --stage predict, --outcomes Lignin and no --run-dir/diagnostics/bootstrap tensor")

    # --- plot-only: skip Stage 1/2; render from existing products ---
    if args.plot_only:
        from elm import plotting as _plotting
        if args.output_dir is None:
            print("[error] --plot-only requires --output-dir pointing at an "
                  "attempt folder with existing outputs.", file=sys.stderr)
            return 2
        src_dir = args.output_dir.expanduser().resolve()
        if not src_dir.is_dir():
            print(f"[error] --output-dir not found: {src_dir}", file=sys.stderr)
            return 2
        plot_dir = (args.plot_dir.expanduser().resolve()
                    if args.plot_dir is not None else src_dir / "plots")
        print(f"[info] plot-only: reading {src_dir}; writing figures to {plot_dir}")
        summary = _plotting.generate_plots(
            out_dir=src_dir, case_name=args.case_name, model_dir=MODEL_DIR,
            plot_dir=plot_dir, plot_vars=args.plot_vars,
        )
        n = sum(len(v) for v in summary.values())
        print(f"[done] plot-only: {n} figure(s) across {len(summary)} outcome(s)")
        return 0

    # --- compare-only: skip Stage 1/2; compare EFC-lignin vs ELM scalars ---
    if args.compare_only:
        from elm import compare_scalars as _compare
        if args.output_dir is None:
            print("[error] --compare-only requires --output-dir pointing at an "
                  "attempt folder with existing predictions.", file=sys.stderr)
            return 2
        src_dir = args.output_dir.expanduser().resolve()
        if not src_dir.is_dir():
            print(f"[error] --output-dir not found: {src_dir}", file=sys.stderr)
            return 2
        cfg = load_case_config(args.config)
        compare_dir = (args.compare_dir.expanduser().resolve()
                       if args.compare_dir is not None else src_dir / "scalar_comparison")
        print(f"[info] compare-only: predictions {src_dir}; scalars {args.run_dir}; "
              f"writing to {compare_dir}")
        res = _compare.generate_comparison(
            out_dir=src_dir, case_name=args.case_name, run_dir=args.run_dir,
            start_year=cfg.trans_startyear, compare_dir=compare_dir,
            normalized_path=args.normalized_file,
        )
        print(f"[done] compare-only: {res['n_layers']} layer(s), "
              f"{res['n_days']} day(s) -> {res['compare_dir']}")
        return 0

    cfg = load_case_config(args.config)
    # Consistency checks between CLI and cfg (warn-level; cfg wins for data,
    # CLI --case-name wins for the output label).
    if cfg.site != args.site:
        print(f"[warn] --site {args.site} != cfg sites {cfg.site}; using cfg.", file=sys.stderr)
    if cfg.case_name != args.case_name:
        print(f"[warn] --case-name {args.case_name} != cfg case_names {cfg.case_name}; "
              f"output will be labeled with --case-name {args.case_name}.", file=sys.stderr)
    if cfg.use_vertsoilc != args.use_vertsoilc:
        print(f"[warn] --use-vertsoilc {args.use_vertsoilc} != cfg {cfg.use_vertsoilc}; "
              f"using cfg value {cfg.use_vertsoilc}.", file=sys.stderr)

    if args.output_dir is not None:
        out_dir = args.output_dir.expanduser().resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
    else:
        out_dir = next_attempt_dir(args.output_root, cfg.site, args.case_name, args.mode)
    print(f"[info] output dir: {out_dir}")

    neon_csv = args.neon_csv_root / f"{cfg.site}_surfaceData.csv"

    # --- Stage 1: inputs ---
    read_started = time.perf_counter()
    handoff = load_handoff(args.handoff_summary, cfg.site) if combined else None
    source_member = handoff.member(args.member_id) if handoff else None
    if combined:
        contract = handoff.contract
        if (args.site != contract["site"] or cfg.case_name != contract["control_case"] or
            args.active_layers != len(contract["active_decomposition_layer_indices_zero_based"]) or
            [args.prediction_start, args.prediction_end] != contract["prediction_calendar"]):
            raise ValueError("combined CLI differs from accepted handoff")
        daily = read_combined(source_member, contract)
    else:
        daily = _io.read_case(args.run_dir, cfg.trans_startyear, cfg.use_vertsoilc)
    timings['physical_input_seconds'] = time.perf_counter() - read_started
    features_started = time.perf_counter()
    soil = _surface.load_soil_properties(cfg.surffile, neon_csv, cfg.site, daily.depths_cm)
    master = _build.build_feature_table(cfg, daily, soil)
    timings['static_and_feature_seconds'] = time.perf_counter() - features_started

    manifest = json.loads((MODEL_DIR / "manifest.json").read_text())
    model_features = sorted({f for b in manifest["bundles"] for f in b["features"]})
    _build.validate_model_features(master, model_features)

    written = (_build.write_feature_table(master, out_dir, args.case_name,
                                         write_csv=not args.no_csv)
               if not args.no_features else {})
    provenance = _build.build_provenance(
        cfg, daily, soil, source_member.historical if combined else args.run_dir,
        neon_csv, args.compset, master
    )
    if combined:
        provenance.update(input_mode="two_segment", handoff_summary_sha256=handoff.summary_sha256,
                          site_handoff_sha256=handoff.site_sha256,
                          accepted_inventory_sha256=handoff.inventory_sha256,
                          spinup_run_dir=str(source_member.spinup),
                          historical_run_dir=str(source_member.historical),
                          sample_row=source_member.sample_row,
                          source_windows=contract["source_windows"],
                          model_meteorology_synthetic_year_map=contract["model_meteorology_synthetic_year_map"],
                          prediction_slices_zero_based_half_open=contract["prediction_slices_zero_based_half_open"],
                          planned_joint_reference_id=contract["joint_reference_id"])
    prov_path = _build.write_provenance(provenance, out_dir, args.case_name)
    print(f"[info] stage-1 table rows={len(master)} layers={daily.nlayer} "
          f"dates={provenance['feature_first_date']}..{provenance['feature_last_date']}")
    print(f"[info] wrote: {written} ; provenance: {prov_path}")

    if args.stage == "inputs":
        if args.plot:
            print("[warn] --plot ignored with --stage inputs (no predictions "
                  "produced to plot).", file=sys.stderr)
        if args.compare_scalars:
            print("[warn] --compare-scalars ignored with --stage inputs (no "
                  "predictions produced to compare).", file=sys.stderr)
        print("[done] stage=inputs")
        return 0

    # --- Stage 2: predict ---
    if args.active_layers is not None:
        ids = sorted(master.soil_layer.unique())
        if args.active_layers < 1 or args.active_layers > len(ids) or ids[:args.active_layers] != list(range(1, args.active_layers + 1)):
            raise ValueError("invalid active layer selection")
        master = master.loc[master.soil_layer.isin(ids[:args.active_layers])]
    if (args.prediction_start is None) != (args.prediction_end is None):
        raise ValueError("--prediction-start and --prediction-end must be supplied together")
    if args.prediction_start is not None:
        start, end = pd.Timestamp(args.prediction_start), pd.Timestamp(args.prediction_end)
        if start > end:
            raise ValueError("prediction start exceeds end")
        expected = pd.date_range(start, end)
        expected = expected[~((expected.month == 2) & (expected.day == 29))]
        available = pd.DatetimeIndex(sorted(master.Date.unique()))
        selected_dates = available[(available >= start) & (available <= end)]
        if not selected_dates.equals(expected):
            raise ValueError(f"requested prediction interval unavailable after 365-day feature warmup: "
                             f"available {available[0].date()}..{available[-1].date()}")
        master = master.loc[master.Date.between(start, end)]
    nc_path = _predict.predict_case(
        master, MODEL_DIR, out_dir, args.case_name, cfg.site, args.compset,
        keep_bootstraps=args.keep_bootstraps, n_jobs=args.jobs,
        selected_outcomes=args.outcomes,
        noleap_output=combined,
        timings=timings if combined else None,
    )
    print(f"[info] wrote predictions: {nc_path}")
    if args.member_id:
        import hashlib
        import xarray as xr
        with xr.open_dataset(nc_path) as saved:
            ds = saved.load()
        ds.attrs.update(member_id=args.member_id, control_case=cfg.case_name,
                        source_run_dir=str(source_member.historical if combined else args.run_dir.resolve()),
                        source_config=str(args.config.resolve()),
                        model_manifest_sha256=hashlib.sha256((MODEL_DIR / "manifest.json").read_bytes()).hexdigest(),
                        predictor_bundle=str(MODEL_DIR / "cumulative70_lignin_bootstrap500.joblib"))
        if combined:
            ds.attrs.update(input_mode="two_segment", sample_row=source_member.sample_row,
                            spinup_run_dir=str(source_member.spinup),
                            historical_run_dir=str(source_member.historical),
                            handoff_summary_sha256=handoff.summary_sha256,
                            site_handoff_sha256=handoff.site_sha256,
                            accepted_inventory_sha256=handoff.inventory_sha256,
                            source_config_sha256=contract["source_config_sha256"],
                            surface_sha256=contract["surface_sha256"],
                            neon_csv_sha256=contract["neon_csv_sha256"],
                            physical_windows_json=json.dumps(contract["source_windows"], sort_keys=True),
                            year_map_json=json.dumps(contract["model_meteorology_synthetic_year_map"], sort_keys=True),
                            phase_slices_json=json.dumps(contract["prediction_slices_zero_based_half_open"], sort_keys=True),
                            warmup_days=contract["warmup_days"],
                            planned_joint_reference_id=contract["joint_reference_id"],
                            all_source_depths_cm_json=json.dumps(daily.depths_cm.tolist()))
            ds.time.encoding.update(units=f"days since {args.prediction_start} 00:00:00", calendar="noleap")
        ds.to_netcdf(nc_path)
    if combined:
        timings['total_engine_seconds'] = time.perf_counter() - started
        timings['peak_rss_kb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        print('[metric] ' + json.dumps(timings, sort_keys=True))

    if args.plot:
        from elm import plotting as _plotting
        plot_dir = (args.plot_dir.expanduser().resolve()
                    if args.plot_dir is not None else out_dir / "plots")
        print(f"[info] rendering figures to {plot_dir}")
        summary = _plotting.generate_plots(
            out_dir=out_dir, case_name=args.case_name, model_dir=MODEL_DIR,
            plot_dir=plot_dir, plot_vars=args.plot_vars,
        )
        n = sum(len(v) for v in summary.values())
        print(f"[info] plots: {n} figure(s) across {len(summary)} outcome(s)")

    if args.compare_scalars:
        from elm import compare_scalars as _compare
        compare_dir = (args.compare_dir.expanduser().resolve()
                       if args.compare_dir is not None
                       else out_dir / "scalar_comparison")
        print(f"[info] comparing EFC-lignin vs ELM scalars -> {compare_dir}")
        res = _compare.generate_comparison(
            out_dir=out_dir, case_name=args.case_name, run_dir=args.run_dir,
            start_year=cfg.trans_startyear, compare_dir=compare_dir,
            normalized_path=args.normalized_file,
        )
        print(f"[info] scalar comparison: {res['n_layers']} layer(s), "
              f"{res['n_days']} day(s)")

    print("[done] stage=all" if args.stage == "all" else "[done] stage=predict")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
