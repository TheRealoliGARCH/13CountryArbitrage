#!/usr/bin/env python3
"""Profile BIS column-oriented bulk CSV ZIP archives without melting them."""
from __future__ import annotations
import argparse,csv,hashlib,json,os,platform,sys,time,urllib.request,zipfile,io
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
SOURCES={
"CBPOL":("WS_CBPOL_csv_col.zip","https://data.bis.org/static/bulk/WS_CBPOL_csv_col.zip"),
"EER":("WS_EER_csv_col.zip","https://data.bis.org/static/bulk/WS_EER_csv_col.zip"),
"TC":("WS_TC_csv_col.zip","https://data.bis.org/static/bulk/WS_TC_csv_col.zip"),
"CREDIT_GAP":("WS_CREDIT_GAP_csv_col.zip","https://data.bis.org/static/bulk/WS_CREDIT_GAP_csv_col.zip"),
"DSR":("WS_DSR_csv_col.zip","https://data.bis.org/static/bulk/WS_DSR_csv_col.zip"),
"LBS":("WS_LBS_D_PUB_csv_col.zip","https://data.bis.org/static/bulk/WS_LBS_D_PUB_csv_col.zip"),
"CBS":("WS_CBS_PUB_csv_col.zip","https://data.bis.org/static/bulk/WS_CBS_PUB_csv_col.zip")}
ISO2={"AU","AT","CA","DK","DE","LU","NL","NZ","NO","SG","SE","CH","US"}
def is_period_column(value):
    """Recognize BIS YYYY-MM, YYYY-MM-DD and YYYY-Qn headers without regex."""
    if not isinstance(value, str):
        return False
    parts = value.split("-")
    if len(parts) == 2:
        year, tail = parts
        return len(year) == 4 and year.isdigit() and (
            (len(tail) == 2 and tail.isdigit() and 1 <= int(tail) <= 12)
            or (tail.startswith("Q") and len(tail) == 2 and tail[1] in "1234")
        )
    if len(parts) == 3:
        year, month, day = parts
        if not (len(year) == 4 and year.isdigit() and len(month) == 2 and month.isdigit()
                and len(day) == 2 and day.isdigit()):
            return False
        try:
            from datetime import date
            date(int(year), int(month), int(day))
            return True
        except ValueError:
            return False
    return False
COUNTRY_FIELDS=("REF_AREA","BORROWERS_CTY","L_REP_CTY","L_CP_COUNTRY","L_PARENT_CTY")
def sha(path):
 h=hashlib.sha256()
 with path.open("rb") as f:
  for b in iter(lambda:f.read(1048576),b""):h.update(b)
 return h.hexdigest()
def get(url,target,timeout):
 t=time.perf_counter();req=urllib.request.Request(url,headers={"User-Agent":"13CountryArbitrage/1.1"})
 with urllib.request.urlopen(req,timeout=timeout) as r,target.open("wb") as out:
  status=getattr(r,"status",200);ctype=r.headers.get("Content-Type")
  while True:
   b=r.read(1048576)
   if not b:break
   out.write(b)
 if not zipfile.is_zipfile(target):
  target.unlink(missing_ok=True);raise RuntimeError("Response was not a ZIP: "+url)
 return {"url":url,"http_status":status,"content_type":ctype,"download_seconds":round(time.perf_counter()-t,6),"bytes":target.stat().st_size,"sha256":sha(target)}
def profile(z,member):
 t=time.perf_counter();nrows=0;cc=Counter();pop=Counter();numeric=Counter()
 with z.open(member) as raw:
  r=csv.DictReader(io.TextIOWrapper(raw,encoding="utf-8-sig",errors="replace",newline=""))
  cols=r.fieldnames or [];periods=[c for c in cols if is_period_column(c)]
  dims=[c for c in cols if c not in periods]
  for row in r:
   nrows+=1
   for field in COUNTRY_FIELDS:
    v=(row.get(field) or "").strip().upper()
    if v in ISO2:cc[(field,v)]+=1
   for p in periods:
    v=(row.get(p) or "").strip()
    if v:
     pop[p]+=1
     try:float(v.replace(",",""));numeric[p]+=1
     except ValueError:pass
  nonempty=[p for p in periods if pop[p]]
 return {"member":member,"bytes_uncompressed":z.getinfo(member).file_size,"rows":nrows,"column_count":len(cols),"dimension_columns":dims,"period_column_count":len(periods),"period_frequency_counts":{"daily":sum(len(x)==10 for x in periods),"monthly":sum(len(x)==7 for x in periods),"quarterly":sum("-Q" in x for x in periods)},"first_period_column":periods[0] if periods else None,"last_period_column":periods[-1] if periods else None,"first_nonempty_period_column":nonempty[0] if nonempty else None,"last_nonempty_period_column":nonempty[-1] if nonempty else None,"country_code_row_counts":{f"{k[0]}:{k[1]}":v for k,v in sorted(cc.items())},"populated_observation_cells":sum(pop.values()),"numeric_observation_cells":sum(numeric.values()),"profile_seconds":round(time.perf_counter()-t,6)}
def main():
 p=argparse.ArgumentParser();p.add_argument("--output-dir",default="bis-data");p.add_argument("--timeout",type=int,default=180);p.add_argument("--modules",nargs="*",choices=tuple(SOURCES),default=list(SOURCES));a=p.parse_args()
 root=Path(a.output_dir);raw=root/"raw";raw.mkdir(parents=True,exist_ok=True)
 m={"retrieved_at_utc":datetime.now(timezone.utc).isoformat(),"source":"BIS Data Portal bulk CSV column-oriented archives","format":"wide CSV with date/quarter columns","modules":{},"environment":{"python":sys.version,"platform":platform.platform(),"logical_cpus":os.cpu_count()},"classification":"source_acquisition_and_wide_schema_profile_not_panel_validation"}
 bad=[]
 for mod,(name,url) in SOURCES.items():
  if mod not in a.modules:continue
  target=raw/name
  try:
   meta=get(url,target,a.timeout)
   with zipfile.ZipFile(target) as z:
    members=z.namelist();profiles=[profile(z,n) for n in members if n.lower().endswith(".csv")]
   m["modules"][mod]={**meta,"archive_path":str(target),"archive_members":members,"csv_profiles":profiles,"status":"profiled" if profiles else "no_csv"}
   print(f"{mod}: {meta['bytes']} bytes; "+", ".join(f"{x['rows']} rows x {x['column_count']} columns; {x['period_column_count']} period columns" for x in profiles))
  except Exception as e:
   bad.append(mod);m["modules"][mod]={"url":url,"status":"failed","error":repr(e)};print(mod,"FAILED",e,file=sys.stderr)
 # Fail the workflow if the CSV schema was not actually recognized.
 for mod, result in m["modules"].items():
  if result.get("status") == "profiled":
   for item in result.get("csv_profiles", []):
    if item.get("period_column_count", 0) == 0:
     bad.append(mod)
     result["status"] = "schema_validation_failed"
     result["schema_error"] = "No date or quarter columns detected in CSV header"
    elif item.get("populated_observation_cells", 0) > 0 and item.get("numeric_observation_cells", 0) == 0:
     bad.append(mod)
     result["status"] = "schema_validation_failed"
     result["schema_error"] = "Date columns contain populated cells but no numeric observations"
 m["completed_modules"]=[k for k,v in m["modules"].items() if v.get("status")=="profiled"];m["failed_modules"]=sorted(set(bad))
 (root/"bis_acquisition_manifest.json").write_text(json.dumps(m,indent=2)+"\n",encoding="utf-8")
 if bad:raise SystemExit(1)
if __name__=="__main__":main()
