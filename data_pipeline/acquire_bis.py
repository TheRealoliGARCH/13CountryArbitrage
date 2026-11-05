#!/usr/bin/env python3
"""Acquire and profile official BIS bulk CSV archives; no econometric transformation."""
from __future__ import annotations
import argparse, csv, hashlib, json, os, platform, sys, time, urllib.request, zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

SOURCES = {
 "CBPOL": ("WS_CBPOL_csv_col.zip", "https://data.bis.org/static/bulk/WS_CBPOL_csv_col.zip"),
 "EER": ("WS_EER_csv_col.zip", "https://data.bis.org/static/bulk/WS_EER_csv_col.zip"),
 "TC": ("WS_TC_csv_col.zip", "https://data.bis.org/static/bulk/WS_TC_csv_col.zip"),
 "CREDIT_GAP": ("WS_CREDIT_GAP_csv_col.zip", "https://data.bis.org/static/bulk/WS_CREDIT_GAP_csv_col.zip"),
 "DSR": ("WS_DSR_csv_col.zip", "https://data.bis.org/static/bulk/WS_DSR_csv_col.zip"),
 "LBS": ("WS_LBS_D_PUB_csv_col.zip", "https://data.bis.org/static/bulk/WS_LBS_D_PUB_csv_col.zip"),
 "CBS": ("WS_CBS_PUB_csv_col.zip", "https://data.bis.org/static/bulk/WS_CBS_PUB_csv_col.zip"),
}
COUNTRIES = {"AUS","AUT","CAN","DNK","DEU","LUX","NLD","NZL","NOR","SGP","SWE","CHE","USA","AU","AT","CA","DK","DE","LU","NL","NZ","NO","SG","SE","CH","US"}

def sha256_file(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1048576),b""): h.update(block)
    return h.hexdigest()

def download(url,target,timeout):
    started=time.perf_counter()
    req=urllib.request.Request(url,headers={"User-Agent":"13CountryArbitrage/1.0 research pipeline"})
    with urllib.request.urlopen(req,timeout=timeout) as response,target.open("wb") as out:
        status=getattr(response,"status",200); content_type=response.headers.get("Content-Type")
        while True:
            block=response.read(1048576)
            if not block: break
            out.write(block)
    if not zipfile.is_zipfile(target):
        target.unlink(missing_ok=True)
        raise RuntimeError("Response was not a ZIP archive: "+url)
    return {"url":url,"http_status":status,"content_type":content_type,"download_seconds":round(time.perf_counter()-started,6),"bytes":target.stat().st_size,"sha256":sha256_file(target)}

def profile_csv(archive,member):
    started=time.perf_counter(); rows=0; hits=Counter(); pmin=None; pmax=None; numeric=Counter()
    import io
    with archive.open(member) as raw:
        reader=csv.DictReader(io.TextIOWrapper(raw,encoding="utf-8-sig",errors="replace",newline=""))
        columns=reader.fieldnames or []
        norm={c:c.strip().upper() for c in columns}
        ccols=[c for c,u in norm.items() if any(k in u for k in ("REF_AREA","COUNTRY","REPORTER","BORROWER","COUNTERPART","JURISDICTION","LOCATION"))]
        tcols=[c for c,u in norm.items() if any(k in u for k in ("TIME_PERIOD","TIME","PERIOD","DATE"))]
        vcols=[c for c,u in norm.items() if any(k in u for k in ("OBS_VALUE","VALUE"))]
        for row in reader:
            rows+=1
            for c in ccols:
                if (row.get(c) or "").strip().upper() in COUNTRIES: hits[c]+=1
            for c in tcols:
                v=(row.get(c) or "").strip()
                if v:
                    pmin=v if pmin is None or v<pmin else pmin
                    pmax=v if pmax is None or v>pmax else pmax
            for c in vcols:
                v=(row.get(c) or "").strip()
                if v:
                    try: float(v.replace(",","")); numeric[c]+=1
                    except ValueError: pass
    return {"member":member,"bytes_uncompressed":archive.getinfo(member).file_size,"rows":rows,"columns":columns,"candidate_country_columns":ccols,"country_code_match_counts_by_column":dict(hits),"candidate_period_columns":tcols,"lexical_period_min":pmin,"lexical_period_max":pmax,"candidate_value_columns":vcols,"numeric_value_counts_by_column":dict(numeric),"profile_seconds":round(time.perf_counter()-started,6)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output-dir",default="bis-data"); p.add_argument("--timeout",type=int,default=180); p.add_argument("--modules",nargs="*",choices=tuple(SOURCES),default=list(SOURCES))
    a=p.parse_args(); root=Path(a.output_dir); raw=root/"raw"; raw.mkdir(parents=True,exist_ok=True)
    manifest={"retrieved_at_utc":datetime.now(timezone.utc).isoformat(),"repository_pipeline":"13CountryArbitrage","country_universe_iso3":["AUS","AUT","CAN","DNK","DEU","LUX","NLD","NZL","NOR","SGP","SWE","CHE","USA"],"source":"BIS Data Portal bulk CSV column-oriented archives","modules":{},"environment":{"python":sys.version,"platform":platform.platform(),"logical_cpus":os.cpu_count()},"classification":"official_source_data_acquisition_and_profile_not_econometric_estimation"}
    failed=[]
    for module in a.modules:
        filename,url=SOURCES[module]; target=raw/filename
        try:
            meta=download(url,target,a.timeout)
            with zipfile.ZipFile(target) as z:
                members=z.namelist(); csvs=[n for n in members if n.lower().endswith(".csv")]
                profiles=[profile_csv(z,n) for n in csvs]
            manifest["modules"][module]={**meta,"archive_path":str(target),"archive_members":members,"csv_profiles":profiles,"status":"profiled" if csvs else "downloaded_no_csv_member"}
            print(f"{module}: {meta['bytes']} bytes; {len(csvs)} CSV member(s)")
        except Exception as e:
            failed.append(module); manifest["modules"][module]={"url":url,"status":"failed","error":repr(e)}
            print(f"{module}: FAILED: {e}",file=sys.stderr)
    manifest["failed_modules"]=failed
    manifest["completed_modules"]=[m for m,v in manifest["modules"].items() if v.get("status") in ("profiled","downloaded_no_csv_member")]
    dest=root/"bis_acquisition_manifest.json"; dest.write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8"); print("Manifest:",dest)
    if failed: raise SystemExit(1)
if __name__=="__main__": main()
