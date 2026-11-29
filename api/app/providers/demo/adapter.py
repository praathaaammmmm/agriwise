"""Demo adapter. No network access. Constructed only in demo mode.

Reads fictional fixtures from api/fixtures/demo/. "Sample village" does not
exist, and every value is labelled "Fictional sample value – not from satellite
imagery" with provenance = demo, which nothing downstream may change.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

PROVENANCE = "demo"
LABEL = "Fictional sample value – not from satellite imagery"
FIXTURES_DIR = Path(__file__).resolve().parents[3] / "fixtures" / "demo"


class DemoAdapter:
    provider_id = "demo_adapter"
    provenance = PROVENANCE
    label = LABEL

    def __init__(self, fixtures_dir: Path = FIXTURES_DIR) -> None:
        villages = json.loads((fixtures_dir / "villages.json").read_text(encoding="utf-8"))
        observations = json.loads((fixtures_dir / "observations.json").read_text(encoding="utf-8"))
        self._villages = {v["village_id"]: v for v in villages["villages"]}
        self._observations = {o["village_id"]: o for o in observations["observations"]}
        for obs in self._observations.values():
            if obs.get("provenance") != PROVENANCE or obs.get("label") != LABEL:
                raise ValueError("Demo fixture observations must be labelled as fictional sample data.")

    def villages(self) -> list[dict]:
        return [copy.deepcopy(v) for v in self._villages.values()]

    def village(self, village_id: str) -> dict | None:
        v = self._villages.get(village_id)
        return copy.deepcopy(v) if v else None

    def observation_for(self, village_id: str) -> dict | None:
        obs = self._observations.get(village_id)
        return copy.deepcopy(obs) if obs else None
