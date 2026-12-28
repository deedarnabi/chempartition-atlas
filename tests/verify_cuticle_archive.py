"""Check all study predictions against the extracted plant cuticle study archive."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from partition_workbench.cuticle import add_cuticle_metadata, is_cuticle
from partition_workbench.models import evaluate_model, evaluate_table, load_registry


def verify(archive: Path) -> None:
    def read(name):
        return pd.read_csv(archive / name, float_precision="round_trip", dtype={"CAS": str})

    ref = read("06_figures_and_examples/study_equations/equation_checks.csv")
    inputs = read("01_reference_data/model_input.csv").set_index("CAS")
    assert inputs.index.is_unique
    pm = read("02_identified_models/05_predictor_comparisons/matched_compounds.csv")
    models = [m for m in load_registry()["models"] if is_cuticle(m)]
    assert len(models) == 4
    for target, n, phase in [("Kcw", 151, "water"), ("Kca", 94, "air")]:
        pair = pm[pm.response == "log" + target].set_index("CAS")
        assert pair.index.is_unique and len(pair) == n
        data = inputs.loc[pair.index, list("ESABVL")].copy()
        data["log_kow"] = pair.logKow
        data["log_kaw"] = pair.logKaw
        selected = [m for m in models if m["direction"] == "cuticle / " + phase]
        assert len(selected) == 2
        batch = add_cuticle_metadata(evaluate_table(data, selected), selected)
        for model in selected:
            column = model["result_column"]
            expected = ref[ref.equation == column].set_index("CAS")
            assert expected.index.is_unique
            assert len(expected) == n and set(expected.index) == set(data.index)
            expected = expected.loc[data.index]
            single = data.apply(lambda row: evaluate_model(model, row)["estimate"], axis=1)
            np.testing.assert_array_equal(single.to_numpy(), batch[column].to_numpy())
            np.testing.assert_allclose(single, expected.estimate, rtol=0, atol=1e-12)
            np.testing.assert_array_equal(single.round(4), expected.reference)
            assert set(batch[column + "_range_flag"]) == {"Within individual input ranges"}
            print(f"{column}  n={n}  max absolute difference={(single - expected.estimate).abs().max():.3g}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Supply the extracted study archive as the only argument.")
    verify(Path(sys.argv[1]).resolve())
