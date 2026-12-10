"""Synthetic provider, immutable publication and manifest verification."""

import argparse
from datetime import datetime, timezone
from importlib.metadata import distributions
import json
from pathlib import Path
import platform
import tempfile

from .generator import ROOT, fingerprint, generate, load_config, normalize
from .schema import (COUNTS, GENERATOR_VERSION, NOTICE, TYPES, VERSION, canonical_json, file_hash,
                     key, read_csv, sha, write_csv)
from .validation import Finding, ValidationError, review_outliers, validate

BASELINE = ROOT / "data" / "baseline"
QA = ROOT / "data" / "qa"
DEFAULT_CONFIG = ROOT / "config" / "baseline.json"
MANIFEST = "manifest.json"


def inside(path):
    path = Path(path).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError("Path must remain inside the approved workspace")
    return path


def under(path, namespace):
    path = inside(path)
    if not path.is_relative_to(namespace):
        raise ValueError(f"Path must be under {namespace.relative_to(ROOT)}")
    return path


def issue(rule, table, expected, actual):
    return ValidationError([Finding(rule, table, (), expected, actual)])


def verify(path):
    """Require matching manifest, file set, SHA-256 hashes, schema and data identities."""
    path = inside(path)
    expected_files = {f"{t}.csv" for t in TYPES} | {MANIFEST}
    actual = {p.name for p in path.iterdir()}
    if actual != expected_files:
        raise issue("V01", "*", expected_files, actual)
    for name in expected_files:
        entry = path / name
        if not entry.is_file() or entry.resolve() != entry:
            raise issue("V16", name, "regular run-local file", "invalid file")
    try:
        manifest = json.loads((path / MANIFEST).read_text(encoding="utf-8"))
        config = normalize(manifest["config"])
        run_id = fingerprint(config)
        purpose = ("baseline" if path.is_relative_to(BASELINE) else
                   "qa" if path.is_relative_to(QA) else None)
        expected = {"data_origin": "synthetic", "dataset_version": VERSION, "scenario_id": "baseline",
                    "generator_version": GENERATOR_VERSION, "generation_run_id": run_id,
                    "config_sha256": sha(canonical_json(config)), "simulation_seed": config["seed"],
                    "notice": NOTICE, "purpose": purpose}
        stamp = datetime.fromisoformat(manifest["generated_at_utc"])
        if (stamp.utcoffset() is None or stamp.utcoffset().total_seconds() != 0 or
                not {"python", "platform", "packages"} <= manifest["environment"].keys()):
            raise ValueError("Invalid manifest execution metadata")
        if (purpose is None or path.name != run_id or any(manifest[k] != v for k, v in expected.items())
                or set(manifest["files"]) != expected_files - {MANIFEST}):
            raise ValueError("Manifest identity, provenance or file inventory mismatch")
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        raise issue("V15", MANIFEST, "valid run provenance", str(exc)) from exc
    tables = {}
    for table in TYPES:
        name = f"{table}.csv"
        entry = path / name
        digest = file_hash(entry)
        details = manifest["files"][name]
        if details != {"sha256": digest, "rows": COUNTS[table]}:
            raise issue("V15", table, {"sha256": digest, "rows": COUNTS[table]}, details)
        try:
            tables[table] = read_csv(entry, table)
        except (ValueError, UnicodeError, OSError) as exc:
            raise issue("V01", table, "canonical typed CSV", str(exc)) from exc
    rules = validate(tables, seed=config["seed"], run_id=run_id)
    return manifest, tables, rules


def publish(config, *, qa_location=None):
    config = normalize(config)
    run_id = fingerprint(config)
    if qa_location is None:
        namespace = under(BASELINE, BASELINE)
        default = load_config(inside(DEFAULT_CONFIG))
        if config != default or config["seed"] != 42:
            raise ValueError("Only the approved default seed-42 configuration may be published as baseline")
    else:
        namespace = under(qa_location, QA)
    target = under(namespace / run_id, namespace)
    if target != namespace / run_id:
        raise ValueError("Run directory cannot be a redirect")
    if target.exists():
        verify(target)
        return target

    tables = generate(config)
    validate(tables, seed=config["seed"], run_id=run_id)
    namespace.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".stage-", dir=namespace) as tmp:
        staged = Path(tmp) / run_id
        staged.mkdir()
        files = {}
        for table, rows in tables.items():
            name = f"{table}.csv"
            file = staged / name
            write_csv(file, table, rows)
            if (read_csv(file, table) != sorted(rows, key=lambda row: key(table, row))
                    or file.read_bytes().count(b"\r") or file.read_bytes().startswith(b"\xef\xbb\xbf")):
                raise issue("V01", table, "lossless canonical CSV", "serialization mismatch")
            files[name] = {"rows": len(rows), "sha256": file_hash(file)}
        manifest = dict(
            purpose="baseline" if qa_location is None else "qa", generation_run_id=run_id,
            data_origin="synthetic", scenario_id="baseline", dataset_version=VERSION,
            simulation_seed=config["seed"], generator_version=GENERATOR_VERSION,
            config_sha256=sha(canonical_json(config)), config=config, files=files, notice=NOTICE,
            generated_at_utc=datetime.now(timezone.utc).isoformat(),
            environment=dict(python=platform.python_version(), platform=platform.system() + " " + platform.machine(),
                             packages={d.metadata["Name"]: d.version for d in distributions()}),
        )
        (staged / MANIFEST).write_bytes(canonical_json(manifest) + b"\n")
        verify(staged)
        # Windows directory rename fails if the destination already exists.
        staged.rename(target)
    return target


def unit(field):
    if field.endswith(("rate", "share")) or field.startswith("poverty_incidence"):
        return "percent"
    if field.endswith(("_threshold", "_income", "_savings", "_expenditure", "_output", "_gdp")) or field == "gdp_per_capita":
        basis = "synthetic 2018 PHP" if field.startswith("real_") else "nominal PHP"
        if field == "gdp_per_capita":
            return f"{basis}/person"
        if field.endswith("_threshold"):
            return f"{basis}/person/year"
        if field.endswith(("_income", "_savings", "_expenditure")):
            return f"{basis}/family/year"
        return basis
    if "index" in field or field in ("annual_average_cpi", "gdp_deflator"):
        return "index (2018=100)"
    if field == "land_area_km2":
        return "synthetic km²"
    if field == "population_density":
        return "persons/km²"
    if field == "average_household_size":
        return "persons/household"
    if field == "household_count":
        return "households"
    if field in ("family_count", "poor_families"):
        return "families"
    if field.endswith("population") or field == "labor_force":
        return "persons"
    return None


class SyntheticProvider:
    def __init__(self, path):
        self._manifest, self._tables, _ = verify(path)
        self._notices = review_outliers(self._tables)

    @property
    def warnings(self):
        return self._notices

    @property
    def metadata(self):
        return dict(data_origin="synthetic", dataset_version=VERSION, notice=NOTICE,
                    generation_run_id=self._manifest["generation_run_id"],
                    simulation_seed=self._manifest["simulation_seed"], scenario_id="baseline",
                    geography=("province", "derived region"), years=(2015, 2025),
                    tables={t: dict(frequency=("monthly" if t == "inflation" else "static" if t == "geography" else "annual"),
                                    units={f: unit(f) for f in TYPES[t] if unit(f) is not None})
                            for t in TYPES})

    def records(self, table, *, geo_ids=None, years=None):
        """Return matching typed copies; unavailable tables/periods are not synthesized."""
        geo = None if geo_ids is None else set(geo_ids)
        year = None if years is None else set(years)
        return [dict(row) for row in self._tables.get(table, ())
                if (geo is None or row["geo_id"] in geo) and (year is None or row.get("year") in year)]


def main():
    parser = argparse.ArgumentParser(description="Generate or verify BSDA synthetic runs")
    parser.add_argument("mode", choices=("baseline", "qa", "verify"))
    parser.add_argument("location", nargs="?")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if (args.mode != "baseline") != (args.location is not None):
        parser.error("Provide a location only for qa or verify")
    if args.mode == "verify":
        path = inside(args.location)
    else:
        config = load_config(inside(DEFAULT_CONFIG))
        config["seed"] = args.seed
        path = publish(config, qa_location=args.location if args.mode == "qa" else None)
    manifest, tables, rules = verify(path)
    print(path.relative_to(ROOT))
    print(f"seed={manifest['simulation_seed']}; {len(tables)} tables; {sum(map(len, tables.values()))} rows")
    print("Checks:", ", ".join(rules))
    for filename, entry in sorted(manifest["files"].items()):
        print(f"{filename} {entry['rows']} {entry['sha256']}")


if __name__ == "__main__":
    main()
