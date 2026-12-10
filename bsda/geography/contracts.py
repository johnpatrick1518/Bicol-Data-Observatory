"""Geographic results with separately auditable boundary provenance."""

from dataclasses import asdict, dataclass
from typing import Literal
import json


@dataclass(frozen=True)
class GeographicResult:
    status: Literal["ok", "partial", "unavailable"]
    reasons: tuple[str, ...]
    requested: dict
    returned: dict
    indicator: str
    unit: str | None
    price_basis: str | None
    data_provenance: dict
    boundary_provenance: dict
    records: tuple[dict, ...]

    def to_dict(self):
        return json.loads(json.dumps(asdict(self), allow_nan=False))
