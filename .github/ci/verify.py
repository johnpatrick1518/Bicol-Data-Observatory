"""Verify shipped bytes and read-only runtime before and after browser QA."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bsda.analytical_provider import AnalyticalProvider
from bsda.geography.display import load
from bsda.schema import COUNTS
from bsda.ui.services.geographic import DISPLAY_SHA256
from bsda.ui.services.lab import forecast_diagnostics
from bsda.ui.services.provinces import provider_key
from bsda.schema import NAMES


def main():
    manifest = json.loads((ROOT / "RELEASE_MANIFEST.json").read_bytes())
    tracked = set(subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().strip("\0").split("\0"))
    assert tracked == set(manifest["sha256"]) | {"RELEASE_MANIFEST.json"}
    for name, digest in manifest["sha256"].items():
        path = ROOT / name
        assert path.resolve() == path and hashlib.sha256(path.read_bytes()).hexdigest() == digest, name
    provider = AnalyticalProvider()
    for table, count in COUNTS.items():
        assert len(provider.query(table).records) == count, table
    collection, _, _ = load(DISPLAY_SHA256)
    assert len(collection["features"]) == 6
    for area in NAMES:
        for lead, expected in ((1, 24), (12, 13)):
            evidence, _, rows = forecast_diagnostics(provider_key(), area, lead)
            assert len([r for r in rows if r["split"] == "holdout"]) == 4 * expected
            assert len(evidence["projection"]) == 24
    print("Manifest, read-only provider, display geometry and all 14 area/horizon forecast diagnostics verified")


if __name__ == "__main__":
    main()
