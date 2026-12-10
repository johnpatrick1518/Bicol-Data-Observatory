"""Build and independently verify versioned mirrors of the approved CSV baseline."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
from importlib.metadata import version
import json
from pathlib import Path
import platform
import struct
from tempfile import TemporaryDirectory

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from .provider import BASELINE, QA, inside, verify
from .schema import (COUNTS, KEYS, NOTICE, NULLABLE, REGION, TYPES, VERSION, canonical_json,
                     file_hash, key, sha)
from .storage_audit import audit
from .validation import Finding, ValidationError, validate

ROOT = Path(__file__).resolve().parents[1]
RUN_ID = "4187fcf33776f4f4daba5522fd81c1537ddffbb3c5d441e9deb339d2fb86b9b0"
SOURCE_MANIFEST_HASH = "17a9f623b2275a18c52f6818f1c44638694b21c3304b92dde91ed627d53dd1da"
SOURCE = BASELINE / RUN_ID
STORAGE_VERSION = "1"
PUBLISHED = ROOT / "data" / "storage" / "baseline" / RUN_ID / f"v{STORAGE_VERSION}"
QA_STORAGE = QA / "storage-d-rebuild"
DATABASE = "bsda_synthetic.duckdb"
MANIFEST = "storage_manifest.json"
PARQUET = {t: f"{t}_synthetic.parquet" for t in TYPES}
ARTIFACTS = {DATABASE, *PARQUET.values()}
SCOPES = ("regional", "provincial")


def require(ok, table, expected, actual, row_key=()):
    if not ok:
        raise ValidationError([Finding("V18", table, row_key, expected, actual)])


def source_snapshot():
    """Byte and modification-time snapshot of the accepted Gate C artifact set."""
    require(inside(SOURCE) == SOURCE, "source", "no path redirects", str(SOURCE))
    return {p.name: {"sha256": file_hash(p), "mtime_ns": p.stat().st_mtime_ns}
            for p in sorted(SOURCE.iterdir()) if p.is_file() and p.resolve() == p}


def source_evidence(snapshot):
    return {
        "generation_run_id": RUN_ID, "simulation_seed": 42, "scenario_id": "baseline",
        "dataset_version": VERSION, "data_origin": "synthetic",
        "path": SOURCE.relative_to(ROOT).as_posix(), "manifest_sha256": snapshot["manifest.json"]["sha256"],
        "csv_sha256": {f"{t}.csv": snapshot[f"{t}.csv"]["sha256"] for t in TYPES},
    }


def verified_source():
    before = source_snapshot()
    require(before.get("manifest.json", {}).get("sha256") == SOURCE_MANIFEST_HASH,
            "source", SOURCE_MANIFEST_HASH, before.get("manifest.json"))
    _, rows, _ = verify(SOURCE)
    require(source_snapshot() == before, "source", "unchanged during verification", "source changed")
    return before, rows


def types_for(column, kind):
    if kind is int:
        return (pa.int32(), "INTEGER") if column in ("year", "month") else (pa.int64(), "BIGINT")
    if kind is float:
        return pa.float64(), "DOUBLE"
    return pa.string(), "VARCHAR"


def foreign_key(table):
    return ("parent_geo_id" if table == "geography" else "geo_id", "geography.geo_id")


def arrow_schema(table):
    return pa.schema(
        [pa.field(f, types_for(f, kind)[0], nullable=f in NULLABLE[table]) for f, kind in TYPES[table].items()],
        metadata={b"bsda.primary_key": canonical_json(KEYS[table]),
                  b"bsda.foreign_key": canonical_json(foreign_key(table)),
                  b"bsda.dataset_version": VERSION.encode(), b"bsda.data_origin": b"synthetic"},
    )


def identifier(name):
    return '"' + name.replace('"', '""') + '"'


def table_ref(table, scope=None):
    # Only static identifiers, never input SQL.
    if table not in TYPES or scope not in (None, *SCOPES):
        raise ValueError("Unknown table or scope")
    return f"{identifier(scope or 'main')}.{identifier(table)}"


def key_order(table):
    return ", ".join(identifier(f) for f in KEYS[table])


def db_connect(path, *, read_only):
    config = {"autoinstall_known_extensions": "false", "autoload_known_extensions": "false"}
    if read_only:
        config["enable_external_access"] = "false"
    return duckdb.connect(str(path), read_only=read_only, config=config)


def create_database(path):
    with closing(db_connect(path / DATABASE, read_only=False)) as con:
        con.execute("BEGIN TRANSACTION")
        for scope in SCOPES:
            con.execute(f"CREATE SCHEMA {identifier(scope)}")
        for table, fields in TYPES.items():
            ref = table_ref(table)
            ddl = [f"{identifier(f)} {types_for(f, kind)[1]}" + ("" if f in NULLABLE[table] else " NOT NULL")
                   for f, kind in fields.items()]
            ddl.append(f"PRIMARY KEY ({key_order(table)})")
            if table != "geography":
                ddl.append('FOREIGN KEY ("geo_id") REFERENCES "main"."geography" ("geo_id")')
            # The geography parent self-link is checked in the source and mirrored records.
            con.execute(f"CREATE TABLE {ref} ({', '.join(ddl)})")
            con.execute(f"INSERT INTO {ref} SELECT * FROM read_parquet(?)", [str(path / PARQUET[table])])
            for scope, comparison in zip(SCOPES, ("=", "<>"), strict=True):
                con.execute(f"CREATE VIEW {table_ref(table, scope)} AS SELECT * FROM {ref} "
                            f"WHERE geo_id {comparison} '{REGION}'")
        con.execute("COMMIT")
        con.execute("CHECKPOINT")


def fetch_records(con, table, *, scope=None, where=(), parameters=()):
    columns = ", ".join(identifier(f) for f in TYPES[table])
    ref = table_ref(table, scope)
    filters = " WHERE " + " AND ".join(where) if where else ""
    result = con.execute(f"SELECT {columns} FROM {ref}{filters} ORDER BY {key_order(table)}", parameters)
    return [dict(zip(TYPES[table], row, strict=True)) for row in result.fetchall()]


def binary64(value):
    return struct.pack(">d", value).hex()


def compare(table, expected, actual, format_name):
    keys_expected = [key(table, row) for row in expected]
    keys_actual = [key(table, row) for row in actual]
    require(keys_expected == keys_actual, table, (format_name, keys_expected), keys_actual)
    for a, b in zip(expected, actual, strict=True):
        require(tuple(a) == tuple(b), table, tuple(a), tuple(b), key(table, a))
        for f, want in a.items():
            got = b[f]
            same = type(want) is type(got) and (
                binary64(want) == binary64(got) if type(want) is float else want == got)
            require(same, table, (format_name, f, want), got, key(table, a))


def logical_hash(table, rows):
    schema = [(f, types_for(f, kind)[1], f in NULLABLE[table]) for f, kind in TYPES[table].items()]
    values = [[binary64(row[f]) if type(row[f]) is float else row[f] for f in TYPES[table]]
              for row in sorted(rows, key=lambda row: key(table, row))]
    return sha(canonical_json({"schema": schema, "primary_key": KEYS[table], "rows": values}))


def check_database_schema(con):
    physical = con.execute("SELECT table_schema, table_name FROM information_schema.tables "
                           "WHERE table_type='BASE TABLE'").fetchall()
    require(set(physical) == {("main", t) for t in TYPES}, DATABASE, "nine main tables", physical)
    views = con.execute("SELECT schema_name, view_name FROM duckdb_views() "
                        "WHERE database_name=current_database() AND NOT internal AND NOT temporary").fetchall()
    require(set(views) == {(scope, t) for scope in SCOPES for t in TYPES}, DATABASE, "18 scoped views", views)
    for t, fields in TYPES.items():
        declared = con.execute(
            "SELECT column_name, data_type, is_nullable FROM information_schema.columns "
            "WHERE table_schema='main' AND table_name=? ORDER BY ordinal_position", [t]).fetchall()
        expected = [(f, types_for(f, kind)[1], "YES" if f in NULLABLE[t] else "NO") for f, kind in fields.items()]
        require(declared == expected, t, expected, declared)
        constraints = con.execute(
            "SELECT constraint_type, constraint_column_names, referenced_table, referenced_column_names "
            "FROM duckdb_constraints() WHERE schema_name='main' AND table_name=? "
            "AND constraint_type IN ('PRIMARY KEY', 'FOREIGN KEY')", [t]).fetchall()
        require([(cols) for kind, cols, _, _ in constraints if kind == "PRIMARY KEY"] == [list(KEYS[t])],
                t, KEYS[t], constraints)
        fks = [(cols, target, target_cols) for kind, cols, target, target_cols in constraints if kind == "FOREIGN KEY"]
        require(fks == ([] if t == "geography" else [(["geo_id"], "geography", ["geo_id"])]),
                t, foreign_key(t), fks)


def reconcile(path, source_rows):
    parquet_rows, db_rows, per_table = {}, {}, {}
    with closing(db_connect(path / DATABASE, read_only=True)) as con:
        check_database_schema(con)
        for table in TYPES:
            expected = source_rows[table]
            arrow = pq.read_table(path / PARQUET[table])
            schema = arrow_schema(table)
            require(arrow.schema.equals(schema, check_metadata=True), table, str(schema), str(arrow.schema))
            parquet_rows[table] = arrow.to_pylist()
            compare(table, expected, parquet_rows[table], "Parquet")
            db_rows[table] = fetch_records(con, table)
            compare(table, expected, db_rows[table], "DuckDB")
            for scope in SCOPES:
                scoped = [r for r in expected if (r["geo_id"] == REGION) == (scope == "regional")]
                compare(table, scoped, fetch_records(con, table, scope=scope), scope)
            hashes = {logical_hash(table, rows) for rows in (expected, parquet_rows[table], db_rows[table])}
            require(len(hashes) == 1, table, "one canonical logical hash", hashes)
            per_table[table] = {"rows": len(expected), "logical_sha256": hashes.pop()}
        audit(con)
    for rows in (parquet_rows, db_rows):
        validate(rows, seed=42, run_id=RUN_ID)
    return per_table


def dependency_versions():
    names = [line.split("==")[0] for line in (ROOT / "requirements-gate-d.txt").read_text().splitlines() if line]
    return {name: version(name) for name in (*names, "pip", "setuptools")}


def read_storage_manifest(path):
    path = inside(path)
    actual = {p.name for p in path.iterdir()}
    require(actual == ARTIFACTS | {MANIFEST}, "storage", ARTIFACTS | {MANIFEST}, actual)
    for name in actual:
        artifact = path / name
        require(artifact.is_file() and artifact.resolve() == artifact, name, "regular mirror file", str(artifact))
    manifest_path = path / MANIFEST
    raw = manifest_path.read_bytes()
    try:
        manifest = json.loads(raw)
        require(raw == canonical_json(manifest) + b"\n", MANIFEST, "canonical JSON", "noncanonical bytes")
        stamp = datetime.fromisoformat(manifest["created_at_utc"])
        env = manifest["environment"]
        env_status = (stamp.utcoffset() is not None and stamp.utcoffset().total_seconds() == 0
                      and all(isinstance(env[f], str) and env[f] for f in ("python", "platform"))
                      and isinstance(env["packages"], dict)
                      and all(isinstance(v, str) and v for v in env["packages"].values()))
    except (KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, ValidationError):
            raise
        raise ValidationError([Finding("V18", MANIFEST, (), "valid JSON and execution metadata", str(exc))]) from exc
    require(env_status, MANIFEST, "UTC timestamp and environment", "invalid execution metadata")
    require(manifest.get("storage_schema_version") == STORAGE_VERSION, MANIFEST, STORAGE_VERSION,
            manifest.get("storage_schema_version"))
    expected_files = {f: file_hash(path / f) for f in sorted(ARTIFACTS)}
    require(manifest.get("artifact_sha256") == expected_files, MANIFEST, expected_files, manifest.get("artifact_sha256"))
    return manifest


def verify_storage(path, *, source_bundle=None):
    path = inside(path)
    before, source_rows = verified_source() if source_bundle is None else source_bundle
    manifest = read_storage_manifest(path)
    expected = source_evidence(before)
    require(canonical_json(manifest.get("source")) == canonical_json(expected) and manifest.get("notice") == NOTICE, MANIFEST, expected,
            manifest.get("source"))
    expected_tables = reconcile(path, source_rows)
    require(manifest.get("tables") == expected_tables, MANIFEST, expected_tables, manifest.get("tables"))
    require(manifest.get("total_rows") == sum(COUNTS.values()), MANIFEST, sum(COUNTS.values()),
            manifest.get("total_rows"))
    require(source_snapshot() == before, "source", "unchanged source", "source changed")
    return manifest


def build_storage(destination, *, match_qa=False):
    """Validate a staged build, then rename without replacing existing artifacts."""
    destination = Path(destination).absolute()
    require(inside(destination) == destination, "destination", "no path redirects", str(destination))
    require(destination == PUBLISHED or destination.is_relative_to(QA), "destination",
            "approved final or QA location", str(destination))
    if destination == PUBLISHED and not match_qa:
        raise ValueError("Publication requires a validated independent QA build")
    if destination.exists():
        raise FileExistsError(destination)
    bundle = verified_source()
    before, rows = bundle
    qa = verify_storage(QA_STORAGE, source_bundle=bundle) if match_qa else None
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".d-") as temporary:
        staged = Path(temporary) / "mirror"
        staged.mkdir()
        for t, records in rows.items():
            pq.write_table(pa.Table.from_pylist(records, schema=arrow_schema(t)), staged / PARQUET[t],
                           version="1.0", compression="snappy")
        create_database(staged)
        tables = reconcile(staged, rows)
        manifest = {
            "storage_schema_version": STORAGE_VERSION, "source": source_evidence(before), "notice": NOTICE,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "environment": {"python": platform.python_version(), "platform": platform.platform(),
                            "packages": dependency_versions()},
            "tables": tables, "total_rows": sum(info["rows"] for info in tables.values()),
            "artifact_sha256": {f: file_hash(staged / f) for f in sorted(ARTIFACTS)},
        }
        (staged / MANIFEST).write_bytes(canonical_json(manifest) + b"\n")
        verify_storage(staged, source_bundle=bundle)
        if qa is not None:
            require(tables == qa["tables"], "storage", qa["tables"], tables)
        require(source_snapshot() == before, "source", "unchanged before publication", "source changed")
        # On the approved Windows environment directory rename fails if the destination exists.
        staged.rename(destination)
    require(source_snapshot() == before, "source", "unchanged after publication", "source changed")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("qa", "publish", "verify"))
    mode = parser.parse_args().mode
    if mode == "qa":
        path, manifest = QA_STORAGE, build_storage(QA_STORAGE)
    elif mode == "publish":
        path, manifest = PUBLISHED, build_storage(PUBLISHED, match_qa=True)
    else:
        path, manifest = PUBLISHED, verify_storage(PUBLISHED)
    print(f"{path.relative_to(ROOT)}: {manifest['total_rows']} rows, V18 mirror checks passed")
    for t, info in manifest["tables"].items():
        print(f"{t}: {info['rows']} rows; logical {info['logical_sha256']}")
    for artifact, digest in manifest["artifact_sha256"].items():
        print(f"{artifact}: {digest}")


if __name__ == "__main__":
    main()
