"""The reviewed producer identity remains separate from a later consumer."""
from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import cftime
import numpy as np
import xarray as xr

from elm.accepted_raw import Authority, load_accepted_raw
from elm.campaign import Campaign
from elm.combined import Handoff, Member, digest
from elm.combined_raw import validate


class AcceptedRawTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / "repo"
        bundle_dir = self.repo / "model_artifacts/cumulative70_bootstrap500"
        bundle_dir.mkdir(parents=True)
        self.manifest = bundle_dir / "manifest.json"
        self.bundle = bundle_dir / "cumulative70_lignin_bootstrap500.joblib"
        self.bundle.write_bytes(b"fixed-model-fixture")
        self.manifest.write_text('{"bundles":[]}')
        self.attempt = self.root / "raw" / "operational" / "attempt1"
        self.index = self.attempt / "raw_result_index.json"
        self.site_summary_path = self.attempt / "raw_result_summary.json"
        self.accepted = self.root / "accepted-summary.json"
        self.csv = self.root / "members.csv"
        self.csv.write_text("fixture-inventory")
        self.members = tuple(Member(name, i, self.root / f"spin-{name}",
                                    self.root / f"hist-{name}")
                             for i, name in enumerate(("odd-17", "other-3"), 1))
        for source in self.members:
            for run in (source.spinup, source.historical):
                run.mkdir()
                for name in ("H2OSOI", "TSOI", "NPP"):
                    (run / f"{name}.nc").write_bytes(b"source-fixture")
        self.contract = {
            "site": "TEST", "control_case": "test-control",
            "prediction_calendar": ["2013-01-01", "2024-12-31"],
            "prediction_days": 4380,
            "active_decomposition_layer_indices_zero_based": list(range(10)),
            "levgrnd_m": (np.arange(1, 16, dtype=float) / 100).tolist(),
            "joint_reference_id": "TEST-joint-v1", "warmup_days": 365,
            "source_windows": {"spinup_predictor_slice": ["0205-01-01", "0211-01-01", 52560]},
            "model_meteorology_synthetic_year_map": [],
            "prediction_slices_zero_based_half_open": {"spinup": [0, 1825],
                                                         "historical": [1825, 4380]},
            "source_config": str(self.root / "cfg"), "source_config_sha256": "cfg",
            "surface_file": str(self.root / "surface"), "surface_sha256": "surface",
            "neon_csv": str(self.root / "neon"), "neon_csv_sha256": "neon",
            "members_csv": str(self.csv)}
        handoff = Handoff(self.root / "handoff-summary.json", "handoff", self.root / "site.json",
                          "sitehash", self.root / "accepted.jsonl", "inventoryhash", "TEST",
                          self.contract, self.members)
        self.campaign = Campaign(self.root / "campaign.json", "TEST-joint-v1", "TEST",
                                 "test-control", self.root / "cfg", self.root,
                                 tuple((m.member_id, m.historical) for m in self.members),
                                 "2013-01-01", "2024-12-31", 10,
                                 ("odd-17", "other-3"), (1, 10), handoff)
        dates = [cftime.DatetimeNoLeap(y, month, day) for y in range(2013, 2025)
                 for month, length in enumerate((31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31), 1)
                 for day in range(1, length + 1)]
        self.rows = []
        for ordinal, source in enumerate(self.members):
            mean = (1.0 + ordinal + np.arange(4380, dtype=float)[:, None] / 4380
                    + np.arange(10, dtype=float)[None, :] / 10)
            ds = xr.Dataset({
                "lignin_mean": (("time", "soil_layer"), mean),
                "lignin_median": (("time", "soil_layer"), mean.copy()),
                "lignin_sd": (("time", "soil_layer"), np.full_like(mean, .1)),
                "lignin_q025": (("time", "soil_layer"), mean - .1),
                "lignin_q975": (("time", "soil_layer"), mean + .1)},
                coords={"time": ("time", dates), "soil_layer": np.arange(1, 11),
                        "soil_node_depth_cm": ("soil_layer", np.asarray(self.contract["levgrnd_m"][:10]) * 100)},
                attrs={"input_mode": "two_segment", "site": "TEST", "member_id": source.member_id,
                       "sample_row": source.sample_row, "outcomes": "Lignin",
                       "control_case": "test-control", "planned_joint_reference_id": "TEST-joint-v1",
                       "warmup_days": 365, "source_config_sha256": "cfg",
                       "surface_sha256": "surface", "neon_csv_sha256": "neon",
                       "spinup_run_dir": str(source.spinup),
                       "historical_run_dir": str(source.historical),
                       "physical_windows_json": json.dumps(self.contract["source_windows"]),
                       "year_map_json": "[]",
                       "phase_slices_json": json.dumps(self.contract["prediction_slices_zero_based_half_open"]),
                       "all_source_depths_cm_json": json.dumps((np.asarray(self.contract["levgrnd_m"]) * 100).tolist())})
            ds.soil_node_depth_cm.attrs["units"] = "cm"
            ds.time.encoding.update(calendar="noleap", units="days since 2013-01-01 00:00:00")
            raw = self.attempt / "raw" / source.member_id / "lignin.nc"
            raw.parent.mkdir(parents=True)
            ds.to_netcdf(raw)
            details = validate(raw, source.member_id, self.contract, source.sample_row,
                               source.spinup, source.historical)
            self.rows.append({"site": "TEST", "member_id": source.member_id,
                              "sample_row": source.sample_row, "raw": str(raw),
                              "state": "completed", **details})
        self.producer = {"git_head_at_run": "old-producer", "python_executable": "/python",
                         "python": "3.11", "numpy": "1", "pandas": "2", "xarray": "3",
                         "scikit_learn": "4", "joblib": "5"}
        self.code_hashes = {"ensemble_efc.py": "a" * 64, "run_efc.py": "b" * 64}
        self._write_authority()
        population = self._load()
        for source in self.members:
            raw = population.raw_path(source.member_id)
            row = population.row_by_member[source.member_id]
            raw.with_suffix(".json").write_text(json.dumps({"state": "completed",
                "identity": population.expected_identity(source.member_id),
                "producer": self.producer,
                **{k: row[k] for k in ("sha256", "bytes", "days", "layers", "start", "end",
                    "spinup_min", "spinup_min_at", "spinup_max", "spinup_max_at",
                    "historical_min", "historical_min_at", "historical_max", "historical_max_at")}}))

    def _write_authority(self):
        self.index.write_text(json.dumps(self.rows))
        site_summary = {"site": "TEST", "attempt": str(self.attempt),
                        "members_completed": 2, "members_failed": 0,
                        "index_sha256": digest(self.index), "raw_bytes": sum(r["bytes"] for r in self.rows),
                        "handoff_summary_sha256": "handoff", "site_handoff_sha256": "sitehash",
                        "accepted_inventory_sha256": "inventoryhash", "producer": self.producer,
                        "model": {"manifest_sha256": digest(self.manifest),
                                  "lignin_bundle_sha256": digest(self.bundle)}}
        self.site_summary_path.write_text(json.dumps(site_summary))
        entry = {"site": "TEST", "attempt": str(self.attempt), "members_expected": 2,
                 "members_completed": 2, "members_failed": 0, "raw_bytes": site_summary["raw_bytes"],
                 "raw_index_path": str(self.index), "raw_index_sha256": digest(self.index),
                 "raw_summary_path": str(self.site_summary_path),
                 "raw_summary_sha256": digest(self.site_summary_path),
                 "site_handoff_sha256": "sitehash", "accepted_inventory_sha256": "inventoryhash",
                 "members_csv_sha256": digest(self.csv),
                 **{k: self.contract[k] for k in ("source_config", "source_config_sha256",
                    "surface_file", "surface_sha256", "neon_csv", "neon_csv_sha256")}}
        summary = {"status": "technical_acceptance_met_owner_review_pending",
                   "producer_revision": "old-producer", "expected_total_members": 2,
                   "members_completed": 2, "members_failed": 0, "unresolved_failures": [],
                   "handoff_summary_sha256": "handoff", "source_summary_sha256":
                   "b04e2dfb57cdeb2f5654aec39409a2d0f57647be59e7dedb9f4b6c79ca4e6a77",
                   "manifest_sha256": digest(self.manifest),
                   "lignin_bundle_sha256": digest(self.bundle),
                   "interpreter": "/python",
                   "producer_environment": {k: self.producer[k] for k in
                                            ("python", "numpy", "pandas", "xarray", "scikit_learn", "joblib")},
                   "raw_schema": {"calendar": "noleap", "start": "2013-01-01",
                                  "end": "2024-12-31", "days_per_member": 4380,
                                  "active_layers": 10, "spinup_slice": [0, 1825],
                                  "historical_slice": [1825, 4380],
                                  "statistics": ["lignin_mean", "lignin_median", "lignin_sd",
                                                 "lignin_q025", "lignin_q975"]},
                   "sites": [entry]}
        self.accepted.write_text(json.dumps(summary))
        self.authority = Authority(self.accepted.read_bytes(), self.code_hashes,
                                   "old-producer", ("TEST",), 2, canonical_ids=False)

    def _load(self):
        return load_accepted_raw(self.campaign, self.accepted, self.index,
                                 repo=self.repo, authority=self.authority)

    def test_reviewed_producer_survives_consumer_change(self):
        (self.repo / "ensemble_efc.py").write_text("new normalization coordinator")
        population = self._load()
        self.assertEqual([population.verify_member(m.member_id)["member_id"]
                          for m in self.members], ["odd-17", "other-3"])

    def test_audit_does_not_write_accepted_raw_inputs(self):
        watched = [self.index, self.site_summary_path, self.accepted]
        for source in self.members:
            raw = self.attempt / "raw" / source.member_id / "lignin.nc"
            watched.extend((raw, raw.with_suffix(".json")))
        before = {path: digest(path) for path in watched}
        population = self._load()
        for source in self.members:
            population.verify_member(source.member_id)
        self.assertEqual(before, {path: digest(path) for path in watched})

    def test_wrong_producer_hash_revision_completion_and_raw_bytes(self):
        population = self._load()
        raw = population.raw_path("odd-17")
        record_path = raw.with_suffix(".json")
        original = json.loads(record_path.read_text())
        changed = json.loads(record_path.read_text())
        changed["identity"]["implementation_sha256"]["ensemble_efc.py"] = "c" * 64
        record_path.write_text(json.dumps(changed))
        with self.assertRaisesRegex(ValueError, "producer/source identity"):
            population.verify_member("odd-17")
        changed = json.loads(json.dumps(original))
        changed["producer"]["git_head_at_run"] = "new-consumer"
        record_path.write_text(json.dumps(changed))
        with self.assertRaisesRegex(ValueError, "producer revision"):
            population.verify_member("odd-17")
        changed = json.loads(json.dumps(original)); changed["sha256"] = "wrong"
        record_path.write_text(json.dumps(changed))
        with self.assertRaisesRegex(ValueError, "raw sha256"):
            population.verify_member("odd-17")
        record_path.write_text(json.dumps(original))
        raw.write_bytes(raw.read_bytes() + b"altered")
        with self.assertRaisesRegex(ValueError, "raw sha256"):
            population.verify_member("odd-17")

    def test_wrong_index_order_site_row_and_incomplete_population(self):
        for mutation in ("order", "site", "row", "missing"):
            original = json.loads(self.index.read_text())
            rows = json.loads(json.dumps(original))
            if mutation == "order": rows.reverse()
            if mutation == "site": rows[0]["site"] = "WRONG"
            if mutation == "row": rows[0]["sample_row"] = 99
            if mutation == "missing": rows.pop()
            self.rows = rows
            self._write_authority()
            with self.subTest(mutation=mutation), self.assertRaisesRegex(ValueError,
                    "accepted raw row/order/path|accepted raw site completion"):
                self._load()
            self.rows = original
            self._write_authority()

    def test_index_summary_and_handoff_digest_mismatch(self):
        self.accepted.write_text(self.accepted.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "reviewed committed baseline"):
            self._load()
        self.accepted.write_bytes(self.authority.summary_blob)
        self.index.write_text(self.index.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "index/summary path or SHA"):
            self._load()
        self._write_authority()
        summary = json.loads(self.accepted.read_text())
        summary["sites"][0]["source_config_sha256"] = "wrong"
        self.accepted.write_text(json.dumps(summary))
        self.authority = replace(self.authority, summary_blob=self.accepted.read_bytes())
        with self.assertRaisesRegex(ValueError, "config/static identity"):
            self._load()

    def test_wrong_raw_schema_even_with_updated_checksums(self):
        population = self._load()
        raw = population.raw_path("odd-17")
        with xr.open_dataset(raw) as ds:
            changed = ds.load()
        changed.attrs["site"] = "WRONG"
        changed.to_netcdf(raw, mode="w")
        self.rows[0]["sha256"] = digest(raw)
        record_path = raw.with_suffix(".json")
        record = json.loads(record_path.read_text())
        record["sha256"] = self.rows[0]["sha256"]
        record["bytes"] = self.rows[0]["bytes"] = raw.stat().st_size
        record_path.write_text(json.dumps(record))
        self._write_authority()
        with self.assertRaisesRegex(ValueError, "wrong combined raw schema"):
            self._load().verify_member("odd-17")

    def test_wrong_planned_reference_even_with_updated_checksums(self):
        population = self._load()
        raw = population.raw_path("odd-17")
        with xr.open_dataset(raw) as ds:
            changed = ds.load()
        changed.attrs["planned_joint_reference_id"] = "wrong-reference"
        changed.to_netcdf(raw, mode="w")
        self.rows[0]["sha256"] = digest(raw)
        record_path = raw.with_suffix(".json")
        record = json.loads(record_path.read_text())
        record["sha256"] = self.rows[0]["sha256"]
        record["bytes"] = self.rows[0]["bytes"] = raw.stat().st_size
        record_path.write_text(json.dumps(record))
        self._write_authority()
        with self.assertRaisesRegex(ValueError, "wrong planned_joint_reference_id"):
            self._load().verify_member("odd-17")


if __name__ == "__main__":
    unittest.main()
