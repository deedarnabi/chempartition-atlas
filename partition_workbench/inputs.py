"""Input conversions and validation used by the workbench."""

from __future__ import annotations

import math


R_ATM_M3_PER_MOL_K = 8.205736e-5


def henry_to_log_kaw(
    henry_value: float,
    unit: str = "atm m3 mol-1",
    temperature_k: float = 298.15,
) -> float:
    """Convert a Henry volatility constant to dimensionless log10(Kaw).

    The supported Henry constant is defined as gas partial pressure divided
    by aqueous molar concentration.  Kaw is then H/(R*T).
    """

    value = float(henry_value)
    temperature = float(temperature_k)
    if not math.isfinite(value) or value <= 0:
        raise ValueError("Henry's law constant must be a positive number.")
    if not math.isfinite(temperature) or temperature <= 0:
        raise ValueError("Temperature must be a positive number in kelvin.")

    conversions = {
        "atm m3 mol-1": 1.0,
        "Pa m3 mol-1": 1.0 / 101325.0,
        "atm L mol-1": 1.0 / 1000.0,
    }
    if unit not in conversions:
        raise ValueError(f"Unsupported Henry constant unit: {unit}")
    h_atm_m3_mol = value * conversions[unit]
    return math.log10(h_atm_m3_mol / (R_ATM_M3_PER_MOL_K * temperature))


def finite_float(value: object, label: str) -> float:
    """Return a finite float or raise a readable validation error."""

    try:
        converted = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric.") from exc
    if not math.isfinite(converted):
        raise ValueError(f"{label} must be finite.")
    return converted

