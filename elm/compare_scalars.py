"""Compare predicted EFC-lignin against ELM decomposition scalars.

Scientific motivation
----------------------
ELM regulates the decomposition rate of each soil C pool by multiplicative
environmental scalars (``DecompCascadeCNMod.F90``):

    decomp_k = k_base * t_scalar * w_scalar * depth_scalar * o_scalar / dt

where ``t_scalar`` (temperature inhibition) and ``w_scalar`` (moisture/dryness
inhibition) are the two hydrothermal controls. The project goal is to test
whether a predicted EFC abundance (here the **Lignin** / oxidative class, which
degrades recalcitrant C) can *represent* these scalars. Because the predicted
EFC is unitless (a relative abundance) and the scalars are dimensionless
(``w_scalar`` in [0,1]; ``t_scalar`` a Q10 term that can exceed 1), we compare
their **co-variation** and provide two normalized visual overlays.

What this module does (per the top ``N_ACTIVE_LAYERS`` active ``nlevsoi`` layers):

1. Read ``T_SCALAR.nc`` and ``W_SCALAR.nc`` from the case run directory, which
   are written on ``(time, levdcmp, lndgrid)`` at the same hourly cadence as the
   soil drivers. Aggregate hourly -> daily mean (no-leap), exactly like
   ``elm.io.read_case``.
2. Align the daily scalar series to the EFC prediction dates (date x layer).
3. Form the product ``t_scalar * w_scalar``.
4. Compute per-layer Pearson and Spearman correlations of ``lignin_mean``
   against each of ``t_scalar``, ``w_scalar``, ``t_scalar*w_scalar``.
5. Write a comparison NetCDF (aligned daily series), a correlation CSV + JSON,
   and two figure sets:
     * Option A - ``lignin_mean`` min-max normalized to [0,1], overlaid on the
       native scalars (``w_scalar`` already in [0,1]).
     * Option B - every series divided by its own time-mean (relative anomaly),
       which handles ``t_scalar`` values above 1 cleanly.

Only the first ``N_ACTIVE_LAYERS`` layers are used (the hydrologically active
``nlevsoi`` layers that participate in decomposition); deeper ``levgrnd`` nodes
are inactive bedrock.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # headless
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import xarray as xr  # noqa: E402
from scipy.stats import pearsonr, spearmanr  # noqa: E402

from elm.io import _day_index, _noleap_dates, _parse_time_reference, _validate_daily_grid  # noqa: E402
from elm.plotting import DPI, N_ACTIVE_LAYERS  # noqa: E402

_SCALAR_VARS = ("T_SCALAR", "W_SCALAR")
# Expected dimensionless units string in the ELM history files.
_SCALAR_UNITS_OK = {"1", "unitless", "none", None, ""}


@dataclass
class ScalarDaily:
    dates: pd.DatetimeIndex   # (ndays,) no-leap daily dates
    t_scalar: np.ndarray      # (ndays, nlayer)
    w_scalar: np.ndarray      # (ndays, nlayer)

    @property
    def nlayer(self) -> int:
        return self.t_scalar.shape[1]


# ---------------------------------------------------------------------------
# Reading / aggregation
# ---------------------------------------------------------------------------
def _layer_dim(da: xr.DataArray) -> str:
    """Return the vertical dimension name for a scalar variable."""
    for cand in ("levdcmp", "levgrnd", "levsoi"):
        if cand in da.dims:
            return cand
    raise KeyError(
        f"scalar variable has no recognized vertical dim; dims={da.dims}"
    )


def _read_one_scalar(run_dir: Path, name: str, start_year: int) -> tuple[pd.DatetimeIndex, np.ndarray]:
    """Read one *_SCALAR.nc, aggregate hourly->daily mean, return (dates, (nday,nlayer))."""
    path = run_dir / f"{name}.nc"
    if not path.is_file():
        raise FileNotFoundError(f"Expected scalar file not found: {path}")
    with xr.open_dataset(path, decode_times=False) as ds:
        if name not in ds.variables:
            raise KeyError(f"{path.name} has no variable {name!r}")
        da = ds[name]
        units = da.attrs.get("units")
        if units not in _SCALAR_UNITS_OK:
            # Not fatal, but surface it; ELM writes '1'.
            print(f"[compare][warn] {name} units={units!r} (expected dimensionless)")

        layer_dim = _layer_dim(da)
        # Drop the singleton land-grid dimension if present.
        if "lndgrid" in da.dims:
            da = da.isel(lndgrid=0)

        # Validate + build the daily grid from the time axis.
        epoch_year, epoch_month, epoch_day, calendar = _parse_time_reference(ds["time"].attrs)
        if (epoch_month, epoch_day) != (1, 1):
            raise ValueError(f"{name}: time epoch must be Jan 1; got "
                             f"{epoch_year}-{epoch_month:02d}-{epoch_day:02d}")
        if calendar and calendar not in ("noleap", "365_day"):
            raise ValueError(f"{name}: expected noleap calendar; got {calendar!r}")

        time_values = np.asarray(ds["time"].values, dtype=float)
        day_idx = _day_index(time_values)
        _validate_daily_grid(day_idx, steps_per_day_expected=24)

        # Order dims as (time, layer) for the daily reduction.
        da = da.transpose("time", layer_dim)
        hourly = np.asarray(da.values, dtype=float)

    daily = _daily_mean_2d(hourly, day_idx)
    dates = _noleap_dates(epoch_year, n_days=daily.shape[0])
    if len(dates) != daily.shape[0]:
        raise ValueError(f"{name}: date count {len(dates)} != daily rows {daily.shape[0]}")
    return dates, daily


def _daily_mean_2d(values: np.ndarray, day_idx: np.ndarray) -> np.ndarray:
    frame = pd.DataFrame(values)
    frame["_day"] = day_idx
    return frame.groupby("_day", sort=True).mean().to_numpy(dtype=float)


def read_scalars(run_dir: str | Path, start_year: int) -> ScalarDaily:
    """Read T_SCALAR/W_SCALAR from run_dir, daily-aggregate, truncate to active layers."""
    run_dir = Path(run_dir)
    t_dates, t_arr = _read_one_scalar(run_dir, "T_SCALAR", start_year)
    w_dates, w_arr = _read_one_scalar(run_dir, "W_SCALAR", start_year)

    if not t_dates.equals(w_dates):
        raise ValueError("T_SCALAR and W_SCALAR daily date axes differ")
    if t_arr.shape != w_arr.shape:
        raise ValueError(f"T/W scalar shapes differ: {t_arr.shape} vs {w_arr.shape}")

    n = min(N_ACTIVE_LAYERS, t_arr.shape[1])
    return ScalarDaily(dates=t_dates, t_scalar=t_arr[:, :n], w_scalar=w_arr[:, :n])


# ---------------------------------------------------------------------------
# Alignment + correlation
# ---------------------------------------------------------------------------
@dataclass
class Aligned:
    dates: pd.DatetimeIndex        # (ntime,)
    layers: np.ndarray             # (nlayer,) soil_layer ids
    depths_cm: np.ndarray          # (nlayer,)
    lignin_mean: np.ndarray        # (ntime, nlayer)
    lignin_q025: np.ndarray
    lignin_q975: np.ndarray
    t_scalar: np.ndarray
    w_scalar: np.ndarray

    @property
    def tw(self) -> np.ndarray:
        return self.t_scalar * self.w_scalar


def align(pred_ds: xr.Dataset, scalars: ScalarDaily) -> Aligned:
    """Align EFC-lignin predictions (date x layer) with the daily scalars.

    Truncates both to the first N_ACTIVE_LAYERS and the common set of dates.
    """
    nlayer = min(N_ACTIVE_LAYERS, pred_ds.sizes["soil_layer"], scalars.nlayer)
    ds = pred_ds.isel(soil_layer=slice(0, nlayer))

    pred_dates = pd.DatetimeIndex(pd.to_datetime(ds["time"].values))
    scal_dates = pd.DatetimeIndex(scalars.dates)

    common = pred_dates.intersection(scal_dates)
    if len(common) == 0:
        raise ValueError("No overlapping dates between predictions and scalars")
    common = common.sort_values()

    pred_pos = pred_dates.get_indexer(common)
    scal_pos = scal_dates.get_indexer(common)
    if (pred_pos < 0).any() or (scal_pos < 0).any():
        raise ValueError("date alignment produced missing indices")

    return Aligned(
        dates=common,
        layers=np.asarray(ds["soil_layer"].values)[:nlayer],
        depths_cm=np.asarray(ds["soil_node_depth_cm"].values)[:nlayer],
        lignin_mean=np.asarray(ds["lignin_mean"].values)[pred_pos, :],
        lignin_q025=np.asarray(ds["lignin_q025"].values)[pred_pos, :],
        lignin_q975=np.asarray(ds["lignin_q975"].values)[pred_pos, :],
        t_scalar=scalars.t_scalar[scal_pos, :nlayer],
        w_scalar=scalars.w_scalar[scal_pos, :nlayer],
    )


def _corr_pair(x: np.ndarray, y: np.ndarray) -> dict:
    """Pearson + Spearman on finite, non-degenerate pairs."""
    m = np.isfinite(x) & np.isfinite(y)
    xv, yv = x[m], y[m]
    out = {"n": int(m.sum()), "pearson_r": None, "pearson_p": None,
           "spearman_r": None, "spearman_p": None}
    if out["n"] < 3 or np.nanstd(xv) == 0 or np.nanstd(yv) == 0:
        return out
    pr = pearsonr(xv, yv)
    sr = spearmanr(xv, yv)
    out.update(
        pearson_r=float(pr[0]), pearson_p=float(pr[1]),
        spearman_r=float(sr[0]), spearman_p=float(sr[1]),
    )
    return out


def correlations(al: Aligned) -> pd.DataFrame:
    """Per-layer Pearson/Spearman of lignin_mean vs t_scalar, w_scalar, t*w."""
    rows = []
    targets = {"t_scalar": al.t_scalar, "w_scalar": al.w_scalar, "tw_product": al.tw}
    for li in range(len(al.layers)):
        y = al.lignin_mean[:, li]
        for tname, tarr in targets.items():
            stats = _corr_pair(y, tarr[:, li])
            rows.append({
                "soil_layer": int(al.layers[li]),
                "soil_node_depth_cm": float(al.depths_cm[li]),
                "scalar": tname,
                **stats,
            })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Normalization helpers
# ---------------------------------------------------------------------------
def _minmax(x: np.ndarray) -> np.ndarray:
    lo, hi = np.nanmin(x), np.nanmax(x)
    if not np.isfinite(lo) or not np.isfinite(hi) or hi == lo:
        return np.full_like(x, np.nan)
    return (x - lo) / (hi - lo)


def _mean_norm(x: np.ndarray) -> np.ndarray:
    mu = np.nanmean(x)
    if not np.isfinite(mu) or mu == 0:
        return np.full_like(x, np.nan)
    return x / mu


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
def _panel_grid(nlayer: int):
    fig, axes = plt.subplots(
        nlayer, 1, figsize=(11, 1.8 * nlayer), sharex=True, squeeze=False
    )
    return fig, axes[:, 0]


def _finalize(fig, axes, title: str, out_path: Path) -> None:
    axes[-1].xaxis.set_major_locator(mdates.YearLocator())
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    axes[-1].set_xlabel("date")
    fig.suptitle(title, fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.99))
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)


def _layer_label(al: Aligned, li: int) -> str:
    return f"layer {int(al.layers[li])} ({float(al.depths_cm[li]):.1f} cm)"


def _annotate(ax, text: str) -> None:
    ax.text(0.995, 0.95, text, transform=ax.transAxes, ha="right", va="top",
            fontsize=7, bbox=dict(boxstyle="round,pad=0.25", fc="white",
                                  ec="0.7", alpha=0.85))


def _r_str(corr: pd.DataFrame, layer: int, scalar: str) -> str:
    sub = corr[(corr["soil_layer"] == layer) & (corr["scalar"] == scalar)]
    if sub.empty or pd.isna(sub["pearson_r"].iloc[0]):
        return "n/a"
    return f"{float(sub['pearson_r'].iloc[0]):+.2f}"


# --- Option A: EFC-lignin min-max to [0,1] ---------------------------------
def plot_a_lignin_vs_product(al: Aligned, corr: pd.DataFrame, out_path: Path) -> None:
    """Option A, simplified: lignin_mean (min-max to [0,1]) vs t_scalar x w_scalar."""
    times = al.dates
    fig, axes = _panel_grid(len(al.layers))
    for li in range(len(al.layers)):
        ax = axes[li]
        ax.plot(times, _minmax(al.lignin_mean[:, li]), color="tab:blue", lw=1.1,
                label="EFC-lignin (min-max)")
        ax.plot(times, al.tw[:, li], color="tab:green", lw=0.9, alpha=0.85,
                label="t_scalar x w_scalar")
        ax.set_ylabel("0-1 / scalar", fontsize=7)
        ax.tick_params(labelsize=7)
        layer = int(al.layers[li])
        _annotate(ax, f"{_layer_label(al, li)}\nr(txw)={_r_str(corr, layer, 'tw_product')}")
        if li == 0:
            ax.legend(loc="upper left", fontsize=7, ncol=2, framealpha=0.85)
    _finalize(fig, axes,
              "EFC-lignin (min-max to [0,1]) vs t_scalar x w_scalar by layer",
              out_path)


def plot_a_components(al: Aligned, corr: pd.DataFrame, out_path: Path) -> None:
    """Option A companion: the two scalar components t_scalar and w_scalar (native)."""
    times = al.dates
    fig, axes = _panel_grid(len(al.layers))
    for li in range(len(al.layers)):
        ax = axes[li]
        ax.plot(times, al.t_scalar[:, li], color="tab:red", lw=0.9, alpha=0.85,
                label="t_scalar")
        ax.plot(times, al.w_scalar[:, li], color="tab:cyan", lw=0.9, alpha=0.85,
                label="w_scalar")
        ax.set_ylabel("scalar", fontsize=7)
        ax.tick_params(labelsize=7)
        layer = int(al.layers[li])
        _annotate(ax, f"{_layer_label(al, li)}\n"
                      f"r(t)={_r_str(corr, layer, 't_scalar')} "
                      f"r(w)={_r_str(corr, layer, 'w_scalar')}")
        if li == 0:
            ax.legend(loc="upper left", fontsize=7, ncol=2, framealpha=0.85)
    _finalize(fig, axes,
              "ELM decomposition scalar components (t_scalar, w_scalar) by layer",
              out_path)


# --- Option B: each series / own time-mean ---------------------------------
def plot_b_lignin_vs_product(al: Aligned, corr: pd.DataFrame, out_path: Path) -> None:
    """Option B, simplified: lignin and t_scalar x w_scalar each / own time-mean."""
    times = al.dates
    fig, axes = _panel_grid(len(al.layers))
    for li in range(len(al.layers)):
        ax = axes[li]
        ax.axhline(1.0, color="0.7", lw=0.6, ls=":")
        ax.plot(times, _mean_norm(al.lignin_mean[:, li]), color="tab:blue", lw=1.1,
                label="EFC-lignin / mean")
        ax.plot(times, _mean_norm(al.tw[:, li]), color="tab:green", lw=0.9,
                alpha=0.85, label="(t x w) / mean")
        ax.set_ylabel("ratio to mean", fontsize=7)
        ax.tick_params(labelsize=7)
        layer = int(al.layers[li])
        _annotate(ax, f"{_layer_label(al, li)}\nr(txw)={_r_str(corr, layer, 'tw_product')}")
        if li == 0:
            ax.legend(loc="upper left", fontsize=7, ncol=2, framealpha=0.85)
    _finalize(fig, axes,
              "EFC-lignin vs t_scalar x w_scalar (each / own time-mean) by layer",
              out_path)


def plot_b_components(al: Aligned, corr: pd.DataFrame, out_path: Path) -> None:
    """Option B companion: t_scalar and w_scalar each / own time-mean."""
    times = al.dates
    fig, axes = _panel_grid(len(al.layers))
    for li in range(len(al.layers)):
        ax = axes[li]
        ax.axhline(1.0, color="0.7", lw=0.6, ls=":")
        ax.plot(times, _mean_norm(al.t_scalar[:, li]), color="tab:red", lw=0.9,
                alpha=0.85, label="t_scalar / mean")
        ax.plot(times, _mean_norm(al.w_scalar[:, li]), color="tab:cyan", lw=0.9,
                alpha=0.85, label="w_scalar / mean")
        ax.set_ylabel("ratio to mean", fontsize=7)
        ax.tick_params(labelsize=7)
        layer = int(al.layers[li])
        _annotate(ax, f"{_layer_label(al, li)}\n"
                      f"r(t)={_r_str(corr, layer, 't_scalar')} "
                      f"r(w)={_r_str(corr, layer, 'w_scalar')}")
        if li == 0:
            ax.legend(loc="upper left", fontsize=7, ncol=2, framealpha=0.85)
    _finalize(fig, axes,
              "ELM scalar components (t_scalar, w_scalar) each / own time-mean by layer",
              out_path)


# ---------------------------------------------------------------------------
# NetCDF writer
# ---------------------------------------------------------------------------
def write_comparison_nc(al: Aligned, out_path: Path, case_name: str, run_dir: str) -> None:
    ds = xr.Dataset(
        data_vars=dict(
            lignin_mean=(("time", "soil_layer"), al.lignin_mean),
            lignin_q025=(("time", "soil_layer"), al.lignin_q025),
            lignin_q975=(("time", "soil_layer"), al.lignin_q975),
            lignin_mean_minmax=(("time", "soil_layer"),
                                np.column_stack([_minmax(al.lignin_mean[:, i])
                                                 for i in range(len(al.layers))])),
            t_scalar=(("time", "soil_layer"), al.t_scalar),
            w_scalar=(("time", "soil_layer"), al.w_scalar),
            tw_product=(("time", "soil_layer"), al.tw),
        ),
        coords=dict(
            time=("time", al.dates),
            soil_layer=("soil_layer", al.layers),
            soil_node_depth_cm=("soil_layer", al.depths_cm),
        ),
        attrs=dict(
            title="EFC-lignin vs ELM decomposition scalars (daily, active layers)",
            case_name=case_name,
            run_dir=str(run_dir),
            n_active_layers=int(N_ACTIVE_LAYERS),
            description=("t_scalar/w_scalar are ELM T_SCALAR/W_SCALAR daily means; "
                         "tw_product = t_scalar*w_scalar; lignin_mean_minmax is the "
                         "ensemble mean min-max normalized to [0,1] per layer."),
        ),
    )
    for v in ("t_scalar", "w_scalar", "tw_product"):
        ds[v].attrs["units"] = "1"
    ds.to_netcdf(out_path)
    ds.close()


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def generate_comparison(
    out_dir: str | Path,
    case_name: str,
    run_dir: str | Path,
    start_year: int,
    compare_dir: str | Path | None = None,
) -> dict:
    """Run the full EFC-lignin vs scalar comparison for one case attempt.

    Reads ``{case}_EFC_predictions.nc`` from ``out_dir`` and T_SCALAR/W_SCALAR
    from ``run_dir``; writes a comparison NetCDF, correlation CSV+JSON, and the
    Option A / Option B figures into ``compare_dir`` (default
    ``{out_dir}/scalar_comparison``). Returns a summary dict.
    """
    out_dir = Path(out_dir)
    compare_dir = (Path(compare_dir) if compare_dir is not None
                   else out_dir / "scalar_comparison")
    compare_dir.mkdir(parents=True, exist_ok=True)

    pred_nc = out_dir / f"{case_name}_EFC_predictions.nc"
    if not pred_nc.is_file():
        raise FileNotFoundError(f"Predictions NetCDF not found: {pred_nc}")

    scalars = read_scalars(run_dir, start_year)
    with xr.open_dataset(pred_nc) as pred_ds:
        if "lignin_mean" not in pred_ds.data_vars:
            raise KeyError("predictions NetCDF has no 'lignin_mean' variable")
        al = align(pred_ds, scalars)

    corr = correlations(al)

    nc_out = compare_dir / f"{case_name}_lignin_vs_scalars.nc"
    csv_out = compare_dir / f"{case_name}_lignin_scalar_correlations.csv"
    json_out = compare_dir / f"{case_name}_lignin_scalar_correlations.json"
    fig_a_lig = compare_dir / f"{case_name}_lignin_vs_product_optA_minmax_10layer.png"
    fig_a_cmp = compare_dir / f"{case_name}_scalar_components_optA_native_10layer.png"
    fig_b_lig = compare_dir / f"{case_name}_lignin_vs_product_optB_meannorm_10layer.png"
    fig_b_cmp = compare_dir / f"{case_name}_scalar_components_optB_meannorm_10layer.png"

    write_comparison_nc(al, nc_out, case_name, str(run_dir))
    corr.to_csv(csv_out, index=False)
    json_out.write_text(json.dumps({
        "case_name": case_name,
        "run_dir": str(run_dir),
        "n_active_layers": int(N_ACTIVE_LAYERS),
        "date_first": str(al.dates[0].date()),
        "date_last": str(al.dates[-1].date()),
        "n_days": int(len(al.dates)),
        "correlations": corr.to_dict(orient="records"),
    }, indent=2))
    plot_a_lignin_vs_product(al, corr, fig_a_lig)
    plot_a_components(al, corr, fig_a_cmp)
    plot_b_lignin_vs_product(al, corr, fig_b_lig)
    plot_b_components(al, corr, fig_b_cmp)

    figures = [fig_a_lig, fig_a_cmp, fig_b_lig, fig_b_cmp]
    print(f"[compare] wrote: {nc_out.name}, {csv_out.name}, {json_out.name}, "
          + ", ".join(f.name for f in figures))
    return {
        "compare_dir": str(compare_dir),
        "nc": str(nc_out),
        "csv": str(csv_out),
        "json": str(json_out),
        "figures": [str(f) for f in figures],
        "n_layers": int(len(al.layers)),
        "n_days": int(len(al.dates)),
    }
