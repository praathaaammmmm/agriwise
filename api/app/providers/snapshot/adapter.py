"""Real-data mode: the operator snapshot for one approved demo area (PLAN.md 5d/5e).

Reads one validated JSON file at startup. No network. The area is an approximate 1.5 km
square around the public GeoNames point for Padhāna (ID 9978709); never a farmer's location.
"""

from __future__ import annotations

import copy
from pathlib import Path

from app.domain import area_snapshot

PROVIDER_ID = "operator_snapshot"
VILLAGE_ID = "padhana-9978709"


class SnapshotAdapter:
    provider_id = PROVIDER_ID

    def __init__(self, path: str) -> None:
        self.snapshot_path = Path(path)
        self.snapshot = area_snapshot.load(self.snapshot_path)  # raises SnapshotError; startup then fails clearly
        self._village = {
            "village_id": VILLAGE_ID,
            "name_en": "Padhāna area (approximate), Karnāl",
            "name_hi": "Padhāna इलाका (अनुमानित), करनाल",
            "aliases": [],
            # Short names for answer sentences ("an approximate area around Padhāna, Karnāl").
            "short_en": "Padhāna, Karnāl",
            "short_hi": "Padhāna (करनाल)",
            "area_note": "Approximate 1.5 km square around the GeoNames point; not an official boundary",
            "area_credit": "Village location: GeoNames (https://www.geonames.org/9978709/padhana.html), CC BY 4.0",
        }

    def satellite_image_path(self) -> Path | None:
        image = self.snapshot.get("sections", {}).get("satellite_image")
        if not image:
            return None
        path = self.snapshot_path.parent / image["file"]
        return path if path.is_file() else None

    def villages(self) -> list[dict]:
        return [copy.deepcopy(self._village)]

    def village(self, village_id: str) -> dict | None:
        return copy.deepcopy(self._village) if village_id == VILLAGE_ID else None
