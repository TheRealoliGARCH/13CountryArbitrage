#!/usr/bin/env python3
"""Build BIS series catalogue and exact-dimension temporal-overlap screens."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
from collections import defaultdict
from pathlib import Path

try:
    from .country_panel import COUNTRIES, MODULE_ROLES
except ImportError:  # Support direct script execution from the repository root.
    from country_panel import COUNTRIES, MODULE_ROLES

OBSERVATION_FIELDS = {"COUNTRY_ROLE", "COUNTRY_CODE", "OBS_PERIOD", "OBS_FREQUENCY", "OBS_VALUE"}
FREQUENCIES = ("daily", "monthly", "quarterly")


def _canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(value):
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _read_rows(path: Path):
    with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as handle:
        yield from csv.DictReader(handle)


def collect_series(input_dir: Path):
    """Collect one record per country-role-specific dimension signature."""
    series = {}
    expected_files = 0
    for module, roles in sorted(MODULE_ROLES.items()):
        for role in roles:
            for code in COUNTRIES:
                path = input_dir / "country_panels" / module.lower() / role.lower() / f"{code.lower()}_long.csv.gz"
                if not path.exists():
                    raise FileNotFoundError(f"Missing country-role panel: {path}")
                expected_files += 1
                for row in _read_rows(path):
                    if row.get("COUNTRY_ROLE") != role or row.get("COUNTRY_CODE") != code:
                        raise ValueError(f"Panel identity mismatch in {path}: {row.get('COUNTRY_ROLE')}/{row.get('COUNTRY_CODE')}")
                    dimensions = {k: (v or "") for k, v in row.items() if k not in OBSERVATION_FIELDS}
                    identity = {"module": module, "country_role": role, "country_code": code,
                                "dimensions": dimensions}
                    series_id = _digest(identity)
                    # Exclude only the selected country dimension from the cross-country
                    # comparability signature; retain every other BIS dimension exactly.
                    comparable_dimensions = {k: v for k, v in dimensions.items() if k != role}
                    comparable_identity = {"module": module, "country_role": role,
                                           "dimensions": comparable_dimensions}
                    comparable_key = _digest(comparable_identity)
                    item = series.setdefault(series_id, {
                        "series_id": series_id, "comparability_key": comparable_key,
                        "module": module, "country_role": role, "country_code": code,
                        "country_name": COUNTRIES[code], "dimensions_json": _canonical_json(dimensions),
                        "dimension_count": len(dimensions), "observation_count": 0,
                        "periods": set(), "frequencies": set(),
                    })
                    if item["dimensions_json"] != _canonical_json(dimensions):
                        raise ValueError(f"Series hash collision or inconsistent dimensions: {series_id}")
                    period = (row.get("OBS_PERIOD") or "").strip()
                    frequency = (row.get("OBS_FREQUENCY") or "").strip().lower()
                    if not period:
                        raise ValueError(f"Empty observation period in {path}")
                    if frequency not in FREQUENCIES:
                        raise ValueError(f"Unsupported frequency {frequency!r} in {path}")
                    item["observation_count"] += 1
                    item["periods"].add(period)
                    item["frequencies"].add(frequency)

    catalogue = []
    for item in series.values():
        periods = sorted(item.pop("periods"))
        frequencies = sorted(item.pop("frequencies"))
        item.update({
            "frequency_profile": "+".join(frequencies),
            "frequency_count": len(frequencies),
            "frequency_consistency": "single_frequency" if len(frequencies) == 1 else "mixed_frequency",
            "first_period": periods[0] if periods else "",
            "last_period": periods[-1] if periods else "",
            "distinct_periods": len(periods),
            "missing_period_statistics": "not_computed_expected_calendar_not_defined",
            "periods_json": _canonical_json(periods),
        })
        catalogue.append(item)
    catalogue.sort(key=lambda x: (x["module"], x["country_role"], x["country_code"], x["series_id"]))
    return catalogue, expected_files


def build_comparability_and_overlap(catalogue):
    groups = defaultdict(list)
    for row in catalogue:
        groups[(row["module"], row["country_role"], row["comparability_key"])].append(row)

    comparability = []
    overlap = []
    for (module, role, key), rows in sorted(groups.items()):
        by_country = defaultdict(list)
        for row in rows:
            by_country[row["country_code"]].append(row)
        countries = sorted(by_country)
        frequency_profiles = sorted({r["frequency_profile"] for r in rows})
        comparability.append({
            "module": module, "country_role": role, "comparability_key": key,
            "country_count": len(countries), "countries": ";".join(countries),
            "series_count": len(rows),
            "one_series_per_country": "yes" if all(len(by_country[c]) == 1 for c in countries) else "no",
            "frequency_profiles": ";".join(frequency_profiles),
            "frequency_consistent_across_countries": "yes" if len(frequency_profiles) == 1 else "no",
            "dimension_match_basis": "exact_match_of_all_non_target_BIS_dimensions",
        })
        # Only compare a single series per country and a common frequency profile.
        if (len(countries) < 2 or any(len(by_country[c]) != 1 for c in countries)
                or len(frequency_profiles) != 1 or "+" in frequency_profiles[0]):
            continue
        period_sets = {c: set(json.loads(by_country[c][0]["periods_json"])) for c in countries}
        common = set.intersection(*(period_sets[c] for c in countries))
        union = set.union(*(period_sets[c] for c in countries))
        ordered = sorted(common)
        overlap.append({
            "module": module, "country_role": role, "comparability_key": key,
            "frequency_profile": frequency_profiles[0], "country_count": len(countries),
            "countries": ";".join(countries), "common_period_count": len(common),
            "common_first_period": ordered[0] if ordered else "",
            "common_last_period": ordered[-1] if ordered else "",
            "union_period_count": len(union),
            "common_to_union_ratio": f"{len(common)/len(union):.8f}" if union else "",
            "common_periods_json": _canonical_json(ordered),
            "overlap_status": "exact_period_intersection_computed_no_interpolation",
        })
    return comparability, overlap


def write_csv(path: Path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def build_catalogue(input_dir: Path, output_dir: Path):
    catalogue, panel_file_count = collect_series(input_dir)
    comparability, overlap = build_comparability_and_overlap(catalogue)
    output_dir.mkdir(parents=True, exist_ok=True)
    catalogue_fields = ["series_id", "comparability_key", "module", "country_role", "country_code",
        "country_name", "dimensions_json", "dimension_count", "observation_count", "distinct_periods",
        "frequency_profile", "frequency_count", "frequency_consistency", "first_period", "last_period",
        "missing_period_statistics", "periods_json"]
    comparability_fields = ["module", "country_role", "comparability_key", "country_count", "countries",
        "series_count", "one_series_per_country", "frequency_profiles",
        "frequency_consistent_across_countries", "dimension_match_basis"]
    overlap_fields = ["module", "country_role", "comparability_key", "frequency_profile", "country_count",
        "countries", "common_period_count", "common_first_period", "common_last_period",
        "union_period_count", "common_to_union_ratio", "common_periods_json", "overlap_status"]
    write_csv(output_dir / "13_country_series_catalog.csv", catalogue, catalogue_fields)
    write_csv(output_dir / "13_country_series_comparability.csv", comparability, comparability_fields)
    write_csv(output_dir / "13_country_temporal_overlap.csv", overlap, overlap_fields)
    manifest = {
        "classification": "series_inventory_and_exact_dimension_temporal_overlap_screen_not_econometric_validation",
        "country_panel_files_expected": panel_file_count,
        "series_count": len(catalogue),
        "comparability_groups": len(comparability),
        "temporal_overlap_groups": len(overlap),
        "identity": "SHA-256 of module, country role, country code, and all original non-observation BIS dimensions",
        "comparability": "Exact equality of all non-target BIS dimensions within module and country role; target country dimension is excluded",
        "temporal_overlap": "Intersection of observed period labels only; no interpolation, resampling, or frequency conversion",
        "limitations": [
            "Series identity is based on dimensions retained in the normalized BIS tables; source metadata not present there cannot be inferred.",
            "Exact non-target-dimension matching is a screening rule, not proof of economic equivalence or unit compatibility.",
            "Frequency consistency is reported explicitly; mixed-frequency series are not silently harmonized.",
            "Missing-period statistics are not computed because an expected observation calendar has not been specified.",
            "Observed first and last periods do not establish continuous coverage.",
            "No three-country configuration is ranked or declared viable in this stage.",
        ],
    }
    (output_dir / "13_country_series_catalog_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Catalogued {len(catalogue)} series from {panel_file_count} country-role panel files; "
          f"{len(comparability)} exact-dimension groups; {len(overlap)} temporal-overlap groups.")
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", default="bis-normalized")
    parser.add_argument("--output-dir", default="bis-series-catalog")
    args = parser.parse_args()
    build_catalogue(Path(args.input_dir), Path(args.output_dir))


if __name__ == "__main__":
    main()
