#!/usr/bin/env python3
"""Audit BIS country-role panels and reconcile them to upstream normalization coverage."""
from __future__ import annotations
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

try:
    from .country_panel import COUNTRIES, MODULE_ROLES
except ImportError:
    from country_panel import COUNTRIES, MODULE_ROLES

COVERAGE_FIELDS = [
    "module", "country_code", "country_name", "country_role", "series_rows",
    "numeric_observations", "first_period", "last_period", "daily_observations",
    "monthly_observations", "quarterly_observations", "coverage_status",
]
COUNT_FIELDS = (
    "series_rows", "numeric_observations", "daily_observations",
    "monthly_observations", "quarterly_observations",
)
ROLE_TO_DIMENSION = {role: role for roles in MODULE_ROLES.values() for role in roles}


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _integer(row, field, context):
    try:
        value = int(row.get(field) or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid integer {field!r} in {context}: {row.get(field)!r}") from exc
    if value < 0:
        raise ValueError(f"Negative {field!r} in {context}: {value}")
    return value


def _period(value):
    return (value or "").strip()


def reconcile_upstream(cells, normalized):
    """Require every panel cell to match its normalized country-dimension aggregate."""
    upstream = {}
    relevant = {
        (module, ROLE_TO_DIMENSION[role], code)
        for module, roles in MODULE_ROLES.items()
        for role in roles
        for code in COUNTRIES
    }
    for row in normalized:
        key = (row.get("module", ""), row.get("country_dimension", ""), row.get("country_code", ""))
        if key not in relevant:
            continue
        if key in upstream:
            raise ValueError(f"Duplicate normalized coverage record: {key}")
        context = f"normalized coverage {key}"
        upstream[key] = {
            "series_rows": _integer(row, "series_rows", context),
            "numeric_observations": _integer(row, "numeric_observation_cells", context),
            "daily_observations": _integer(row, "daily_observations", context),
            "monthly_observations": _integer(row, "monthly_observations", context),
            "quarterly_observations": _integer(row, "quarterly_observations", context),
            "first_period": _period(row.get("first_period")),
            "last_period": _period(row.get("last_period")),
        }

    reconciled = 0
    for row in cells:
        key = (row["module"], ROLE_TO_DIMENSION[row["country_role"]], row["country_code"])
        source = upstream.get(key, {
            "series_rows": 0, "numeric_observations": 0,
            "daily_observations": 0, "monthly_observations": 0,
            "quarterly_observations": 0, "first_period": "", "last_period": "",
        })
        for field in COUNT_FIELDS:
            panel_value = row[field]
            if panel_value != source[field]:
                raise ValueError(
                    f"Upstream reconciliation failed for {key}: "
                    f"{field}: panel={panel_value}, normalized={source[field]}"
                )
        for field in ("first_period", "last_period"):
            panel_value = _period(row.get(field))
            if panel_value != source[field]:
                raise ValueError(
                    f"Upstream reconciliation failed for {key}: "
                    f"{field}: panel={panel_value!r}, normalized={source[field]!r}"
                )
        reconciled += 1
    return reconciled


def audit(coverage_path: Path, normalized_coverage_path: Path, manifest_path: Path, outdir: Path):
    cells = read_csv(coverage_path)
    normalized = read_csv(normalized_coverage_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    expected = {
        (module, role, code)
        for module, roles in MODULE_ROLES.items()
        for role in roles
        for code in COUNTRIES
    }
    observed = {(r["module"], r["country_role"], r["country_code"]) for r in cells}
    duplicates = len(cells) - len(observed)
    missing = sorted(expected - observed)
    unexpected = sorted(observed - expected)
    if duplicates or missing or unexpected:
        raise ValueError(
            f"Coverage matrix integrity failure: duplicates={duplicates}, "
            f"missing={len(missing)}, unexpected={len(unexpected)}"
        )
    if len(cells) != len(expected):
        raise ValueError(f"Expected {len(expected)} country-module-role cells, got {len(cells)}")

    for row in cells:
        for field in COUNT_FIELDS:
            row[field] = _integer(row, field, f"panel cell {(row['module'], row['country_role'], row['country_code'])}")
        frequency_total = sum(row[f] for f in (
            "daily_observations", "monthly_observations", "quarterly_observations"
        ))
        if frequency_total != row["numeric_observations"]:
            raise ValueError(
                f"Frequency totals do not reconcile for "
                f"{row['module']} {row['country_role']} {row['country_code']}"
            )
        row["first_period"] = _period(row.get("first_period"))
        row["last_period"] = _period(row.get("last_period"))
        row["coverage_class"] = (
            "no_numeric_observations" if row["numeric_observations"] == 0 else
            "mixed_frequency" if sum(row[f] > 0 for f in (
                "daily_observations", "monthly_observations", "quarterly_observations"
            )) > 1 else
            "daily_only" if row["daily_observations"] else
            "monthly_only" if row["monthly_observations"] else "quarterly_only"
        )
        row["coverage_warning"] = (
            "No numeric observations in selected BIS role" if row["numeric_observations"] == 0 else
            "No matched series rows" if row["series_rows"] == 0 else
            "Observed; temporal completeness and comparability not assessed"
        )

    reconciled_cells = reconcile_upstream(cells, normalized)

    grouped = defaultdict(list)
    for row in cells:
        grouped[(row["module"], row["country_role"])].append(row)
    summary = []
    for (module, role), rows in sorted(grouped.items()):
        summary.append({
            "module": module,
            "country_role": role,
            "countries_in_universe": len(COUNTRIES),
            "countries_with_numeric_observations": sum(r["numeric_observations"] > 0 for r in rows),
            "countries_without_numeric_observations": sum(r["numeric_observations"] == 0 for r in rows),
            "matched_role_series_rows": sum(r["series_rows"] for r in rows),
            "country_role_observations": sum(r["numeric_observations"] for r in rows),
            "daily_observations": sum(r["daily_observations"] for r in rows),
            "monthly_observations": sum(r["monthly_observations"] for r in rows),
            "quarterly_observations": sum(r["quarterly_observations"] for r in rows),
            "frequency_profile": "+".join(
                name for name in ("daily", "monthly", "quarterly")
                if sum(r[name + "_observations"] for r in rows) > 0
            ) or "none",
        })

    outdir.mkdir(parents=True, exist_ok=True)
    with (outdir / "13_country_coverage_audit.csv").open("w", encoding="utf-8", newline="") as handle:
        fields = COVERAGE_FIELDS + ["coverage_class", "coverage_warning"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(cells)
    summary_fields = list(summary[0]) if summary else []
    with (outdir / "13_country_module_role_summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=summary_fields)
        writer.writeheader()
        writer.writerows(summary)

    audit_manifest = {
        "classification": "coverage_and_frequency_screen_not_time_series_completeness_or_econometric_validation",
        "country_count": len(COUNTRIES),
        "expected_coverage_cells": len(expected),
        "observed_coverage_cells": len(cells),
        "duplicate_cells": duplicates,
        "missing_cells": len(missing),
        "unexpected_cells": len(unexpected),
        "module_role_groups": len(summary),
        "upstream_normalized_coverage_rows": len(normalized),
        "upstream_reconciled_cells": reconciled_cells,
        "zero_numeric_observation_cells": sum(r["numeric_observations"] == 0 for r in cells),
        "mixed_frequency_cells": sum(r["coverage_class"] == "mixed_frequency" for r in cells),
        "source_normalization_modules": sorted(manifest.get("modules", {})),
        "module_role_summary": summary,
        "limitations": [
            "Coverage means at least one numeric source observation exists; it does not measure expected-period missingness.",
            "The audit does not detect structural breaks, revisions, seasonal effects, unit changes, or series-definition changes.",
            "Frequency compatibility is screened at country-role cell level; individual series may have different frequencies and spans.",
            "First and last observed periods are descriptive bounds, not proof of continuous coverage.",
            "No three-country configuration is declared viable by this coverage audit alone.",
        ],
    }
    (outdir / "13_country_coverage_audit.json").write_text(
        json.dumps(audit_manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Audited {len(cells)} cells across {len(summary)} module-role groups; "
        f"{audit_manifest['zero_numeric_observation_cells']} cells have no numeric observations; "
        f"{reconciled_cells} cells reconciled upstream."
    )
    return audit_manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", default="bis-normalized")
    parser.add_argument("--output-dir", default="bis-audit")
    args = parser.parse_args()
    source = Path(args.input_dir)
    audit(
        source / "13_country_coverage_matrix.csv",
        source / "country_coverage.csv",
        source / "normalization_manifest.json",
        Path(args.output_dir),
    )


if __name__ == "__main__":
    main()
