"""Reproduce the local study estimates without exposing compound data in the app.

Run from the app root with the local Cuticle_Project directory as the sole argument.
This optional check does not train models or modify the original inputs.
"""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from partition_workbench.cuticle import add_cuticle_metadata, is_cuticle
from partition_workbench.models import evaluate_model, evaluate_table, load_registry


def verify(project: Path) -> None:
    analysis = project / "review_work/data_audit/Kcw_Kca_statistics"
    archive = pd.read_csv(analysis / "outputs/tables/T26_predictions_all_chemicals.csv")
    pm = pd.read_csv(
        project / "Version_2/Project_checked/PM_logKow_comparison/inputs/matched_compounds.csv",
        float_precision="round_trip",
    )
    book = load_workbook(analysis / "data/Kcw_Kca_data_final.xlsx", read_only=True, data_only=True)
    try:
        records = book["data"].values
        labels = next(records)
        source = pd.DataFrame(records, columns=labels).set_index("CAS", verify_integrity=True)
    finally:
        book.close()
    preview = [m for m in load_registry()["models"] if is_cuticle(m)]
    assert len(preview) == 4
    for target, n, phase in [("Kcw", 151, "water"), ("Kca", 94, "air")]:
        expected = archive[archive.Response == "log " + target].set_index("CAS", verify_integrity=True)
        pair = pm[pm.response == "log" + target].set_index("CAS", verify_integrity=True)
        assert len(expected) == len(pair) == n and set(expected.index) == set(pair.index)
        table = source.loc[expected.index, list("ESABVL")].copy()
        table["log_kow"] = pair.logKow
        table["log_kaw"] = pair.logKaw
        models = [m for m in preview if m["direction"] == "cuticle / " + phase]
        assert len(models) == 2
        batch = add_cuticle_metadata(evaluate_table(table, models), models)
        for model in models:
            column = model["result_column"]
            method = column.split("_")[-1]
            single = table.apply(lambda row: evaluate_model(model, row)["estimate"], axis=1)
            np.testing.assert_array_equal(single.to_numpy(), batch[column].to_numpy())
            np.testing.assert_array_equal(np.round(single, 4), expected[method + "_predicted"])
            error = (single - expected[method + "_predicted"]).abs()
            assert np.isfinite(error).all() and error.max() < 0.00005
            statuses = sorted(batch[column + "_range_flag"].unique())
            print(f"{column}: {n} matched, max difference {error.max():.10g}, {statuses}")
            assert statuses == ["Within individual input ranges"]


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
