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

## Plant cuticle research preview (1.1.1)

The cuticle models estimate equilibrium partitioning from molecular
properties or Abraham descriptors. The models use 151 cuticle–water and
94 cuticle–air references. The air data include 50 directly measured
partition coefficients for dewaxed tomato fruit cuticle at 25 °C.
The corresponding primary tables are [Welke et al., Table 1](https://doi.org/10.1021/es970763v)
and [Merk and Riederer, Table 2](https://doi.org/10.1093/jxb/48.5.1095).
Other air values may share inputs with the predictive models.

The study archive provides unrounded coefficients in T20, fitted statistics
in T19 and internal test results in T22. T03 and the matched predictor
table document the individual input ranges. Module 06 supplies the full
equations and corresponding example outputs. The data manifest records
the file checksums. The application includes a worked example and summary
statistics. It does not redistribute the full compound records.

The verification script checks the 490 molecular estimates in single and
batch calculations against the study results. Agreement establishes
numerical reproducibility. Predictive performance requires separate tests.
