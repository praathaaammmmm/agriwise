"""Evidence sufficiency checks.

UNVALIDATED: these thresholds are placeholder settings, not approved rules
(PLAN.md decision log). They must be validated before any real-data use.
No greenness categories exist; none may be added until validated.
"""

from __future__ import annotations

THRESHOLDS_UNVALIDATED = True
MAX_CLOUD_FRACTION = 0.30      # unvalidated placeholder
MIN_VALID_PIXEL_FRACTION = 0.60  # unvalidated placeholder


def insufficiency_reasons(observation: dict) -> list[str]:
    reasons = []
    if observation["cloud_fraction"] > MAX_CLOUD_FRACTION:
        reasons.append("CLOUDY")
    if observation["valid_pixel_fraction"] < MIN_VALID_PIXEL_FRACTION:
        reasons.append("LOW_COVERAGE")
    return reasons
