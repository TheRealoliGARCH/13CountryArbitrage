BIS data acquisition and profiling

Run the BIS Data Acquisition and Profile workflow. It downloads the seven official BIS bulk CSV archives, records retrieval metadata and SHA-256 hashes, inventories ZIP members, and streams each CSV to produce schema, row-count, period-range, candidate-country-code and numeric-value diagnostics.

The pipeline deliberately stops at acquisition and profiling. It does not assume similarly named series are comparable, map missing observations to zero, or calculate arbitrage signals.

Modules: WS_CBPOL (policy rates), WS_EER (effective exchange rates), WS_TC (credit), WS_CREDIT_GAP (credit-to-GDP gaps), WS_DSR (debt service ratios), WS_LBS_D_PUB (locational banking statistics), WS_CBS_PUB (consolidated banking statistics).

Each run records its retrieval timestamp and archive hashes because BIS releases are asynchronous. Keep each run's artifact as a separate vintage. The profiler's candidate dimension detection is diagnostic only; LBS/CBS reporter, counterparty, residence, nationality and consolidation dimensions require schema-aware interpretation. Lexical period ranges are preliminary until SDMX frequency metadata is applied.

Raw ZIP archives and bis_acquisition_manifest.json are uploaded as a 30-day artifact. Archive them externally for long-term reproducibility. BIS API and bulk-download terms apply.
