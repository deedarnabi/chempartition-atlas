# Data provenance and redistribution

The workbench distinguishes model equations, row-level source evidence, and
permission to redistribute transformed data.

- Normalized skin-permeability tables originate from the supporting information
  for `10.1186/s13321-021-00503-5`. The article is CC BY 4.0, and its data are
  additionally covered by CC0 1.0 unless otherwise stated.
- Normalized lipid-water tables originate from the supporting information for
  `10.1038/s41598-022-19452-6` and retain its CC BY 4.0 attribution.
- Normalized air-blood tables originate from the supporting information for
  `10.1021/acs.jcim.3c01288` and retain its CC BY 4.0 attribution.
- Normalized protein datasets originate from Zenodo record
  `10.5281/zenodo.12624095` and retain its CC BY 4.0 attribution.
- These downloadable tables were reformatted into consistent CSV structures.
  Field names and calibration or validation role labels were standardized;
  these structural changes are recorded in `evidence/dataset_manifest.json`.
- Sensory-irritation rows were audited against the supporting information for
  `10.1016/j.chemosphere.2022.137339`. The article is marked all rights
  reserved. Row counts and audit results are documented, but transformed rows
  are not redistributed in this public software release.
- The polyethylene-water rows were audited against the supporting information
  for `10.1021/acsomega.0c05179`. That source is marked CC BY-NC-ND in the
  Europe PMC open-access record. The workbench records row counts and audit
  outcomes but does not republish those rows as transformed CSV downloads.

The software licence does not replace or broaden the licences and rights that
apply to source publications or supporting datasets.
## General two-parameter tissue calculation

The tissue calculator accepts user-supplied or EPA CompTox-derived `logKow`
and dimensionless `logKaw`. It applies the four published two-parameter phase
equations and the recorded liver, muscle, and plasma composition fractions.
No Abraham solvation descriptors are used in this calculation. Retrieved input
values retain experimental or predicted provenance flags in the downloadable
result. The calculation is restricted to the neutral form of a chemical.
## Protein-PFAS tissue-distribution reference

sample_data/protein_pfas_table_s8.csv is a normalized transcription of Table
S8 from the supporting information for Khawar et al. (2024), DOI
10.1021/acs.jcim.4c01289. It contains 47 neutral PFAS and retains the two
two-parameter protein estimates and the pp-LFER lipid comparison columns.

The workbench recalculates all four Figure 4 phase coefficients with the
two-parameter equations in Table 1 of the main paper. It does not substitute
the pp-LFER lipid columns from Table S8 into the Figure 4 calculation.

The five-component mass-balance structure follows Endo, Brown, and Goss
(2013), DOI 10.1021/es401772m: water, storage lipid, membrane lipid
(phospholipid), albumin, and other/structural protein. The normalized liver,
muscle, and plasma ratios used for the interactive reference reproduction are
recorded in partition_workbench/tissue_distribution.py. Because the protein
supporting information does not tabulate all three vectors as a standalone
table, their status and the cross-check against the published panel are
reported in evidence/protein_figure4_validation.md.

## Plant cuticle research preview (1.1.0)

The four unpublished equations come from *From molecules to mixtures:
estimating plant cuticle–water and cuticle–air partitioning*, manuscript
in preparation. They are tracked separately in the `research_preview`
entry of `evidence/dataset_manifest.json`. The audit CSV continues to
describe the original published equations.

The two-parameter equations use the full-data "All eligible" water and
air rows of `PM_logKow_comparison/outputs/equations.csv` with
`a_both`, `b_Kow_both` and `b_Kaw_both`. The reference inputs are in
`PM_logKow_comparison/inputs/matched_compounds.csv`. The Abraham equations
use the submitted baseline S00 rows of `pass2_analysis/coefficients.csv`,
selecting "ASM manuscript selected" for water and "ASM full" for air.
The checks against T20 use its four-decimal coefficient precision.

Individual ranges use T03 for descriptors and the corresponding unrounded
matched inputs for partition coefficients. T19 provides the full-data fit
statistics. The T22 internal test errors come from training-only fits.
The model choices preceded those splits. Some air reference values were
derived from water partitioning and log Kaw, which limits independence.
All 490 single and batch results agree with the archived T26 predictions
at four decimal places. This comparison checks the numerical implementation.
The software includes one worked example and summary metadata. The
full compound records remain in the study project.
