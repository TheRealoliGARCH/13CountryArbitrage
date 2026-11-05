# 13CountryArbitrage

Research pipeline for the 13-economy monetary, sovereign-risk, FX and cross-border financial-transmission study.

## Compute capacity audit

The first operational step is a seven-way GitHub Actions matrix covering:

- CBPOL — central-bank policy rates
- EER — effective exchange rates
- TC — total credit
- CREDIT_GAP — credit-to-GDP gaps
- DSR — debt-service ratios
- LBS — locational banking statistics
- CBS — consolidated banking statistics

Run **Actions → Compute Capacity Audit → Run workflow**. Select a matrix width from 1 to 7. Each module job records the actual runner CPU, memory, disk, architecture and runtime environment, then uploads a 14-day artifact.

This audit measures the capacity actually assigned to this private repository. It does not assume that parallel jobs are guaranteed: GitHub account/plan concurrency and usage limits still apply.

## Compute design

The intended production design is a staged, restartable, module-parallel pipeline:

1. **Acquire** immutable BIS source archives and record URL, retrieval timestamp, release/vintage, checksum and reference-period coverage.
2. **Normalize** each source independently while preserving every BIS dimension.
3. **Audit** country-code matches, numeric-value validity, period parsing and coverage before selecting comparable series.
4. **Construct** country panels only after frequency, unit, instrument and reporting-basis compatibility checks.
5. **Estimate** pairwise dependence, rolling correlations, common factors and directed network exposures in separate reproducible jobs.
6. **Aggregate** module outputs into a common analytical panel without erasing source-specific metadata.

The 13-economy universe is Australia, Austria, Canada, Denmark, Germany, Luxembourg, Netherlands, New Zealand, Norway, Singapore, Sweden, Switzerland and the United States.

## Important constraints

- A GitHub Actions runner is temporary compute, not persistent storage.
- Large raw data and intermediate outputs must be stored as versioned artifacts or in an explicitly configured object store; do not commit bulk datasets to Git.
- Module jobs must be idempotent and restartable.
- Missing observations are not zeroes. A missing module or country series must remain explicitly missing.
- Euro-area policy-rate observations are common to euro-area members after adoption; national sovereign yields remain distinct.
- BIS policy rates, EER, credit, credit gaps, DSR, LBS and CBS are distinct statistical modules. Sovereign 10-year yields remain a separate market-data module.
- No arbitrage conclusion is valid until executable prices, transaction costs, financing, settlement, liquidity and matched maturities are represented.

## Current status

The initial commit establishes the repository and a parallel runner-capacity audit. It does **not** yet claim that the BIS ingestion or arbitrage estimation pipeline has run successfully.
