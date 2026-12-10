"""Gate H4: controlled, reproducible coverage simplification, never a repair."""

import argparse
import json
from itertools import combinations

import shapely
from shapely.geometry import Point, mapping

from ..schema import canonical_json, file_hash, sha
from . import boundaries as b

DIRECTORY = b.BASE / "display"
ASSET = "bicol-provinces-display-v1.geojson"
MANIFEST = "DISPLAY_MANIFEST_V1.json"
REFERENCE = "a481a1f225a1dc69ef0f23d2d0005a73571f0b378425ecd8e8e9586237bbbf27"
REFERENCE_MANIFEST = "7398cd31925176e6dc317ea533fc30f90700118fe87faa18f96a437bd8574d9b"
ATTRIBUTION = b.ATTRIBUTION.replace("geometry unchanged.", "display geometry simplified by BSDA.")
GAP_WIDTHS = (0, 0.000001, 0.00001)
TOLERANCES = (0.000025, 0.00005, 0.0001, 0.0002, 0.0004)
ISLANDS = {
    "Catanduanes": ("CAT", (124.215, 13.60)),
    "Masbate": ("MAS", (123.66, 12.32)),
    "Ticao": ("MAS", (123.72, 12.56)),
    "Burias": ("MAS", (123.1412, 12.9259)),
}


def coverage(geometries):
    return {str(w): bool(shapely.coverage_is_valid(list(geometries.values()), gap_width=w)) for w in GAP_WIDTHS}


def shared_edges(geometries):
    # DE-9IM checks exact line contacts without creating a huge intersection geometry.
    return {f"{a}/{z}": l.relate(r)[4] for (a, l), (z, r) in combinations(sorted(geometries.items()), 2)}


def islands(geometries):
    found = {(geo, i) for geo, xy in ISLANDS.values() for i, poly in enumerate(geometries[geo].geoms)
             if poly.contains(Point(*xy))}
    return len(found) == len(ISLANDS)


def load(expected_hash):
    _, cross, ref = b.pinned_inputs()
    manifest = json.loads((DIRECTORY / MANIFEST).read_bytes())
    path = DIRECTORY / ASSET
    payload = path.read_bytes()
    b.require(sha(payload) == expected_hash == manifest["derived_sha256"]
              and len(payload) == manifest["derived_bytes"] and manifest["derived_filename"] == ASSET
              and manifest["reference_sha256"] == REFERENCE and manifest["display_version"] == 1
              and all(manifest.get(k) == v for k, v in {**ref, "attribution": ATTRIBUTION}.items()),
              "Display provenance or digest mismatch")
    collection = json.loads(payload)
    geometries, counts = b.validate_collection(collection, cross)
    b.require(counts == manifest["derived_geometry"]
              and all(c["components"] == b.COUNTS[g] and c["interior_rings"] == 0 for g, c in counts.items())
              and all(coverage(geometries).values()) and islands(geometries), "Display validation failed")
    return collection, geometries, manifest


def sample(ring):
    coords = ring.coords
    n = len(coords) - 1
    return shapely.points([coords[i * n // min(48, n)] for i in range(min(48, n))])


def deviation(source, candidate):
    metrics = {}
    for geo, left in source.items():
        right = candidate[geo]
        worst = 0.0
        for a, z in zip(left.geoms, right.geoms, strict=True):
            b.require(len(a.interiors) == len(z.interiors) and a.intersects(z)
                      and a.relate_pattern(z, "2********"), f"{geo}: component or ring identity changed")
            for ring_a, ring_z in zip((a.exterior, *a.interiors), (z.exterior, *z.interiors), strict=True):
                worst = max(worst, max(shapely.distance(sample(ring_a), ring_z)),
                            max(shapely.distance(sample(ring_z), ring_a)))
        metrics[geo] = {"sampled_boundary_deviation_degrees": float(worst),
                        "signed_planar_area_change_percent": 100 * (right.area / left.area - 1)}
    return metrics


def candidate(collection, source, cross, tolerance, expected_edges):
    simplified = shapely.coverage_simplify(list(source.values()), tolerance)
    by_id = dict(zip(source, shapely.orient_polygons(simplified), strict=True))
    display = {**collection, "features": [
        {**feature, "geometry": mapping(by_id[feature["id"]])} for feature in collection["features"]]}
    payload = canonical_json(display) + b"\n"
    display = json.loads(payload)
    verified, counts = b.validate_collection(display, cross)
    b.require(all(c["components"] == b.COUNTS[g] and c["interior_rings"] == 0 for g, c in counts.items()),
              "Component or ring inventory changed")
    gaps, edges = coverage(verified), shared_edges(verified)
    same_edges, retains_islands = edges == expected_edges, islands(verified)
    b.require(all(gaps.values()) and same_edges and retains_islands,
              f"{len(payload)} bytes, SHA-256 {sha(payload)}; coverage={gaps}; "
              f"unchanged contacts={same_edges}; named islands retained={retains_islands}")
    return payload, {"tolerance_degrees": tolerance, "derived_bytes": len(payload), "derived_sha256": sha(payload),
                     "counts": counts, "coverage": gaps, "shared_boundary_dimensions": edges,
                     "deviation_by_province": deviation(source, verified)}


def experiment(write=False):
    collection, source, reference = b.load()
    b.require(reference["derived_sha256"] == REFERENCE and file_hash(b.PROCESSED / b.MANIFEST) == REFERENCE_MANIFEST,
              "Input is not the pinned reference")
    gaps, edges = coverage(source), shared_edges(source)
    print(json.dumps({"source_coverage": gaps, "source_shared_boundary_dimensions": edges}), flush=True)
    b.require(all(gaps.values()) and islands(source), "Source topology unsuitable; no simplification attempted")
    _, cross, _ = b.pinned_inputs()
    options = []
    for tolerance in TOLERANCES:
        try:
            payload, stats = candidate(collection, source, cross, tolerance, edges)
        except (ValueError, shapely.GEOSException) as exc:
            print(json.dumps({"tolerance_degrees": tolerance, "rejected": str(exc)}), flush=True)
            continue
        print(json.dumps(stats), flush=True)
        options.append((payload, stats))
    b.require(bool(options), "No validated display candidate")
    payload, stats = next((item for item in options if item[1]["derived_bytes"] <= 3_150_000),
                          min(options, key=lambda item: item[1]["derived_bytes"]))
    # Write only after a repeat run produces identical bytes and validates independently.
    repeat, _ = candidate(collection, source, cross, stats["tolerance_degrees"], edges)
    b.require(payload == repeat, "Display build is not deterministic")
    manifest = {**reference, **stats, "derived_filename": ASSET, "attribution": ATTRIBUTION,
                "reference_sha256": REFERENCE, "reference_manifest_sha256": REFERENCE_MANIFEST,
                "algorithm": "GEOS coverage_simplify; native WGS84 degrees, then RFC 7946 winding",
                "derived_geometry": stats["counts"], "display_version": 1,
                "transformations": ["Shared-boundary coverage simplification", "RFC 7946 winding",
                                    "Canonical JSON; no repair, reprojecting or rounding"],
                "shapely_version": shapely.__version__, "geos_version": shapely.geos_version_string}
    print(json.dumps({"selected": stats["tolerance_degrees"], "sha256": stats["derived_sha256"]}), flush=True)
    if write:
        DIRECTORY.mkdir(exist_ok=True)
        b.require(not (DIRECTORY / ASSET).exists() and not (DIRECTORY / MANIFEST).exists(), "Display already exists")
        with (DIRECTORY / ASSET).open("xb") as stream:
            stream.write(payload)
        with (DIRECTORY / MANIFEST).open("xb") as stream:
            stream.write(canonical_json(manifest) + b"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    experiment(parser.parse_args().write)
