"""Read-only authority for the reviewed 06C3-B combined raw population.

Active raw production still uses the executing checkout in ensemble_efc.identity.
This consumer verifies completed raw records against their *producing* revision.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .campaign import Campaign
from .combined import DRIVERS, digest
from .combined_raw import validate as validate_combined_raw

ACCEPTANCE_COMMIT = "223d6f195a7036e4038d829c32858010a651ea6f"
PRODUCER_COMMIT = "e05aca349428582e3016a314726a9c0dc882a5a3"
SUMMARY_RELATIVE = "log/06C3B_RAW_SUMMARY.json"
PRODUCER_FILES = ("elm/combined.py", "elm/combined_raw.py", "elm/features.py",
                  "elm/build.py", "elm/predict.py", "run_efc.py", "ensemble_efc.py")
SITES = ("ABBY", "JERC", "OSBS", "SOAP")
HANDOFF_SHA = "6bc84263e539284af605f363ab1b184bae80acbbff5346113c1f296c5bb84c8f"
NATIVE_SHA = "b04e2dfb57cdeb2f5654aec39409a2d0f57647be59e7dedb9f4b6c79ca4e6a77"


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _git_blob(repo: Path, revision: str, relative: str) -> bytes:
    return subprocess.check_output(["git", "show", f"{revision}:{relative}"], cwd=repo)


@dataclass(frozen=True)
class Authority:
    """Pinned review evidence; synthetic fixtures may supply their own authority."""

    summary_blob: bytes
    producer_hashes: dict[str, str]
    producer_commit: str
    sites: tuple[str, ...]
    members_per_site: int
    canonical_ids: bool = True

    @classmethod
    def reviewed(cls, repo: Path) -> "Authority":
        _require(subprocess.check_output(["git", "rev-parse", f"{ACCEPTANCE_COMMIT}^{{commit}}"],
                                         cwd=repo, text=True).strip() == ACCEPTANCE_COMMIT,
                 "accepted raw review revision is unavailable")
        hashes = {name: hashlib.sha256(_git_blob(repo, PRODUCER_COMMIT, name)).hexdigest()
                  for name in PRODUCER_FILES}
        return cls(_git_blob(repo, ACCEPTANCE_COMMIT, SUMMARY_RELATIVE), hashes,
                   PRODUCER_COMMIT, SITES, 1024)


@dataclass(frozen=True)
class AcceptedRaw:
    campaign: Campaign
    accepted_summary: Path
    raw_index: Path
    raw_attempt: Path
    summary: dict
    site_entry: dict
    site_summary: dict
    rows: tuple[dict, ...]
    authority: Authority
    repo: Path
    bundle_stat: tuple[int, int]

    @property
    def row_by_member(self) -> dict[str, dict]:
        return {row["member_id"]: row for row in self.rows}

    def raw_path(self, member: str) -> Path:
        return Path(self.row_by_member[member]["raw"])

    def expected_identity(self, member: str) -> dict:
        h = self.campaign.handoff
        assert h is not None
        source = h.member(member)
        files = [run / f"{name}.nc" for run in (source.spinup, source.historical)
                 for name in DRIVERS]
        source_stats = {str(f): [f.stat().st_size, f.stat().st_mtime_ns] for f in files}
        c = h.contract
        return {"input_mode": "two_segment", "site": h.site,
                "member_id": member, "sample_row": source.sample_row,
                "spinup_run_dir": str(source.spinup),
                "historical_run_dir": str(source.historical), "source_files": source_stats,
                "handoff_summary_sha256": h.summary_sha256,
                "site_handoff_sha256": h.site_sha256,
                "accepted_inventory_sha256": h.inventory_sha256,
                "config_sha256": c["source_config_sha256"],
                "surface_sha256": c["surface_sha256"],
                "neon_csv_sha256": c["neon_csv_sha256"],
                "physical_windows": c["source_windows"],
                "year_map": c["model_meteorology_synthetic_year_map"],
                "phase_slices": c["prediction_slices_zero_based_half_open"],
                "layers": c["active_decomposition_layer_indices_zero_based"],
                "manifest_sha256": self.summary["manifest_sha256"],
                "bundle_sha256_accepted": self.summary["lignin_bundle_sha256"],
                "bundle_stat": list(self.bundle_stat),
                "implementation_sha256": self.authority.producer_hashes,
                "attempt": str(self.raw_attempt)}

    def verify_member(self, member: str) -> dict:
        row = self.row_by_member[member]
        h = self.campaign.handoff
        assert h is not None
        source = h.member(member)
        raw = self.raw_path(member)
        try:
            record = json.loads(raw.with_suffix(".json").read_text())
            _require(record.get("state") == "completed", f"{h.site}/{member}: incomplete raw record")
            _require(record.get("identity") == self.expected_identity(member),
                     f"{h.site}/{member}: accepted producer/source identity mismatch")
            _require(record.get("producer") == self.site_summary["producer"],
                     f"{h.site}/{member}: raw producer revision/environment mismatch")
            details = validate_combined_raw(raw, member, h.contract, source.sample_row,
                                            source.spinup, source.historical)
            for key, value in details.items():
                _require(row.get(key) == value and record.get(key) == value,
                         f"{h.site}/{member}: raw {key} differs from accepted index/record")
            return {"site": h.site, "member_id": member, "sample_row": source.sample_row,
                    "raw": str(raw), "sha256": details["sha256"], "bytes": details["bytes"]}
        except Exception as exc:
            raise ValueError(f"{h.site}/{member}: {exc}") from exc


def load_accepted_raw(campaign: Campaign, accepted_summary: Path, raw_index: Path,
                      *, repo: Path | None = None,
                      authority: Authority | None = None) -> AcceptedRaw:
    """Verify immutable review/index metadata; verify_member opens each NetCDF."""
    _require(campaign.handoff is not None, "accepted raw requires a two-segment handoff")
    repo = (repo or Path(__file__).resolve().parents[1]).resolve()
    authority = authority or Authority.reviewed(repo)
    accepted_summary = Path(accepted_summary).resolve()
    raw_index = Path(raw_index).resolve()
    _require(accepted_summary.read_bytes() == authority.summary_blob,
             "accepted raw summary differs from the reviewed committed baseline")
    summary = json.loads(authority.summary_blob)
    _require(summary.get("status") == "technical_acceptance_met_owner_review_pending" and
             summary.get("producer_revision") == authority.producer_commit and
             summary.get("expected_total_members") == len(authority.sites) * authority.members_per_site and
             summary.get("members_completed") == summary["expected_total_members"] and
             summary.get("members_failed") == 0 and not summary.get("unresolved_failures") and
             summary.get("handoff_summary_sha256") == campaign.handoff.summary_sha256 and
             summary.get("source_summary_sha256") == NATIVE_SHA and
             [s.get("site") for s in summary.get("sites", [])] == list(authority.sites),
             "accepted raw closeout population/producer/handoff identity mismatch")
    _require(campaign.handoff.summary_sha256 == HANDOFF_SHA or not authority.canonical_ids,
             "accepted 06C3-A handoff SHA mismatch")
    _require(summary["raw_schema"] == {
        "calendar": "noleap", "start": campaign.start, "end": campaign.end,
        "days_per_member": campaign.handoff.contract["prediction_days"],
        "active_layers": campaign.layers,
        "spinup_slice": campaign.handoff.contract["prediction_slices_zero_based_half_open"]["spinup"],
        "historical_slice": campaign.handoff.contract["prediction_slices_zero_based_half_open"]["historical"],
        "statistics": ["lignin_mean", "lignin_median", "lignin_sd", "lignin_q025", "lignin_q975"]},
        "accepted raw calendar/phase schema mismatch")
    selected = None
    for site_entry in summary["sites"]:
        site = site_entry["site"]
        attempt = Path(site_entry["attempt"])
        index_path = Path(site_entry["raw_index_path"])
        summary_path = Path(site_entry["raw_summary_path"])
        _require(attempt.is_absolute() and index_path == attempt / "raw_result_index.json" and
                 summary_path == attempt / "raw_result_summary.json" and
                 digest(index_path) == site_entry["raw_index_sha256"] and
                 digest(summary_path) == site_entry["raw_summary_sha256"],
                 f"{site}: accepted raw index/summary path or SHA mismatch")
        site_summary = json.loads(summary_path.read_text())
        rows = json.loads(index_path.read_text())
        producer = site_summary.get("producer", {})
        _require(site_entry.get("members_expected") == authority.members_per_site and
                 site_entry.get("members_completed") == authority.members_per_site and
                 site_entry.get("members_failed") == 0 and
                 site_summary.get("site") == site and
                 site_summary.get("attempt") == str(attempt) and
                 site_summary.get("members_completed") == authority.members_per_site and
                 site_summary.get("members_failed") == 0 and
                 site_summary.get("index_sha256") == site_entry["raw_index_sha256"] and
                 site_summary.get("handoff_summary_sha256") == summary["handoff_summary_sha256"] and
                 site_summary.get("site_handoff_sha256") == site_entry["site_handoff_sha256"] and
                 site_summary.get("accepted_inventory_sha256") == site_entry["accepted_inventory_sha256"] and
                 site_summary.get("model") == {"manifest_sha256": summary["manifest_sha256"],
                                               "lignin_bundle_sha256": summary["lignin_bundle_sha256"]} and
                 producer.get("git_head_at_run") == authority.producer_commit and
                 producer.get("python_executable") == summary.get("interpreter") and
                 all(producer.get(key) == value for key, value in
                     summary.get("producer_environment", {}).items()) and
                 len(rows) == authority.members_per_site,
                 f"{site}: accepted raw site completion/model/producer mismatch")
        ids = []
        for ordinal, row in enumerate(rows, 1):
            member = row.get("member_id")
            _require(row.get("site") == site and row.get("sample_row") == ordinal and
                     row.get("state") == "completed" and
                     row.get("raw") == str(attempt / "raw" / str(member) / "lignin.nc") and
                     isinstance(row.get("sha256"), str) and len(row["sha256"]) == 64 and
                     (not authority.canonical_ids or member == f"g{ordinal:05d}"),
                     f"{site}: accepted raw row/order/path mismatch at {ordinal}")
            ids.append(member)
        _require(len(set(ids)) == len(ids), f"{site}: duplicate accepted raw member")
        _require(sum(row.get("bytes", 0) for row in rows) ==
                 site_summary.get("raw_bytes") == site_entry.get("raw_bytes"),
                 f"{site}: accepted raw byte count mismatch")
        if site == campaign.site:
            _require(raw_index == index_path and ids == campaign.ids and
                     site_entry["site_handoff_sha256"] == campaign.handoff.site_sha256 and
                     site_entry["accepted_inventory_sha256"] == campaign.handoff.inventory_sha256 and
                     site_entry["members_csv_sha256"] == digest(Path(campaign.handoff.contract["members_csv"])) and
                     all(site_entry[k] == campaign.handoff.contract[k] for k in
                         ("source_config", "source_config_sha256", "surface_file", "surface_sha256",
                          "neon_csv", "neon_csv_sha256")),
                     f"{site}: accepted raw index/handoff/config/static identity mismatch")
            selected = (site_entry, site_summary, tuple(rows), attempt)
    _require(selected is not None, f"{campaign.site}: site absent from accepted raw closeout")
    manifest = repo / "model_artifacts/cumulative70_bootstrap500/manifest.json"
    bundle = manifest.parent / "cumulative70_lignin_bootstrap500.joblib"
    _require(digest(manifest) == summary["manifest_sha256"] and
             digest(bundle) == summary["lignin_bundle_sha256"],
             "frozen model manifest/bundle differs from accepted raw producer")
    return AcceptedRaw(campaign, accepted_summary, raw_index, selected[3], summary,
                       selected[0], selected[1], selected[2], authority, repo,
                       (bundle.stat().st_size, bundle.stat().st_mtime_ns))
