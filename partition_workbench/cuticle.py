"""Input checks and export metadata for the plant cuticle preview."""

from __future__ import annotations

from collections.abc import Mapping, Iterable
import pandas as pd

from .inputs import finite_float
from .models import load_registry, reference_for


def is_cuticle(model: Mapping) -> bool:
    return model.get("source_id") == "cuticle_manuscript"


def range_check(model: Mapping, values: Mapping) -> str:
    """Compare each predictor with its observed range. Never impute or clip."""
    invalid = []
    outside = []
    for key, (lower, upper) in model["input_bounds"].items():
        try:
            number = finite_float(values.get(key), key)
        except ValueError:
            invalid.append(key)
            continue
        if not lower <= number <= upper:
            outside.append(key)
    if invalid:
        return "Missing or invalid inputs: " + ", ".join(invalid)
    if outside:
        return "Outside fitted ranges: " + ", ".join(outside)
    return "Within individual input ranges"


def add_cuticle_metadata(table: pd.DataFrame, selected: Iterable[Mapping]) -> pd.DataFrame:
    """Attach the version and individual range checks to calculated output."""
    models = [model for model in selected if is_cuticle(model)]
    if not models:
        return table
    result = table.copy()
    for model in models:
        status = model["result_column"] + "_range_flag"
        result[status] = [range_check(model, row) for _, row in table.iterrows()]
    result["cuticle_version"] = load_registry()["release"]
    result["cuticle_source"] = reference_for(models[0])["short"]
    return result
