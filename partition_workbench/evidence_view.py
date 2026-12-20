"""Evidence and source-dataset view for the workbench."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from .models import load_registry


STATUS_LABELS = {
    "exact_row_level_reproduction": "Equation reproduced from source rows",
    "full_source_table_reproduction": "Full source table reproduced",
    "published_equation_verified_with_row_count_discrepancy": "Equation reproduced; source row-count discrepancy retained",
    "rounded_source_table_consistent": "Consistent with rounded source table",
    "requires_source_review": "Requires source review",
}


def _dataset_label(entry: dict) -> str:
    role = str(entry.get("role", "source data")).replace("_", " ")
    return f"{entry['dataset_id']} · {entry.get('rows', 0)} rows · {role}"


def render_evidence_page(project_root: Path) -> None:
    evidence_dir = project_root / "evidence"
    manifest_path = evidence_dir / "dataset_manifest.json"
    audit_path = evidence_dir / "reproducibility_audit.csv"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    audit = pd.read_csv(audit_path)
    summary = manifest["summary"]

    st.markdown('<div class="eyebrow">Reproducibility and provenance</div>', unsafe_allow_html=True)
    st.title("Evidence & source datasets")
    st.caption(
        "Inspect the compound-level evidence behind each published equation. "
        "The audit distinguishes equation reproduction, explicit holdout sets, "
        "source-table discrepancies, and redistribution restrictions."
    )

    metrics = st.columns(4)
    metrics[0].metric("Published models", summary["models_audited"])
    metrics[1].metric("Models with row-level evidence", summary["published_models_with_row_level_calibration_data"])
    metrics[2].metric("Normalized dataset files", summary["normalized_dataset_files"])
    metrics[3].metric("Source-linked datasets", summary["source_linked_nonredistributed_datasets"])

    audit_tab, data_tab, preview_tab, provenance_tab = st.tabs(
        ["Model-level audit", "Training & validation data", "Plant cuticle", "Licensing & provenance"]
    )
    with preview_tab:
        preview = manifest["research_preview"]
        st.subheader("Plant cuticle · Unpublished research preview")
        st.write(preview["source"])
        st.caption("The published model counts and audit exclude these four models.")
        models = [m for m in load_registry()["models"] if m["id"] in preview["models"]]
        st.dataframe(pd.DataFrame([{
            "Result": model["result_column"],
            "Inputs": ", ".join(model["required_inputs"]),
            "Full n": model["n"],
            "Fit R²": model["r2"],
            "Fit RMSE": model["rmse"],
            "Training n": model["held_out"]["training_n"],
            "Test n": model["held_out"]["test_n"],
            "Test RMSE": model["held_out"]["rmse"],
        } for model in models]), width="stretch", hide_index=True)
        st.write(
            "RMSE is in log units. The application uses full-data fits. Test errors come "
            "from training-only fits evaluated on internal held-out compounds. Some air "
            "reference values share log Kaw with the two-parameter model."
        )
        st.write(preview["checks"])
        st.caption(
            "The original compound tables remain outside this software distribution. "
            "The dataset manifest identifies the source tables and checksums."
        )
        st.download_button(
            "Download plant cuticle model specifications",
            json.dumps(models, ensure_ascii=False, indent=2),
            file_name="plant_cuticle_models.json", mime="application/json",
        )
    with audit_tab:
        display = audit.copy()
        display["Evidence result"] = display["audit_class"].map(STATUS_LABELS).fillna(display["audit_class"])
        display["Available rows"] = pd.to_numeric(display["available_row_count"], errors="coerce").fillna(0).astype(int)
        display["Reported n"] = pd.to_numeric(display["reported_row_count"], errors="coerce").fillna(0).astype(int)
        display["Maximum coefficient difference"] = pd.to_numeric(
            display["max_abs_coefficient_delta"], errors="coerce"
        )
        st.dataframe(
            display[[
                "model_id", "dataset_id", "Available rows", "Reported n",
                "Maximum coefficient difference", "Evidence result", "audit_note",
            ]].rename(columns={
                "model_id": "Model", "dataset_id": "Audit dataset", "audit_note": "Audit note",
            }),
            width="stretch",
            hide_index=True,
        )
        discrepancy_count = int(
            (audit["audit_class"] == "published_equation_verified_with_row_count_discrepancy").sum()
        )
        st.info(
            f"{discrepancy_count} model entries share two underlying sensory endpoints "
            "whose supplied table row counts differ from the n reported in the paper. "
            "The equations reproduce, and the discrepancy is retained rather than silently dropping rows."
        )
        first, second = st.columns(2)
        first.download_button(
            "Download model audit (CSV)", audit_path.read_bytes(),
            file_name="partition_model_reproducibility_audit.csv", mime="text/csv",
        )
        second.download_button(
            "Download dataset manifest (JSON)", manifest_path.read_bytes(),
            file_name="partition_dataset_manifest.json", mime="application/json",
        )

    with data_tab:
        downloadable = manifest.get("datasets", [])
        source_only = manifest.get("source_only_datasets", [])
        all_entries = downloadable + source_only
        selected_id = st.selectbox(
            "Select a source dataset", [entry["dataset_id"] for entry in all_entries],
            format_func=lambda value: _dataset_label(next(entry for entry in all_entries if entry["dataset_id"] == value)),
        )
        selected = next(entry for entry in all_entries if entry["dataset_id"] == selected_id)
        facts = st.columns(4)
        facts[0].metric("Rows", selected.get("rows", 0))
        facts[1].metric("Role", str(selected.get("role", "")).replace("_", " "))
        facts[2].metric("Model count", len(selected.get("model_ids", [])))
        download_enabled = bool(selected.get("download_enabled", False))
        facts[3].metric("Download", "Available" if download_enabled else "Official source only")
        st.write(f"**Models:** {', '.join(selected.get('model_ids', []))}")
        st.write(f"**Source location:** {selected.get('source_location', '')}")
        st.write(f"**Source licence:** {selected.get('source_license', 'See cited publication')}")
        if selected.get("note"):
            st.caption(selected["note"])

        file_value = selected.get("file")
        if download_enabled and file_value:
            dataset_path = project_root / file_value
            frame = pd.read_csv(dataset_path)
            st.dataframe(frame, width="stretch", hide_index=True, height=420)
            st.download_button(
                "Download selected dataset (CSV)", dataset_path.read_bytes(),
                file_name=dataset_path.name, mime="text/csv", key=f"download_{selected_id}",
            )
        else:
            st.warning(
                "The source rows were used to verify the equation but are not republished "
                "as a transformed CSV under this software release. Use the official source."
            )
            if selected.get("source_url"):
                st.link_button("Open the official source", selected["source_url"])

    with provenance_tab:
        st.markdown("### What is included")
        st.write(
            "Normalized CSV files retain compound names, source row identifiers, observed "
            "responses, predictors, and calibration/validation roles where supplied. File "
            "hashes and row counts are recorded in the downloadable manifest."
        )
        st.markdown("### External data licences")
        for source in manifest.get("external_sources", []):
            st.markdown(
                f"- **{source['name']}** — {source['license']}; "
                f"row data redistributed: {'yes' if source['row_data_redistributed'] else 'no'}. "
                f"DOI: `{source['doi']}`"
            )
        st.markdown("### Interpretation")
        st.write(
            "An equation can be reproducible even when an exact holdout membership list is "
            "not supplied. Conversely, a validation table can be present without being the "
            "dataset used to obtain the final full-data equation. The manifest records these "
            "distinctions for each property."
        )
