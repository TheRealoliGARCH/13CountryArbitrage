#!/usr/bin/env python3
"""Audit the 13-country BIS coverage matrix without overstating time-series completeness."""
from __future__ import annotations
import argparse, csv, json
from collections import defaultdict
from pathlib import Path
try:
    from .country_panel import COUNTRIES, MODULE_ROLES
except ImportError:
    # Direct script execution places data_pipeline/ on sys.path, not the repo root.
    from country_panel import COUNTRIES, MODULE_ROLES

COVERAGE_FIELDS = [
    "module","country_code","country_name","country_role","series_rows",
    "numeric_observations","first_period","last_period","daily_observations",
    "monthly_observations","quarterly_observations","coverage_status"
]

def read_csv(path):
    with path.open("r",encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def audit(coverage_path: Path, normalized_coverage_path: Path, manifest_path: Path, outdir: Path):
    cells=read_csv(coverage_path)
    normalized=read_csv(normalized_coverage_path)
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    expected={(m,role,code) for m,roles in MODULE_ROLES.items() for role in roles for code in COUNTRIES}
    observed={(r["module"],r["country_role"],r["country_code"]) for r in cells}
    duplicates=len(cells)-len(observed)
    missing=sorted(expected-observed)
    unexpected=sorted(observed-expected)
    if duplicates or missing or unexpected:
        raise ValueError(f"Coverage matrix integrity failure: duplicates={duplicates}, missing={len(missing)}, unexpected={len(unexpected)}")
    if len(cells)!=130:
        raise ValueError(f"Expected 130 country-module-role cells, got {len(cells)}")

    for row in cells:
        for field in ("series_rows","numeric_observations","daily_observations","monthly_observations","quarterly_observations"):
            row[field]=int(row[field] or 0)
        freq_count=row["daily_observations"]+row["monthly_observations"]+row["quarterly_observations"]
        if freq_count != row["numeric_observations"]:
            raise ValueError(f"Frequency totals do not reconcile for {row['module']} {row['country_role']} {row['country_code']}")
        row["coverage_class"] = (
            "no_numeric_observations" if row["numeric_observations"]==0 else
            "mixed_frequency" if sum(x>0 for x in (row["daily_observations"],row["monthly_observations"],row["quarterly_observations"]))>1 else
            "daily_only" if row["daily_observations"] else
            "monthly_only" if row["monthly_observations"] else "quarterly_only"
        )
        row["coverage_warning"] = (
            "No numeric observations in selected BIS role" if row["numeric_observations"]==0 else
            "No matched series rows" if row["series_rows"]==0 else
            "Observed; temporal completeness and comparability not assessed"
        )

    summary=[]
    by_group=defaultdict(list)
    for r in cells: by_group[(r["module"],r["country_role"])].append(r)
    for (module,role),rows in sorted(by_group.items()):
        summary.append({
            "module":module,"country_role":role,"countries_in_universe":len(COUNTRIES),
            "countries_with_numeric_observations":sum(r["numeric_observations"]>0 for r in rows),
            "countries_without_numeric_observations":sum(r["numeric_observations"]==0 for r in rows),
            "matched_role_series_rows":sum(r["series_rows"] for r in rows),
            "country_role_observations":sum(r["numeric_observations"] for r in rows),
            "daily_observations":sum(r["daily_observations"] for r in rows),
            "monthly_observations":sum(r["monthly_observations"] for r in rows),
            "quarterly_observations":sum(r["quarterly_observations"] for r in rows),
            "frequency_profile":"+".join(k for k in ("daily","monthly","quarterly") if sum(r[k+"_observations"] for r in rows)>0) or "none"
        })

    outdir.mkdir(parents=True,exist_ok=True)
    with (outdir/"13_country_coverage_audit.csv").open("w",encoding="utf-8",newline="") as f:
        fields=COVERAGE_FIELDS+["coverage_class","coverage_warning"]
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(cells)
    summary_fields=list(summary[0]) if summary else []
    with (outdir/"13_country_module_role_summary.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=summary_fields);w.writeheader();w.writerows(summary)

    norm_by_module=defaultdict(list)
    for r in normalized: norm_by_module[r["module"]].append(r)
    audit_manifest={
        "classification":"coverage_and_frequency_screen_not_time_series_completeness_or_econometric_validation",
        "country_count":len(COUNTRIES),"expected_coverage_cells":len(expected),
        "observed_coverage_cells":len(cells),"duplicate_cells":duplicates,
        "missing_cells":len(missing),"unexpected_cells":len(unexpected),
        "module_role_groups":len(summary),
        "zero_numeric_observation_cells":sum(r["numeric_observations"]==0 for r in cells),
        "mixed_frequency_cells":sum(r["coverage_class"]=="mixed_frequency" for r in cells),
        "source_normalization_modules":sorted(manifest.get("modules",{})),
        "normalized_country_dimension_rows":len(normalized),
        "module_role_summary":summary,
        "limitations":[
            "Coverage means at least one numeric source observation exists; it does not measure expected-period missingness.",
            "The audit does not detect structural breaks, revisions, seasonal effects, unit changes, or series-definition changes.",
            "Frequency compatibility is screened at country-role cell level; individual series may have different frequencies and spans.",
            "First and last observed periods are descriptive bounds, not proof of continuous coverage.",
            "No three-country configuration is declared viable by this coverage audit alone."
        ]
    }
    (outdir/"13_country_coverage_audit.json").write_text(json.dumps(audit_manifest,indent=2)+"\n",encoding="utf-8")
    print(f"Audited {len(cells)} cells across {len(summary)} module-role groups; "
          f"{audit_manifest['zero_numeric_observation_cells']} cells have no numeric observations.")
    return audit_manifest

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input-dir",default="bis-normalized")
    p.add_argument("--output-dir",default="bis-audit")
    a=p.parse_args();src=Path(a.input_dir)
    audit(src/"13_country_coverage_matrix.csv",src/"country_coverage.csv",
          src/"normalization_manifest.json",Path(a.output_dir))

if __name__=="__main__": main()
