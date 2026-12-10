# Gate H4 — Bicol display geometry

**Selected:** [`bicol-provinces-display-v1.geojson`](../../data/boundaries/display/bicol-provinces-display-v1.geojson), **1,116,991 bytes** uncompressed, 97.7% smaller than the verified reference. The dashboard uses this asset only after a map request. The full-resolution reference is unchanged.

## Source topology and method

The sole geometry input was Gate G’s 49,129,122-byte Bicol GeoJSON. Before simplification, six individually valid MultiPolygons passed `coverage_is_valid` with gap widths `0`, `0.000001°` and `0.00001°`, with no invalid edges at those widths. Exact line contacts were ALB–CAS (0.67933° planar length), ALB–SOR (0.68796°) and CAN–CAS (0.36985°); the other 12 pairings did not touch. There were no province-interior overlaps. These tests validate the existing coverage, not completeness against a national coastline or legal survey.

Shapely 2.1.2 / GEOS 3.13.1 simplified the six provinces jointly in native WGS84 degrees using `coverage_simplify`. Shared arcs were simplified together, not per province. The build preserved properties and WGS84 coordinates of retained vertices, oriented rings for RFC 7946, and serialized canonical JSON. It did not round, snap, reproject, repair, or discard components. The narrow-gap probes are stricter than exact edge matching; a flagged gap can occur between nearby disconnected components, not necessarily along an administrative boundary.

| Tolerance (°) | Bytes | Largest sampled boundary deviation (°) | Largest absolute provincial area change | Decision |
|---:|---:|---:|---:|---|
| 0 (reference) | 49,129,122 | 0 | 0 | Reference only |
| 0.000025 | 14,695,896 | 0.0000370714 | 0.000385% | Valid; over budget |
| 0.00005 | 8,255,277 | — | — | Rejected: 0.00001° gap probe |
| 0.0001 | 4,269,149 | — | — | Rejected: 0.00001° gap probe |
| 0.0002 | 2,162,215 | — | — | Rejected: 0.00001° gap probe |
| **0.0004** | **1,116,991** | **0.00151107** | **0.008844%** | **Selected** |

The three rejected candidates still passed exact coverage and the finer gap probe and retained the same contacts and named-island checks. No rejected candidate was written or repaired; deviation assessment was gated on validation. Tolerance is a simplification parameter, not a displacement bound. Deviation is a bidirectional maximum over up to 48 evenly indexed boundary vertices per ring and direction, measured to the corresponding opposite boundary; it is neither exhaustive nor geodesic. The largest sampled value is roughly 170 m at this latitude. Area change is computed in planar degree coordinates only; this is not a measurement of province land area.

## Preservation and provenance

All six IDs, all **401** components (ALB 16, CAN 52, CAS 131, CAT 101, MAS 67, SOR 34), and the **zero** source interior rings survived. Each corresponding polygon pair had interior intersection. Catanduanes, Masbate, Ticao and Burias remained separate components at Gate G's reference points. The selected coverage was valid at all three gap thresholds, retained all three exact line contacts, and had no interior overlaps. Exhaustive naming or verification of small islands against other sources was outside scope.

| Artifact | SHA-256 |
|---|---|
| National source, unchanged | `99ee15cfc487c2315de65b630afac1e83c25b3e249927772b3bdb019335b64c6` |
| Sole input, verified Bicol reference | `a481a1f225a1dc69ef0f23d2d0005a73571f0b378425ecd8e8e9586237bbbf27` |
| Gate G reference manifest | `7398cd31925176e6dc317ea533fc30f90700118fe87faa18f96a437bd8574d9b` |
| Display v1 | `664d8154e4430ee4a221b865f25367cad6909afc472e37583f27565c93e25f6a` |

Independent repeats reproduced the selected bytes. The [display manifest](../../data/boundaries/display/DISPLAY_MANIFEST_V1.json) records per-province deviations, geometry counts and lineage. Run `.\.venv\Scripts\python.exe -B -m bsda.geography.display` for a no-write repeat. `--write` is for the initial build only; it refuses to overwrite existing outputs.

Boundaries: geoBoundaries (William & Mary geoLab), based on NAMRIA, Philippine Statistics Authority and OCHA Philippines, `PHL-ADM2-2640588`, **2020** vintage, [CC BY 3.0 IGO](../../data/boundaries/LICENSE.txt). The dashboard identifies the BSDA simplification and applies the same 2020 boundaries to every synthetic period. Boundary licensing is independent of socioeconomic data provenance.
