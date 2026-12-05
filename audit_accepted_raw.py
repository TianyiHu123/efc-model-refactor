#!/usr/bin/env python
"""Audit reviewed combined raw EFC products without touching their attempts."""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

from elm.accepted_raw import load_accepted_raw
from elm.campaign import load_campaign
from elm.combined import digest

ROOT = Path(__file__).resolve().parent


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".partial.json")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--accepted-raw-summary", type=Path, required=True)
    parser.add_argument("--raw-index", type=Path, required=True)
    parser.add_argument("--attempt", type=Path, required=True,
                        help="separate audit output attempt; accepted raw remains read-only")
    parser.add_argument("--members", default="all")
    parser.add_argument("--member-index", type=int)
    args = parser.parse_args()
    campaign = load_campaign(args.campaign)
    population = load_accepted_raw(campaign, args.accepted_raw_summary, args.raw_index)
    attempt = args.attempt.expanduser().resolve()
    if (attempt == population.raw_attempt or population.raw_attempt in attempt.parents or
        attempt == ROOT or ROOT in attempt.parents):
        parser.error("audit attempt must be outside repository and accepted raw attempt")
    members = campaign.select(args.members, args.member_index)
    rows = []
    for member in members:
        try:
            rows.append(dict(population.verify_member(member), state="completed"))
        except Exception as exc:
            rows.append({"site": campaign.site, "member_id": member,
                         "state": "failed", "error": str(exc)})
    result = {"site": campaign.site, "members_declared": len(campaign.ids),
              "members_selected": len(members),
              "members_verified": sum(row["state"] == "completed" for row in rows),
              "accepted_raw_summary": str(population.accepted_summary),
              "accepted_raw_summary_sha256": digest(population.accepted_summary),
              "raw_index": str(population.raw_index),
              "raw_index_sha256": digest(population.raw_index),
              "raw_attempt": str(population.raw_attempt),
              "raw_producer_revision": population.authority.producer_commit,
              "raw_producer_implementation_sha256": population.authority.producer_hashes,
              "audit_revision": subprocess.check_output(["git", "rev-parse", "HEAD"],
                                                       cwd=ROOT, text=True).strip(),
              "audit_implementation_sha256": {
                  name: digest(ROOT / name) for name in
                  ("elm/accepted_raw.py", "audit_accepted_raw.py")},
              "git_status_porcelain": subprocess.check_output(
                  ["git", "status", "--porcelain"], cwd=ROOT, text=True).splitlines(),
              "python_executable": sys.executable,
              "python": platform.python_version(), "rows": rows}
    path = attempt / "accepted_raw_audit.json"
    if path.exists():
        parser.error(f"audit output already exists; use a fresh attempt: {path}")
    _write_json(path, result)
    if result["members_verified"] != len(members):
        raise SystemExit(f"{campaign.site}: accepted raw audit failed; see {path}")
    print(f"{campaign.site}: verified {len(members)}/{len(members)} accepted raw members; {path}")


if __name__ == "__main__":
    main()
