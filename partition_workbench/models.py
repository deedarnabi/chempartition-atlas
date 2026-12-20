"""Registry-driven evaluation of partition and effect models."""

from __future__ import annotations

from functools import lru_cache
import json
import math
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd

from .inputs import finite_float


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = PROJECT_ROOT / "model_registry.json"
DRAIZE_MODEL_IDS = {"tp_sensory_draize", "ab_sensory_draize"}


@lru_cache(maxsize=1)
def load_registry() -> dict[str, Any]:
    """Load the audited registry and apply response-semantics safeguards."""

    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    for model in registry["models"]:
        if model["id"] in DRAIZE_MODEL_IDS:
            model["output_type"] = "log_only"
            model["units"] = "source-defined response"
            model.pop("native_result_column", None)
    return registry


def reference_for(model: Mapping[str, Any]) -> Mapping[str, Any]:
    references = {row["id"]: row for row in load_registry()["references"]}
    return references[model["source_id"]]


def equation_text(model: Mapping[str, Any]) -> str:
    """Return a readable equation from a registry model."""

    left = model["response_label"]
    precision = 6 if model.get("status") == "research_preview" else 3
    pieces = [f"{float(model.get('intercept', 0.0)):.{precision}f}"]
    for name, coefficient in model["coefficients"].items():
        sign = "+" if float(coefficient) >= 0 else "-"
        pieces.append(f" {sign} {abs(float(coefficient)):.{precision}f} x {name}")
    if model.get("species_offsets"):
        pieces.append(" + species offset")
    return left + " = " + "".join(pieces)


def _species_offset(model: Mapping[str, Any], species: str | None) -> float:
    offsets = model.get("species_offsets") or {}
    if not offsets:
        return 0.0
    selected = species or model.get("default_species", "human")
    if selected not in offsets:
        available = ", ".join(offsets)
        raise ValueError(
            f"Species {selected!r} is not available for this model. "
            f"Choose one of: {available}."
        )
    return float(offsets[selected])


def evaluate_model(
    model: Mapping[str, Any],
    values: Mapping[str, object],
    species: str | None = None,
) -> dict[str, float]:
    """Evaluate one model for one chemical."""

    estimate = float(model.get("intercept", 0.0))
    for input_name, coefficient in model["coefficients"].items():
        estimate += float(coefficient) * finite_float(
            values.get(input_name), input_name
        )
    estimate += _species_offset(model, species)
    if not math.isfinite(estimate):
        raise ValueError("The calculated estimate is not finite.")

    result = {"estimate": estimate}
    if model.get("output_type") == "inverse_threshold":
        result["native_value"] = 10.0 ** (-estimate)
    return result


def compatible_models(columns: Iterable[str]) -> list[dict[str, Any]]:
    """Return models for which every required input column is present."""

    present = set(columns)
    return [
        model
        for model in load_registry()["models"]
        if set(model["required_inputs"]).issubset(present)
    ]


def evaluate_table(
    data: pd.DataFrame,
    models: Iterable[Mapping[str, Any]],
    species: str = "human",
) -> pd.DataFrame:
    """Append model results to a table; invalid individual rows become NaN."""

    output = data.copy()
    for model in models:
        estimates: list[float] = []
        native_values: list[float] = []
        for _, row in output.iterrows():
            try:
                result = evaluate_model(model, row, species=species)
                estimates.append(result["estimate"])
                native_values.append(result.get("native_value", np.nan))
            except ValueError:
                estimates.append(np.nan)
                native_values.append(np.nan)
        output[model["result_column"]] = estimates
        if model.get("output_type") == "inverse_threshold":
            output[model["native_result_column"]] = native_values
    return output

