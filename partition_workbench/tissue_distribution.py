"""Two-parameter multiphase tissue distribution for neutral chemicals."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REFERENCE_DATA = PROJECT_ROOT / "sample_data" / "protein_pfas_table_s8.csv"

PHASES = (
    "Water",
    "Storage lipid",
    "Phospholipid",
    "Albumin",
    "Structural protein",
)

# log Kphase-water = lambda1 logKow + lambda2 logKaw + lambda3.
# Coefficients are from Table 1 of Khawar et al. (2024).
TWO_PARAMETER_COEFFICIENTS = {
    "Water": (0.0, 0.0, 0.0),
    "Storage lipid": (1.102, 0.069, -0.236),
    "Phospholipid": (1.070, -0.056, -0.247),
    "Albumin": (0.788, -0.053, 0.000),
    "Structural protein": (0.851, -0.092, -1.080),
}

# Normalised composition ratios used for the Figure 4 reference reproduction.
# The phase order follows Endo, Brown, and Goss (2013). The resulting 15 x 47
# matrix was checked against the published Figure 4 colour matrix; tissue-wise
# mean absolute differences were 0.22-0.29 percentage points.
TISSUE_COMPOSITIONS = {
    "Liver": {
        "Water": 0.75259827,
        "Storage lipid": 0.01995396,
        "Phospholipid": 0.04813723,
        "Albumin": 0.00199975,
        "Structural protein": 0.17731078,
    },
    "Muscle": {
        "Water": 0.82260062,
        "Storage lipid": 0.00432538,
        "Phospholipid": 0.00447305,
        "Albumin": 0.00125704,
        "Structural protein": 0.16734392,
    },
    "Plasma": {
        "Water": 0.95441531,
        "Storage lipid": 0.00148335,
        "Phospholipid": 0.00078718,
        "Albumin": 0.02842980,
        "Structural protein": 0.01488436,
    },
}


@lru_cache(maxsize=1)
def load_protein_reference() -> pd.DataFrame:
    """Load and validate the 47 neutral-PFAS reference rows from Table S8."""

    table = pd.read_csv(REFERENCE_DATA)
    required = {"source_row", "pfas", "log_kow", "log_kaw"}
    missing = required.difference(table.columns)
    if missing:
        raise ValueError(f"Protein reference table is missing: {sorted(missing)}")
    if len(table) != 47 or table["pfas"].duplicated().any():
        raise ValueError("Protein reference table must contain 47 unique PFAS rows.")
    numeric = table.select_dtypes(include=["number"])
    if not np.isfinite(numeric.to_numpy(dtype=float)).all():
        raise ValueError("Protein reference table contains non-finite values.")
    return table


def phase_log_partitions(reference: pd.DataFrame | None = None) -> pd.DataFrame:
    """Calculate all five phase-water log partition coefficients."""

    table = (
        load_protein_reference() if reference is None else reference.copy()
    ).reset_index(drop=True)
    output = table[["source_row", "pfas", "log_kow", "log_kaw"]].copy()
    for phase, (lambda1, lambda2, lambda3) in TWO_PARAMETER_COEFFICIENTS.items():
        output[phase] = (
            lambda1 * table["log_kow"].astype(float)
            + lambda2 * table["log_kaw"].astype(float)
            + lambda3
        )
    return output


def phase_log_partition_values(log_kow: float, log_kaw: float) -> dict[str, float]:
    """Calculate phase-water log partition coefficients for one neutral chemical."""

    values = np.asarray([log_kow, log_kaw], dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("logKow and logKaw must be finite numeric values.")
    return {
        phase: float(lambda1 * log_kow + lambda2 * log_kaw + lambda3)
        for phase, (lambda1, lambda2, lambda3) in TWO_PARAMETER_COEFFICIENTS.items()
    }


def relative_tissue_distribution(
    reference: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Return the phase-resolved percentage distribution for every tissue and chemical."""

    phase_log_k = phase_log_partitions(reference)
    rows: list[dict[str, float | int | str]] = []
    log_k = phase_log_k[list(PHASES)].to_numpy(dtype=float).T
    for tissue, composition in TISSUE_COMPOSITIONS.items():
        fractions = np.asarray([composition[phase] for phase in PHASES], dtype=float)
        if not np.isclose(fractions.sum(), 1.0, atol=2e-8):
            raise ValueError(f"{tissue} composition does not sum to one.")
        log_capacity = np.log10(fractions)[:, None] + log_k
        maximum = log_capacity.max(axis=0)
        scaled_capacity = np.power(10.0, log_capacity - maximum)
        capacity_sum = scaled_capacity.sum(axis=0)
        relative_percent = 100.0 * scaled_capacity / capacity_sum
        log_k_tissue_water = maximum + np.log10(capacity_sum)
        for chemical_index, chemical in phase_log_k.iterrows():
            for phase_index, phase in enumerate(PHASES):
                rows.append(
                    {
                        "source_row": int(chemical["source_row"]),
                        "pfas": str(chemical["pfas"]),
                        "tissue": tissue,
                        "phase": phase,
                        "phase_order": phase_index,
                        "composition_fraction": float(fractions[phase_index]),
                        "log_kow": float(chemical["log_kow"]),
                        "log_kaw": float(chemical["log_kaw"]),
                        "log_k_phase_water": float(log_k[phase_index, chemical_index]),
                        "log_k_tissue_water": float(log_k_tissue_water[chemical_index]),
                        "relative_percent": float(relative_percent[phase_index, chemical_index]),
                    }
                )
    return pd.DataFrame(rows)


def tissue_distribution_for_compound(
    chemical_name: str,
    log_kow: float,
    log_kaw: float,
) -> pd.DataFrame:
    """Calculate phase-resolved liver, muscle, and plasma distribution."""

    name = str(chemical_name).strip() or "Entered chemical"
    phase_log_partition_values(log_kow, log_kaw)
    input_table = pd.DataFrame(
        [{"source_row": 1, "pfas": name, "log_kow": log_kow, "log_kaw": log_kaw}]
    )
    return relative_tissue_distribution(input_table)


def composition_table() -> pd.DataFrame:
    """Return the recorded normalised tissue composition ratios."""

    return pd.DataFrame(TISSUE_COMPOSITIONS).T.rename_axis("Tissue").reset_index()