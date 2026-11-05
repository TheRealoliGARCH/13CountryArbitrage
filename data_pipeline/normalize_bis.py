#!/usr/bin/env python3
"""Normalize BIS wide CSV archives into long-form, role-preserving tables."""
from __future__ import annotations
import argparse, csv, gzip, io, json, zipfile
from collections import defaultdict
from datetime import date
from pathlib import Path

COUNTRY_FIELDS=("REF_AREA","BORROWERS_CTY","L_REP_CTY","L_CP_COUNTRY","L_PARENT_CTY")

def period_frequency(value):
    """Return daily, monthly, quarterly, or None for a BIS period header."""
    if not isinstance(value,str):
        return None
    p=value.split("-")
    if len(p)==2:
        y,tail=p
        if len(y)!=4 or not y.isdigit():
            return None
        if len(tail)==2 and tail.isdigit() and 1<=int(tail)<=12:
            return "monthly"
        if tail in ("Q1","Q2","Q3","Q4"):
            return "quarterly"
        return None
    if len(p)==3:
        y,mo,dy=p
        if not (len(y)==4 and y.isdigit() and len(mo)==2 and mo.isdigit()
                and len(dy)==2 and dy.isdigit()):
            return None
        try:
            date(int(y),int(mo),int(dy))
            return "daily"
        except ValueError:
            return None
    return None

def normalize_member(archive_path:Path, member:str, output_path:Path, module:str):
    coverage=defaultdict(lambda:{"series_rows":0,"numeric_observation_cells":0,
                                  "first_period":None,"last_period":None,
                                  "frequency_counts":defaultdict(int)})
    totals={"input_rows":0,"output_observations":0,"populated_nonnumeric_cells":0,
            "period_columns":0,"period_frequency_counts":defaultdict(int)}
    with zipfile.ZipFile(archive_path) as z, z.open(member) as raw:
        reader=csv.DictReader(io.TextIOWrapper(raw,encoding="utf-8-sig",errors="replace",newline=""))
        fields=reader.fieldnames or []
        periods=[f for f in fields if period_frequency(f)]
        dims=[f for f in fields if f not in periods]
        totals["period_columns"]=len(periods)
        for p in periods:
            totals["period_frequency_counts"][period_frequency(p)]+=1
        output_path.parent.mkdir(parents=True,exist_ok=True)
        with gzip.open(output_path,"wt",encoding="utf-8",newline="") as out:
            writer=csv.DictWriter(out,fieldnames=dims+["OBS_PERIOD","OBS_FREQUENCY","OBS_VALUE"])
            writer.writeheader()
            for row in reader:
                totals["input_rows"]+=1
                country_values={}
                for field in COUNTRY_FIELDS:
                    value=(row.get(field) or "").strip().upper()
                    if value and value not in ("", "NA", "N/A"):
                        country_values[field]=value
                row_numeric=0
                for p in periods:
                    raw_value=(row.get(p) or "").strip()
                    if not raw_value:
                        continue
                    try:
                        value=float(raw_value.replace(",",""))
                    except ValueError:
                        totals["populated_nonnumeric_cells"]+=1
                        continue
                    freq=period_frequency(p)
                    record={d:row.get(d,"") for d in dims}
                    record.update({"OBS_PERIOD":p,"OBS_FREQUENCY":freq,"OBS_VALUE":raw_value})
                    writer.writerow(record)
                    totals["output_observations"]+=1
                    row_numeric+=1
                    for field,code in country_values.items():
                        key=(field,code)
                        c=coverage[key]
                        c["numeric_observation_cells"]+=1
                        c["frequency_counts"][freq]+=1
                        if c["first_period"] is None or p<c["first_period"]:
                            c["first_period"]=p
                        if c["last_period"] is None or p>c["last_period"]:
                            c["last_period"]=p
                for field,code in country_values.items():
                    coverage[(field,code)]["series_rows"]+=1
    cov=[]
    for (field,code),v in sorted(coverage.items()):
        cov.append({"module":module,"country_dimension":field,"country_code":code,
                    "series_rows":v["series_rows"],
                    "numeric_observation_cells":v["numeric_observation_cells"],
                    "first_period":v["first_period"],"last_period":v["last_period"],
                    "daily_observations":v["frequency_counts"].get("daily",0),
                    "monthly_observations":v["frequency_counts"].get("monthly",0),
                    "quarterly_observations":v["frequency_counts"].get("quarterly",0)})
    totals["period_frequency_counts"]=dict(totals["period_frequency_counts"])
    return totals,cov

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input-dir",default="bis-data/raw")
    p.add_argument("--output-dir",default="bis-normalized")
    a=p.parse_args()
    src=Path(a.input_dir); dst=Path(a.output_dir); dst.mkdir(parents=True,exist_ok=True)
    manifest={"classification":"normalized_long_form_source_observations_not_econometric_panel",
              "modules":{},"coverage":[]}
    for archive in sorted(src.glob("*.zip")):
        module=archive.name.replace("WS_","").split("_csv_col")[0]
        with zipfile.ZipFile(archive) as z:
            members=[n for n in z.namelist() if n.lower().endswith(".csv")]
            if len(members)!=1:
                raise RuntimeError(f"{archive.name}: expected one CSV member, found {len(members)}")
            member=members[0]
        output=dst/f"{module.lower()}_long.csv.gz"
        totals,coverage=normalize_member(archive,member,output,module)
        manifest["modules"][module]={**totals,"source_member":member,
             "output_file":output.name,"output_bytes":output.stat().st_size,
             "status":"normalized"}
        manifest["coverage"].extend(coverage)
        print(f"{module}: {totals['output_observations']:,} observations -> {output}")
    with (dst/"country_coverage.csv").open("w",encoding="utf-8",newline="") as f:
        fields=["module","country_dimension","country_code","series_rows",
                "numeric_observation_cells","first_period","last_period",
                "daily_observations","monthly_observations","quarterly_observations"]
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(manifest["coverage"])
    (dst/"normalization_manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    print("Wrote normalization manifest and country-role coverage table.")

if __name__=="__main__":
    main()
