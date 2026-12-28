# ChemPartition Atlas 1.1.1

- Both plant cuticle–air models use the study calibration based on 94
  references, including 50 directly measured matrix–air values.
- The naphthalene example gives 4.9928 for the two-parameter model and
  5.2512 for the Abraham model on the log10 scale.
- The cuticle–water results, 28 published equations and EPA CompTox
  input workflow are unchanged at the reported precision.

# ChemPartition Atlas 1.1.0

The plant cuticle equations are research previews from a manuscript in preparation.

- The evidence manifest uses the line endings of the archived CSVs. The data are unchanged.
- Four fixed-coefficient plant cuticle models with distinct outputs for water and air.
- Manual and batch calculations, optional EPA inputs, and a naphthalene example.
- Per-model checks for missing or extrapolated inputs and provenance in CSV exports.
- Separate manuscript evidence with fit and internal test statistics. The original
  28 published model definitions and tissue composition calculations are retained.
- Henry unit selection now appears before the manual form so that conversion inputs
  are visible before calculation.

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
