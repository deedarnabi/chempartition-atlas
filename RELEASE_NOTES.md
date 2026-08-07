# ChemPartition Atlas 1.0.0

Released 7 August 2026.

This is the first stable release of ChemPartition Atlas.

## Included

- 28 published two-parameter and Abraham linear free-energy models.
- Single-chemical estimation with manual inputs or secure EPA CompTox
  retrieval.
- Experimental-first `logKow` and dimensionless `logKaw` selection with
  predicted-value fallback and provenance flags.
- Batch screening from CSV or Excel files.
- General neutral-chemical tissue-distribution calculations for liver,
  muscle, and plasma.
- Published 47-compound PFAS tissue-distribution reference visualization.
- Model library with complete bibliographic citations and DOI links.
- Calibration, validation, source-location, and reproducibility evidence for
  all published models.
- Downloadable results, metadata, normalized evidence tables, and sample input
  files.

## Scientific scope

The workbench is designed for neutral organic chemicals and research
screening. Users should review each model's applicability statement and cite
the corresponding source publication. See `NOTICE.md` and
`DATA_PROVENANCE.md` for limitations and data-reuse information.

## Verification

The release includes automated scientific, response-semantics, EPA client,
evidence, and interface smoke tests under `tests/`.
