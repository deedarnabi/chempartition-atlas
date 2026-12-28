# ChemPartition Atlas

[Open ChemPartition Atlas](https://chempartition-atlas.streamlit.app/) · **Version 1.1.1**

The application includes 28 published equations and four plant cuticle
equations from a manuscript in preparation. The plant cuticle models are
labeled as research previews.

The [v1.0.0 archive](https://doi.org/10.5281/zenodo.21843527)
preserves the original 28 models. The [all-versions DOI](https://doi.org/10.5281/zenodo.21843526)
identifies the continuing project.

## Plant cuticle models

Version 1.1.1 updates both air equations using 94 reference values, including
50 direct measurements in dewaxed tomato fruit cuticular matrix at 25 °C.
The water predictions agree with the prior values to four decimal places.
The EPA CompTox input workflow is unchanged.
The [1.1.0 release](https://doi.org/10.5281/zenodo.25463055)
preserves the earlier coefficients.

Choose **Single chemical**, select an input route, then choose **Plant
cuticle** and the water or air endpoint. For a two-parameter calculation
without a configured EPA connection, choose **Enter values manually**.
The initial log values and Abraham descriptors illustrate naphthalene.
For a comparison, open **Batch screening → Naphthalene example** and run
the calculation. The separate CSV output columns retain full precision.

| Input route | Required fields | Output | Naphthalene |
| --- | --- | --- | ---: |
| Two-parameter LFER | `log_kow`, `log_kaw` | `log_Kcw_PM` | 2.8655 |
| Two-parameter LFER | `log_kow`, `log_kaw` | `log_Kca_PM` | 4.9928 |
| Abraham pp-LFER | `E`, `S`, `B`, `V` | `log_Kcw_ASM` | 3.2496 |
| Abraham pp-LFER | `E`, `S`, `A`, `B`, `L` | `log_Kca_ASM` | 5.2512 |

Each output is a separately fitted base-10 logarithm of the equilibrium
cuticle-to-water or cuticle-to-air concentration ratio on the study scale.
Use these screening estimates for neutral organic compounds. The reference
data include heterogeneous plant materials, measurement bases and some
derived air values. The equations cannot predict uptake rates or distinguish
plant species. The two routes can disagree and the independently fitted
ratios need not satisfy exact thermodynamic closure.

For your own file, upload the table in **Batch screening** and select
**Plant cuticle** or **All models** under **Model scope**. The default
batch selection retains the published models. Use explicit base-10
`log_kow` and `log_kaw` columns. A Henry volatility constant requires a
unit and temperature conversion. The single calculator provides this option.
The CSV retains the input columns, model source, release version and a range
check for each cuticle result. Missing or nonfinite inputs leave the
affected result blank. Values outside observed individual predictor ranges
are flagged and retained. These marginal checks cannot establish whether a
new chemical falls within the multivariate applicability domain.

**Model library** reports fitted statistics and describes the training-only
comparison on an internal test subset. **Evidence & datasets → Plant
cuticle** provides the full-precision equations and the evidence summary.
The example inputs are in `sample_data/plant_cuticle_example.csv`.

## Background

ChemPartition Atlas is a Streamlit research application for
estimating selected properties of neutral organic chemicals from either:

- `logKow` and dimensionless `logKaw`; or
- Abraham solute descriptors `E`, `S`, `A`, `B`, `V`, and `L`.

Version 1.0.0 includes 28 published models for human skin permeability,
storage lipid-water, phospholipid-water, structural protein-water, bovine
serum albumin-water, air-blood, nine sensory or neuroactivity endpoints, and
polyethylene-water passive sampling. It also provides secure EPA CompTox
retrieval for the two-parameter models.

## Start locally on Windows

Double-click `START_WORKBENCH.bat`. On the first run, Windows creates a local
Python environment and installs the packages listed in `requirements.txt`.
The browser then opens the application.

Alternatively, from PowerShell:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m streamlit run app.py
```

## EPA CompTox connection

For cuticle estimates, open **Single chemical → Two-parameter LFER → Plant cuticle**.
Select the water or air endpoint and **Retrieve from EPA CompTox**. Enter a
chemical identifier and check the returned identity, input values, temperature
and sources before calculating. Batch screening can retrieve missing inputs
for up to 50 rows per request. The Abraham route requires separate descriptors.
The worked example uses fixed study inputs. Current database values may differ.


The single-chemical calculator can retrieve an exact chemical match by name,
CAS RN, DTXSID, DTXCID, or InChIKey. The batch workspace can fill missing
two-parameter inputs when an uploaded table contains `dtxsid`, `casrn`, or
`name`.

The scientific selection policy is:

1. prefer a usable experimental value;
2. use a predicted value only when a usable experimental value is unavailable;
3. retain a flag distinguishing experimental values from predictions inside,
   limited within, outside, or lacking an identified applicability domain;
4. convert experimental Henry volatility constants to dimensionless `logKaw`
   at the reported temperature;
5. preserve user-supplied values and never replace them during batch
   enrichment.

For local use, create `.streamlit/secrets.toml` and add the EPA-issued
credential:

```toml
CTX_API_KEY = "your-issued-key"
```

For Streamlit Community Cloud, add the same setting under the application's
**Settings > Secrets** panel. The credential must not be committed to the
repository. The included `.gitignore` excludes the local secrets file.

Official API documentation:
https://comptox.epa.gov/ctx-api/docs/chemical.html

## Input formats

The batch workspace accepts CSV, XLSX, and XLS files. Canonical columns are:

- identifiers: `name`, `casrn`, `dtxsid`, `dtxcid`, `smiles`;
- two-parameter inputs: `log_kow`, `log_kaw`;
- Abraham inputs: `E`, `S`, `A`, `B`, `V`, `L`;
- optional quality metadata: `similarity`, `leverage`, `ad_flag`.

Common alternative headers are recognized automatically. `B0` is preserved
but is not silently substituted for `B`.

## UFZ-LSER workflow

The current connection is an export-and-upload bridge:

1. search the UFZ-LSER database by name, CAS RN, SMILES, or list;
2. export the result as an Excel file;
3. upload that file under **Batch screening** and select compatible models.

The workbench does not scrape or mirror UFZ-LSER. Experimental descriptors
should be preferred. When QSPR descriptors are used, similarity, leverage,
and applicability-domain information should remain attached to every
estimate.


## General tissue-distribution calculator

The **Tissue distribution** page accepts any neutral chemical for which
`logKow` and dimensionless `logKaw` are available. Inputs can be retrieved by
chemical name or identifier through EPA CompTox, or entered manually. The
calculation uses published two-parameter LFERs for storage lipid-water,
phospholipid-water, albumin-water, and structural protein-water partitioning.
It therefore does not require Abraham solvation descriptors.

For liver, muscle, and plasma, each phase coefficient is combined with the
corresponding water, storage-lipid, phospholipid, albumin, and structural-
protein fraction. The resulting equilibrium capacities are normalized to
100%, and the workbench also reports the overall tissue-water partition
coefficient. The calculation applies to neutral chemicals; it does not model
ionization, metabolism, active transport, or kinetics.

The **Published PFAS example** tab retains the 47 neutral PFAS from Table S8
and reproduces the Figure 4 matrix from Khawar et al. (2024). That matrix is a
validation example rather than a fixed chemical list. The complete composition
and validation record is documented in `evidence/protein_figure4_validation.md`.

## Scientific transparency

All equations, statistics, locations, and full citations are stored in
`model_registry.json` and displayed in the Model library. Estimates are
research-screening results and do not replace endpoint-specific experiments.

## Evidence and source datasets

Open **Evidence & datasets** in the application to inspect the model-level
reproducibility audit, calibration and holdout membership, row-count caveats,
source licences, and redistribution status. Downloadable normalized tables are
provided only when the manifest explicitly enables redistribution. The
machine-readable records are:

- `evidence/dataset_manifest.json`;
- `evidence/reproducibility_audit.csv`;
- `evidence/datasets/*.csv`.

All 28 published equations were audited against row-level source evidence.
Sensory-irritation and polyethylene-water row data remain source-linked but are
not redistributed as transformed CSV files. Two sensory endpoints have
documented differences between the available endpoint-table row count and the
`n` reported in the paper; the equations reproduce and the differences are
retained in the audit. See `DATA_PROVENANCE.md` before redistributing
source-derived data.

## Tests

Run the scientific and interface regression tests with:

```powershell
py -3.11 -m unittest discover -s tests -v
```

To compare all 490 estimates with the corresponding study calculations,
pass the extracted study archive directory to the optional verification script.

```sh
python tests/verify_cuticle_archive.py /path/to/Cuticle_partitioning_data_and_code
```

The built-in tests run offline without the study archive.

## Citation and licence

If you use ChemPartition Atlas, cite the software using `CITATION.cff` and
also cite the source publication displayed for each model used in an analysis.

The application source code is released under the MIT License. Published
equations, source publications, and source-derived datasets remain subject to
their own attribution and reuse conditions; see `LICENSE_OVERVIEW.md`,
`NOTICE.md`, and `DATA_PROVENANCE.md`.

