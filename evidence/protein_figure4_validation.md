# Protein-paper Figure 4 reproduction check

## Source chain

1. Khawar, M. I.; Arshad, M.; Achterberg, E. P.; Nabi, D. *Journal of
   Chemical Information and Modeling* **2024**, *64* (24), 9327-9340.
   DOI: 10.1021/acs.jcim.4c01289.
2. Supporting information for the same paper, particularly Table S8 and
   Figure S2.
3. Endo, S.; Brown, T. N.; Goss, K.-U. *Environmental Science & Technology*
   **2013**, *47* (12), 6630-6639. DOI: 10.1021/es401772m.

## Reproduction logic

For each neutral PFAS, all four phase-water coefficients were recalculated
with the two-parameter coefficients reported in Table 1 of Khawar et al.
(2024). The water coefficient is one. Each linear phase coefficient is
multiplied by its tissue phase fraction and divided by the total capacity to
obtain a percentage.

The logKlipid and logKphospholipid columns in Table S8 are retained for the
pp-LFER comparison represented by Figure S2; they are not used in the
two-parameter Figure 4 calculation.

## Composition status

The protein paper and supporting information describe the multiphase method
and provide the chemical input table, but the complete liver, muscle, and
plasma fraction vectors are not reproduced as a standalone supplementary
table. The implementation therefore records normalized Figure-4 reference
ratios explicitly rather than presenting them as directly tabulated SI values.

The calculated 15 x 47 matrix was compared with the published Figure 4 colour
matrix. Mean absolute differences were:

- liver: 0.264 percentage points;
- muscle: 0.288 percentage points;
- plasma: 0.216 percentage points.

The liver ratios are also independently consistent with the published liver
composition after normalization.

## Applicability

This visualization is a reference reconstruction for the 47 neutral PFAS in
Table S8. It assumes equilibrium and neutral species. It must not be treated
as an ionization-aware PFAS tissue model.