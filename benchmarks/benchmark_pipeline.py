#!/usr/bin/env python3
"""Deterministic, bounded synthetic benchmarks for the 13CountryArbitrage pipeline.

These are compute-capacity benchmarks, not empirical estimates and not BIS data.
Each module emits wall time, throughput, peak RSS (where available), and checksums.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import time
from pathlib import Path

import numpy as np
import pandas as pd

MODULES = ("CBPOL", "EER", "TC", "CREDIT_GAP", "DSR", "LBS", "CBS")
COUNTRIES = 13


def rss_peak_mib() -> float | None:
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # Linux reports KiB; macOS reports bytes.
    return round(value / 1024, 2) if platform.system() == "Linux" else round(value / (1024**2), 2)


def run_once(module: str, scale: int) -> dict:
    rng = np.random.default_rng(20261105)
    started = time.perf_counter()
    operations = 0
    checksum = 0.0
    detail = {}

    if module == "CBPOL":
        n = 400_000 * scale
        x = rng.normal(0, 0.15, size=(n, COUNTRIES)).astype(np.float64)
        changes = np.diff(x, axis=0)
        corr = np.corrcoef(changes, rowvar=False)
        checksum = float(np.nan_to_num(corr).sum())
        operations = n * COUNTRIES
        detail = {"rows": n, "series": COUNTRIES, "operation": "first differences and cross-country correlation"}
    elif module == "EER":
        n = 500_000 * scale
        levels = np.exp(rng.normal(4.5, 0.2, size=(n, COUNTRIES)))
        returns = np.diff(np.log(levels), axis=0)
        norms = np.linalg.norm(returns, axis=0)
        cosine = (returns.T @ returns) / np.outer(norms, norms)
        checksum = float(cosine.sum())
        operations = n * COUNTRIES * COUNTRIES
        detail = {"rows": n, "series": COUNTRIES, "operation": "log returns and cosine-similarity matrix"}
    elif module == "TC":
        n = 800_000 * scale
        frame = pd.DataFrame({
            "country": rng.integers(0, COUNTRIES, n, dtype=np.int8),
            "quarter": rng.integers(0, 160, n, dtype=np.int16),
            "credit": rng.lognormal(8.0, 0.7, n),
            "gdp": rng.lognormal(10.0, 0.35, n),
        })
        grouped = frame.groupby(["country", "quarter"], observed=True).agg(
            credit_sum=("credit", "sum"), gdp_sum=("gdp", "sum"), observations=("credit", "size")
        )
        checksum = float(grouped["credit_sum"].sum() / grouped["gdp_sum"].sum())
        operations = n
        detail = {"rows": n, "groups": int(len(grouped)), "operation": "panel groupby aggregation"}
    elif module == "CREDIT_GAP":
        n = 300_000 * scale
        x = rng.normal(0, 1, size=(n, COUNTRIES))
        window = 40
        cs = np.vstack([np.zeros((1, COUNTRIES)), np.cumsum(x, axis=0)])
        rolling_mean = (cs[window:] - cs[:-window]) / window
        gap = x[window - 1:] - rolling_mean
        checksum = float(np.square(gap).mean())
        operations = n * COUNTRIES
        detail = {"rows": n, "series": COUNTRIES, "window": window, "operation": "rolling trend and gap calculation"}
    elif module == "DSR":
        n = 1_500_000 * scale
        debt = rng.lognormal(9.0, 1.0, n)
        rate = rng.uniform(0.0, 0.12, n)
        maturity = rng.integers(1, 31, n)
        payment = debt * rate / (1.0 - np.power(1.0 + rate, -maturity))
        income = rng.lognormal(10.0, 0.8, n)
        dsr = payment / income
        checksum = float(np.nanmean(dsr))
        operations = n
        detail = {"observations": n, "operation": "vectorized annuity debt-service ratios"}
    elif module in ("LBS", "CBS"):
        n = 900 * scale
        exposures = rng.lognormal(2.0, 1.0, size=(n, n)).astype(np.float64)
        weights = rng.random((n, n), dtype=np.float64)
        if module == "LBS":
            result = exposures @ weights
            checksum = float(result[:: max(1, n // 20), :: max(1, n // 20)].sum())
            operation = "bilateral exposure-weight propagation"
        else:
            result = (exposures + exposures.T) * 0.5
            eigenvalues = np.linalg.eigvalsh(result)
            checksum = float(eigenvalues[:10].sum())
            operation = "consolidated symmetric exposure and eigenspectrum"
        operations = n**3
        detail = {"matrix_dimension": n, "operation": operation}
    else:
        raise ValueError(module)

    elapsed = time.perf_counter() - started
    return {
        "module": module,
        "scale": scale,
        "elapsed_seconds": round(elapsed, 6),
        "throughput_units_per_second": round(operations / elapsed, 2) if elapsed else None,
        "operation_count_proxy": operations,
        "peak_rss_mib": rss_peak_mib(),
        "checksum": checksum,
        "detail": detail,
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "platform": platform.platform(),
            "logical_cpus": os.cpu_count(),
        },
        "classification": "synthetic_compute_benchmark_not_empirical_evidence",
    }


def benchmark(module: str, scale: int, repeats: int) -> dict:
    """Run independent deterministic repetitions and report robust timing statistics."""
    timings = []
    checksums = []
    last = None
    for _ in range(repeats):
        last = run_once(module, scale)
        timings.append(last["elapsed_seconds"])
        checksums.append(last["checksum"])
    ordered = sorted(timings)
    median = float(np.median(ordered))
    q1, q3 = (float(x) for x in np.percentile(ordered, [25, 75]))
    last["elapsed_seconds"] = round(median, 6)
    last["timing_seconds"] = {
        "observations": timings,
        "median": round(median, 6),
        "q1": round(q1, 6),
        "q3": round(q3, 6),
        "iqr": round(q3 - q1, 6),
    }
    last["checksum_repetitions"] = checksums
    last["repetitions"] = repeats
    last["throughput_units_per_second"] = round(
        last["operation_count_proxy"] / median, 2
    ) if median else None
    return last


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module", choices=MODULES, required=True)
    parser.add_argument("--scale", type=int, default=1)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--output", default="benchmark-result.json")
    args = parser.parse_args()
    if not 1 <= args.scale <= 3:
        raise SystemExit("--scale must be between 1 and 3")
    if not 3 <= args.repeats <= 9:
        raise SystemExit("--repeats must be between 3 and 9")
    result = benchmark(args.module, args.scale, args.repeats)
    Path(args.output).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
