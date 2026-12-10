"""Verify, subset, and validate the pinned GeoJSON without changing its coordinates."""

import hashlib
import json
import math
from itertools import combinations
from pathlib import Path

import shapely
from shapely.geometry import shape
from shapely.validation import explain_validity

from ..schema import PROVINCES, canonical_json, file_hash, sha

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "data" / "boundaries"
PROCESSED = BASE / "processed"
GEOJSON = "bicol-provinces.geojson"
MANIFEST = "BOUNDARY_MANIFEST.json"
SOURCE_HASH = "99ee15cfc487c2315de65b630afac1e83c25b3e249927772b3bdb019335b64c6"
BOUNDARY_ID = "PHL-ADM2-2640588"
COUNTS = dict(zip(PROVINCES, (16, 52, 131, 101, 67, 34), strict=True))
VINTAGE_NOTICE = "2020 boundaries used for all simulated periods; historical boundary changes are not modeled."
ATTRIBUTION = ("Boundaries: geoBoundaries (William & Mary geoLab), from NAMRIA, Philippine Statistics Authority "
               "and OCHA Philippines; CC BY 3.0 IGO. Subset and BSDA identifiers added; geometry unchanged.")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pinned_inputs(base=BASE):
    files = {n: (base / n).read_bytes() for n in ("SOURCE_METADATA.json", "PROVINCE_CROSSWALK.json",
                                                  "ATTRIBUTION.md", "LICENSE.txt")}
    meta, cross = (json.loads(files[n]) for n in ("SOURCE_METADATA.json", "PROVINCE_CROSSWALK.json"))
    asset = meta["acquired_asset"]
    require(meta["boundary_id"] == cross["boundary_id"] == BOUNDARY_ID
            and meta["boundary_vintage"] == 2020
            and meta["license_url"] == "https://creativecommons.org/licenses/by/3.0/igo/"
            and asset["sha256"] == cross["source_sha256"] == SOURCE_HASH
            and asset["bytes"] == 444406710
            and asset["path_relative_to_boundary_directory"] == "raw/geoBoundaries-PHL-ADM2.geojson",
            "Unexpected boundary identity or format")
    rows = cross["provinces"]
    by_src = {row["shapeID"]: row for row in rows}
    require(len(rows) == len(by_src) == 6 and {r["geo_id"]: r["shapeName"] for r in rows} == PROVINCES
            and cross["excluded_bsda_ids"] == ["BICOL"], "Invalid province crosswalk")
    provenance = {
        "boundary_id": BOUNDARY_ID, "boundary_vintage": 2020, "release_date": "2023-07-05",
        "commit": meta["pinned_candidate"]["commit"], "source_url": meta["pinned_candidate"]["full_resolution_url"],
        "source_sha256": SOURCE_HASH, "source_bytes": asset["bytes"], "publisher": meta["publisher"],
        "upstream_sources": meta["upstream_sources"], "license_url": meta["license_url"],
        "license": meta["license"], "attribution": ATTRIBUTION, "vintage_notice": VINTAGE_NOTICE,
        "coordinate_system": "WGS84 longitude/latitude (RFC 7946)", "source_feature_count": 86,
        "publisher_feature_count": 87, "exhaustive_island_inventory_verified": False,
        "evidence_sha256": {k: sha(v) for k, v in files.items()},
    }
    return base / asset["path_relative_to_boundary_directory"], by_src, provenance


def verify_source(path):
    require(path.stat().st_size == 444406710, "National source size mismatch")
    with path.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == SOURCE_HASH, "National source SHA-256 mismatch")


def signed_area(ring):
    x, y = ring[0]
    return math.fsum((a-x)*(d-y) - (c-x)*(b-y) for (a, b), (c, d) in zip(ring, ring[1:])) / 2


def validate_geometry(raw, *, label="geometry", bicol=True, require_winding=True):
    require(raw["type"] in ("Polygon", "MultiPolygon"), f"{label}: must be Polygon/MultiPolygon")
    polygons = raw["coordinates"] if raw["type"] == "MultiPolygon" else [raw["coordinates"]]
    require(bool(polygons), f"{label}: empty geometry")
    holes = positions = wrong_winding = 0
    for polygon in polygons:
        require(bool(polygon), f"{label}: empty polygon")
        holes += len(polygon) - 1
        for i, ring in enumerate(polygon):
            require(len(ring) >= 4 and ring[0] == ring[-1], f"{label}: ring not closed or too short")
            for point in ring:
                require(len(point) == 2 and all(type(v) in (int, float) and math.isfinite(v) for v in point),
                        f"{label}: invalid coordinate")
                x, y = point
                require(-180 <= x <= 180 and -90 <= y <= 90 and (not bicol or (121 < x < 126 and 11 < y < 16)),
                        f"{label}: invalid longitude/latitude or geographic bounds")
            positions += len(ring)
            area = signed_area(ring)
            wrong_winding += (area < 0 if i == 0 else area > 0)
    geometry = shape(raw)
    require(not geometry.is_empty and geometry.is_valid, f"{label}: {explain_validity(geometry)}")
    if require_winding:
        require(wrong_winding == 0, f"{label}: winding is not RFC 7946 right-hand order")
    return geometry, {"type": raw["type"], "components": len(polygons), "interior_rings": holes,
                      "positions": positions, "opposite_winding_rings": wrong_winding}


def orient_coordinates(raw):
    """RFC 7946 orientation only; reverse winding in place, preserving all vertices."""
    polygons = raw["coordinates"] if raw["type"] == "MultiPolygon" else [raw["coordinates"]]
    for polygon in polygons:
        for i, ring in enumerate(polygon):
            area = signed_area(ring)
            if (i == 0 and area < 0) or (i > 0 and area > 0):
                ring.reverse()


def extract(path, crosswalk):
    """Read bounded lines and decode only the six matching feature objects."""
    selected, counts = {}, {}
    needles = {f'"shapeID":"{sid}"'.encode(): row for sid, row in crosswalk.items()}
    with path.open("rb") as stream:
        require(json.loads(stream.readline() + b"]}") == {"type": "FeatureCollection", "features": []},
                "Unexpected FeatureCollection framing")
        n = 0
        while line := stream.readline(72_000_000):
            require(len(line) < 72_000_000, "Source feature exceeds memory bound")
            if line == b"]}" or line == b"]}\n" or line == b"]}\r\n":
                break
            n += 1
            tail = line[-1024:]
            matches = [row for needle, row in needles.items() if needle in tail]
            if not matches:
                del line
                continue
            require(len(matches) == 1, "Conflicting source feature identifiers")
            selected_row = matches[0]
            feature = json.loads(line.strip().removesuffix(b","))
            del line
            props = feature["properties"]
            geo = selected_row["geo_id"]
            require(geo not in selected and feature["type"] == "Feature" and
                    all(props[k] == selected_row[k] for k in ("shapeID", "shapeName"))
                    and props["shapeGroup"] == "PHL" and props["shapeType"] == "ADM2",
                    f"{geo}: duplicate or mismatched pinned feature")
            raw = feature["geometry"]
            _, counts[geo] = validate_geometry(raw, label=geo, require_winding=False)
            require(counts[geo]["components"] == COUNTS[geo], f"{geo}: missing source components")
            orient_coordinates(raw)
            selected[geo] = {"type": "Feature", "id": geo, "properties": {**props, "geo_id": geo}, "geometry": raw}
        require(n == 86 and line.strip() == b"]}" and not stream.read(1), "Unexpected source length or framing")
    require(set(selected) == set(PROVINCES), "Missing provincial geometry")
    return {"type": "FeatureCollection", "features": [selected[k] for k in sorted(selected)]}, counts


def validate_collection(collection, crosswalk):
    require(collection["type"] == "FeatureCollection" and "crs" not in collection, "Expected RFC 7946 collection")
    index = {row["geo_id"]: row for row in crosswalk.values()}
    features, geometries, counts = {}, {}, {}
    for feature in collection["features"]:
        geo = feature["id"]
        require(geo in index and geo not in features and feature["type"] == "Feature",
                f"Unknown or duplicate feature: {geo}")
        p = feature["properties"]
        require(p["geo_id"] == geo and all(p[f] == index[geo][f] for f in ("shapeID", "shapeName"))
                and p["shapeGroup"] == "PHL" and p["shapeType"] == "ADM2", f"{geo}: crosswalk mismatch")
        geometries[geo], counts[geo] = validate_geometry(feature["geometry"], label=geo)
        features[geo] = feature
    require(set(features) == set(index), "Missing provincial geometry")
    for (a, left), (b, right) in combinations(geometries.items(), 2):
        require(not left.relate_pattern(right, "2********"), f"{a}/{b}: polygon interiors overlap")
    return geometries, counts


def build(output=PROCESSED):
    raw, cross, provenance = pinned_inputs()
    verify_source(raw)
    collection, before = extract(raw, cross)
    _, after = validate_collection(collection, cross)
    require(all({**x, "opposite_winding_rings": 0} == after[g] for g, x in before.items()),
            "Geometry processing did not preserve structure")
    payload = canonical_json(collection) + b"\n"
    manifest = {**provenance, "geos_version": shapely.geos_version_string, "derived_filename": GEOJSON,
                "derived_sha256": sha(payload), "derived_bytes": len(payload), "province_ids": sorted(PROVINCES),
                "source_geometry": before, "derived_geometry": after,
                "transformations": ["subset six provinces by pinned shapeID", "add BSDA identifiers",
                                    "normalize RFC 7946 ring order where needed; preserve all coordinates",
                                    "serialize canonical JSON; no repair, simplification or reprojection"]}
    output.mkdir(parents=True, exist_ok=True)
    require(not any(output.iterdir()), "Refusing to overwrite processed data")
    with (output / GEOJSON).open("xb") as stream:
        stream.write(payload)
    with (output / MANIFEST).open("xb") as stream:
        stream.write(canonical_json(manifest) + b"\n")
    return manifest


def load(output=PROCESSED):
    _, cross, provenance = pinned_inputs()
    manifest = json.loads((output / MANIFEST).read_bytes())
    require(all(manifest.get(k) == v for k, v in provenance.items()), "Boundary manifest provenance mismatch")
    path = output / GEOJSON
    require(manifest["derived_filename"] == GEOJSON and path.stat().st_size == manifest["derived_bytes"]
            and file_hash(path) == manifest["derived_sha256"], "Processed GeoJSON does not match manifest")
    collection = json.loads(path.read_bytes())
    geometries, counts = validate_collection(collection, cross)
    require(counts == manifest["derived_geometry"] and manifest["province_ids"] == sorted(PROVINCES)
            and all(v["components"] == COUNTS[g] for g, v in counts.items())
            and all({**v, "opposite_winding_rings": 0} == counts[g]
                    for g, v in manifest["source_geometry"].items())
            and set(manifest["source_geometry"]) == set(PROVINCES), "Boundary manifest geometry mismatch")
    return collection, geometries, manifest


if __name__ == "__main__":
    record = build()
    print(record["derived_bytes"], record["derived_sha256"], record["source_geometry"], flush=True)
