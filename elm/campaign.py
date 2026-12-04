"""Small JSON campaign configuration and ordered member inventory."""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .config import load_case_config
from .combined import Handoff, load_handoff


def _required(data: dict, name: str):
    value = data.get(name)
    if value in (None, ""):
        raise ValueError(f"campaign missing required field {name!r}")
    return value


def _path(value: str, base: Path) -> Path:
    path = Path(value).expanduser()
    return (path if path.is_absolute() else base / path).resolve()


@dataclass(frozen=True)
class Campaign:
    path: Path
    reference_id: str
    site: str
    control_case: str
    elm_config: Path
    neon_csv_root: Path
    members: tuple[tuple[str, Path], ...]
    start: str
    end: str
    layers: int
    diagnostic_members: tuple[str, ...]
    diagnostic_layers: tuple[int, ...]
    handoff: Handoff | None = None

    @property
    def ids(self) -> list[str]:
        return [member for member, _ in self.members]

    def run_dir(self, member: str) -> Path:
        return dict(self.members)[member]

    def select(self, members: str = "all", index: int | None = None) -> list[str]:
        if index is not None:
            if members != "all":
                raise ValueError("--member-index and --members cannot be combined")
            if index < 0 or index >= len(self.members):
                raise ValueError(f"member index {index} out of range 0..{len(self.members)-1}")
            return [self.members[index][0]]
        chosen = self.ids if members == "all" else [m.strip() for m in members.split(",")]
        if not chosen or any(not m for m in chosen) or len(set(chosen)) != len(chosen):
            raise ValueError("empty or duplicate selected member IDs")
        unknown = set(chosen) - set(self.ids)
        if unknown:
            raise ValueError(f"unknown selected members: {sorted(unknown)}")
        return chosen


def load_campaign(path: str | Path) -> Campaign:
    path = Path(path).expanduser().resolve()
    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        raise ValueError("campaign JSON must be an object")
    base = path.parent
    if data.get("input_mode") == "two_segment":
        summary = _path(_required(data, "handoff_summary"), base)
        handoff = load_handoff(summary, str(_required(data, "site")))
        contract = handoff.contract
        members = tuple((m.member_id, m.historical) for m in handoff.members)
        return Campaign(path, contract["joint_reference_id"], handoff.site,
                        contract["control_case"], Path(contract["source_config"]),
                        Path(contract["neon_csv"]).parent, members,
                        *contract["prediction_calendar"],
                        len(contract["active_decomposition_layer_indices_zero_based"]),
                        (members[0][0], members[len(members)//2][0], members[-1][0]),
                        (1, len(contract["active_decomposition_layer_indices_zero_based"])),
                        handoff)
    if data.get("input_mode", "historical") != "historical":
        raise ValueError("unknown campaign input_mode")
    elm_config = _path(_required(data, "elm_config"), base)
    neon = _path(_required(data, "neon_csv_root"), base)
    inventory = _path(_required(data, "member_inventory"), base)
    cfg = load_case_config(elm_config)
    site = str(_required(data, "site"))
    control_case = str(_required(data, "control_case"))
    if site != cfg.site or control_case != cfg.case_name:
        raise ValueError(f"campaign site/control_case {site}/{control_case} differs from ELM cfg {cfg.site}/{cfg.case_name}")
    if inventory.suffix.lower() == ".json":
        rows = json.loads(inventory.read_text())
    elif inventory.suffix.lower() == ".csv":
        with inventory.open(newline="") as f:
            rows = list(csv.DictReader(f))
    else:
        raise ValueError("member_inventory must be JSON or CSV")
    if not isinstance(rows, list) or not rows:
        raise ValueError("member inventory must be a nonempty array/table")
    members = []
    for row in rows:
        member = str(_required(row, "member_id"))
        if member in (".", "..") or "/" in member or "\\" in member:
            raise ValueError(f"invalid member ID for output path: {member!r}")
        members.append((member, _path(_required(row, "run_dir"), inventory.parent)))
    ids = [m for m, _ in members]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate member_id in inventory")
    start = pd.Timestamp(_required(data, "prediction_start"))
    end = pd.Timestamp(_required(data, "prediction_end"))
    if start > end or start.strftime("%Y-%m-%d") != str(data["prediction_start"]) or end.strftime("%Y-%m-%d") != str(data["prediction_end"]):
        raise ValueError("prediction dates must be ordered YYYY-MM-DD dates")
    if (start.month, start.day) == (2, 29) or (end.month, end.day) == (2, 29):
        raise ValueError("prediction endpoints cannot be February 29 on noleap calendar")
    layers = int(_required(data, "active_layers"))
    if layers < 1:
        raise ValueError("active_layers must be positive")
    diag_members = tuple(data.get("diagnostic_members") or [ids[i] for i in sorted(set([0, (len(ids)-1)//2, len(ids)-1]))])
    if any(m not in ids for m in diag_members) or len(set(diag_members)) != len(diag_members):
        raise ValueError("diagnostic_members must be distinct declared IDs")
    diag_layers = tuple(int(x) for x in (data.get("diagnostic_layers") or sorted(set([1, layers]))))
    if any(x < 1 or x > layers for x in diag_layers) or len(set(diag_layers)) != len(diag_layers):
        raise ValueError("diagnostic_layers must be distinct active layer IDs")
    return Campaign(path, str(_required(data, "reference_id")), site, control_case,
                    elm_config, neon, tuple(members), str(start.date()), str(end.date()),
                    layers, diag_members, diag_layers)
