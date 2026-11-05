#!/usr/bin/env python3
"""Build country-filtered BIS long-form panels with explicit country roles."""
from __future__ import annotations
import argparse, csv, gzip, io, json, zipfile
from collections import defaultdict
from pathlib import Path
try:
    from .normalize_bis import period_frequency
except ImportError:
    from normalize_bis import period_frequency

COUNTRIES = {
    "AU":"Australia","AT":"Austria","CA":"Canada","DK":"Denmark",
    "DE":"Germany","FR":"France","IN":"India","LU":"Luxembourg",
    "NL":"Netherlands","NZ":"New Zealand","NO":"Norway","PK":"Pakistan",
    "RU":"Russia","SG":"Singapore","SE":"Sweden","CH":"Switzerland",
    "US":"United States",
}
MODULE_ROLES = {
    "CBPOL":["REF_AREA"], "EER":["REF_AREA"],
    "TC":["BORROWERS_CTY"], "CREDIT_GAP":["BORROWERS_CTY"],
    "DSR":["BORROWERS_CTY"],
    "LBS_D_PUB":["L_REP_CTY","L_CP_COUNTRY","L_PARENT_CTY"],
    "CBS_PUB":["L_REP_CTY","L_CP_COUNTRY"],
}

def build_panel(archive: Path, module: str, outdir: Path):
    roles=MODULE_ROLES[module]
    counts={(role,code):{"series_rows":0,"observations":0,
             "daily":0,"monthly":0,"quarterly":0,"periods":set()}
            for role in roles for code in COUNTRIES}
    writers={}; handles={}
    totals={"input_rows":0,"matched_series_rows":0,"output_observations":0,
            "populated_nonnumeric_cells":0}
    try:
        with zipfile.ZipFile(archive) as z:
            members=[n for n in z.namelist() if n.lower().endswith(".csv")]
            if len(members)!=1:
                raise RuntimeError(f"{archive.name}: expected one CSV member, found {len(members)}")
            with z.open(members[0]) as raw:
                reader=csv.DictReader(io.TextIOWrapper(raw,encoding="utf-8-sig",errors="replace",newline=""))
                fields=reader.fieldnames or []
                periods=[f for f in fields if period_frequency(f)]
                dims=[f for f in fields if f not in periods]
                for role in roles:
                    for code in COUNTRIES:
                        key=(role,code)
                        path=outdir/"country_panels"/module.lower()/role.lower()/f"{code.lower()}_long.csv.gz"
                        path.parent.mkdir(parents=True,exist_ok=True)
                        h=gzip.open(path,"wt",encoding="utf-8",newline="")
                        w=csv.DictWriter(h,fieldnames=dims+["COUNTRY_ROLE","COUNTRY_CODE","OBS_PERIOD","OBS_FREQUENCY","OBS_VALUE"])
                        w.writeheader()
                        handles[key]=h;writers[key]=w
                for row in reader:
                    totals["input_rows"]+=1
                    matches=[]
                    for role in roles:
                        code=(row.get(role) or "").strip().upper()
                        if code in COUNTRIES:
                            matches.append((role,code))
                    if not matches:
                        continue
                    totals["matched_series_rows"]+=len(matches)
                    for key in matches:
                        counts[key]["series_rows"]+=1
                    for period in periods:
                        raw_value=(row.get(period) or "").strip()
                        if not raw_value:
                            continue
                        try:
                            float(raw_value.replace(",",""))
                        except ValueError:
                            totals["populated_nonnumeric_cells"]+=1
                            continue
                        freq=period_frequency(period)
                        for role,code in matches:
                            key=(role,code); c=counts[key]
                            record={d:row.get(d,"") for d in dims}
                            record.update({"COUNTRY_ROLE":role,"COUNTRY_CODE":code,
                                "OBS_PERIOD":period,"OBS_FREQUENCY":freq,"OBS_VALUE":raw_value})
                            writers[key].writerow(record)
                            c["observations"]+=1;c[freq]+=1;c["periods"].add(period)
                            totals["output_observations"]+=1
    finally:
        for h in handles.values():
            h.close()
    rows=[]
    for (role,code),c in counts.items():
        ps=sorted(c["periods"])
        rows.append({"module":module,"country_code":code,"country_name":COUNTRIES[code],
            "country_role":role,"series_rows":c["series_rows"],
            "numeric_observations":c["observations"],
            "first_period":ps[0] if ps else "","last_period":ps[-1] if ps else "",
            "daily_observations":c["daily"],"monthly_observations":c["monthly"],
            "quarterly_observations":c["quarterly"],
            "coverage_status":"observed" if c["observations"] else "no_numeric_observations"})
    return totals,rows

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input-dir",default="bis-data/raw")
    p.add_argument("--output-dir",default="bis-normalized")
    a=p.parse_args()
    src=Path(a.input_dir);dst=Path(a.output_dir);dst.mkdir(parents=True,exist_ok=True)
    manifest={"classification":"country_filtered_source_observation_panels_not_econometric_panel",
        "country_universe":COUNTRIES,"module_country_roles":MODULE_ROLES,"modules":{},"coverage":[]}
    archives=sorted(src.glob("*.zip"))
    if len(archives)!=7:
        raise RuntimeError(f"Expected all seven BIS archives; found {len(archives)}")
    for archive in archives:
        module=archive.name.replace("WS_","").split("_csv_col")[0]
        if module not in MODULE_ROLES:
            raise RuntimeError(f"No country-role specification for module {module}")
        totals,coverage=build_panel(archive,module,dst)
        manifest["modules"][module]={**totals,"status":"country_filtered"}
        manifest["coverage"].extend(coverage)
        print(f"{module}: {totals['output_observations']:,} country-role observations; "
              f"{totals['matched_series_rows']:,} matched role-series rows")
    fields=["module","country_code","country_name","country_role","series_rows",
        "numeric_observations","first_period","last_period","daily_observations",
        "monthly_observations","quarterly_observations","coverage_status"]
    with (dst/"13_country_coverage_matrix.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(manifest["coverage"])
    (dst/"13_country_panel_manifest.json").write_text(json.dumps(manifest,indent=2)+"\\n",encoding="utf-8")
    print(f"Wrote {len(manifest['coverage'])} country-module-role coverage cells.")

if __name__=="__main__":
    main()
