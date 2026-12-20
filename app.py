"""Interactive ChemPartition Atlas application."""

from __future__ import annotations

import html
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from partition_workbench.comptox import (
    ChemicalInputBundle,
    CompToxClient,
    CompToxError,
    SelectedProperty,
    enrich_table,
)
from partition_workbench.cuticle import add_cuticle_metadata, is_cuticle, range_check
from partition_workbench.evidence_view import render_evidence_page
from partition_workbench.imports import ambiguous_partition_headers, canonicalise_columns, read_uploaded_table
from partition_workbench.inputs import henry_to_log_kaw
from partition_workbench.models import (
    compatible_models,
    equation_text,
    evaluate_model,
    evaluate_table,
    load_registry,
    reference_for,
)
from partition_workbench.plots import (
    descriptor_profile,
    estimate_bar,
    tissue_distribution_bar,
    tissue_distribution_heatmap,
)
from partition_workbench.tissue_distribution import (
    PHASES,
    TISSUE_COMPOSITIONS,
    TWO_PARAMETER_COEFFICIENTS,
    composition_table,
    load_protein_reference,
    phase_log_partition_values,
    relative_tissue_distribution,
    tissue_distribution_for_compound,
)


PROJECT_ROOT = Path(__file__).resolve().parent
REGISTRY = load_registry()
MODELS = REGISTRY["models"]
VERSION = REGISTRY["release"]
CUTICLE_EXAMPLE = PROJECT_ROOT / "sample_data" / "plant_cuticle_example.csv"
CUTICLE_NOTE = (
    "**Plant cuticle · Unpublished research preview**  \n"
    "Each model predicts log₁₀ of the cuticle-to-water or cuticle-to-air concentration "
    "ratio for neutral compounds at equilibrium. The reference data cover different plant "
    "materials and measurement bases. Results are screening estimates and cannot predict uptake rates."
)

st.set_page_config(
    page_title="ChemPartition Atlas",
    page_icon="⚗️",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown(
    f"<style>{(PROJECT_ROOT / 'styles_v1.css').read_text(encoding='utf-8')}</style>",
    unsafe_allow_html=True,
)


def page_header(eyebrow: str, title: str, text: str) -> None:
    st.markdown(f'<div class="eyebrow">{eyebrow}</div>', unsafe_allow_html=True)
    st.title(title)
    st.caption(text)



def comptox_api_key() -> str:
    """Return the server-side credential without displaying or logging it."""

    try:
        return str(st.secrets.get("CTX_API_KEY", "")).strip()
    except Exception:
        return ""


def property_record_table(records: list[dict], predicted: bool) -> pd.DataFrame:
    """Create a concise public-facing provenance table."""

    if predicted:
        columns = [
            "propName", "propValue", "propUnit", "modelName", "sourceName",
            "adConclusionGlobal", "adReasoning", "qmrfUrl",
        ]
    else:
        columns = [
            "propName", "propValue", "propUnit", "expDetailsTemperatureC",
            "expDetailsPh", "sourceName", "briefCitation", "lsCitation",
            "directUrl",
        ]
    rows = [{column: record.get(column) for column in columns} for record in records]
    return pd.DataFrame(rows).rename(columns={
        "propName": "Property", "propValue": "Value", "propUnit": "Unit",
        "modelName": "Model", "sourceName": "Source",
        "adConclusionGlobal": "Global domain", "adReasoning": "Domain reasoning",
        "qmrfUrl": "Model report", "expDetailsTemperatureC": "Temperature (°C)",
        "expDetailsPh": "pH", "briefCitation": "Brief citation",
        "lsCitation": "Literature citation", "directUrl": "Source record",
    })


def render_property_selection(selection: SelectedProperty) -> None:
    value = "Unavailable" if selection.value is None else f"{selection.value:.4f}"
    display_name = html.escape(selection.display_name)
    flag_label = html.escape(selection.flag_label)
    method = html.escape(selection.method)
    st.markdown(
        f'<div class="input-evidence"><div class="eyebrow">{display_name}</div>'
        f'<span class="input-value">{value}</span>'
        f'<span class="status-pill {selection.flag}">{flag_label}</span>'
        f'<p>{method}</p></div>',
        unsafe_allow_html=True,
    )
    details = []
    if selection.experimental_count:
        details.append(f"Experimental records in summary: {selection.experimental_count}")
    if selection.experimental_min is not None and selection.experimental_max is not None:
        details.append(
            f"Experimental range: {selection.experimental_min:.4g} to "
            f"{selection.experimental_max:.4g}"
        )
    if selection.temperature_c is not None:
        details.append(f"Temperature used: {selection.temperature_c:.1f} °C")
    if selection.source:
        details.append(f"Source: {selection.source}")
    if details:
        st.caption(" · ".join(details))

def render_comptox_bundle(bundle: ChemicalInputBundle) -> None:
    identity = bundle.identity
    st.markdown("### Retrieved chemical and selected inputs")
    identity_columns = st.columns(4)
    identity_columns[0].metric("Preferred name", identity.get("preferredName") or "—")
    identity_columns[1].metric("CAS RN", identity.get("casrn") or "—")
    identity_columns[2].metric("DTXSID", identity.get("dtxsid") or "—")
    identity_columns[3].metric("Input basis", bundle.overall_label)
    left, right = st.columns(2, gap="large")
    with left:
        render_property_selection(bundle.log_kow)
    with right:
        render_property_selection(bundle.log_kaw)
    for warning in bundle.warnings:
        st.warning(warning)
    with st.expander("Inspect experimental and predicted source records"):
        experimental_tab, predicted_tab = st.tabs(["Experimental", "Predicted"])
        experimental_records = (
            bundle.log_kow.experimental_records + bundle.log_kaw.experimental_records
        )
        predicted_records = (
            bundle.log_kow.predicted_records + bundle.log_kaw.predicted_records
        )
        with experimental_tab:
            if experimental_records:
                st.dataframe(
                    property_record_table(experimental_records, predicted=False),
                    width="stretch", hide_index=True,
                )
            else:
                st.info("No experimental logKow or Henry records were returned.")
        with predicted_tab:
            if predicted_records:
                st.dataframe(
                    property_record_table(predicted_records, predicted=True),
                    width="stretch", hide_index=True,
                )
            else:
                st.info("No predicted logKow or Henry records were returned.")


def render_calculation_result(
    model: dict,
    values: dict[str, float],
    species: str,
    bundle: ChemicalInputBundle | None = None,
    manual_details: dict | None = None,
) -> None:
    result = evaluate_model(model, values, species=species)
    left, right = st.columns([0.44, 0.56], gap="large")
    with left:
        native = ""
        if "native_value" in result and "draize" not in model["id"]:
            native = (
                f'<div>Back-transformed threshold: '
                f'<strong>{result["native_value"]:.5g} {model["units"]}</strong></div>'
            )
        st.markdown(
            f'<div class="result-card"><div class="eyebrow">Model estimate</div>'
            f'<span class="value">{result["estimate"]:.4f}</span>'
            f'<div>{model["response_label"]}</div>{native}</div>',
            unsafe_allow_html=True,
        )
        if model.get("species_offsets"):
            st.caption(f"Species used: {species}")
    with right:
        st.plotly_chart(
            descriptor_profile(values, model["required_inputs"]),
            width="stretch", key=f"single_profile_{model['id']}",
        )
    if is_cuticle(model):
        flag = range_check(model, values)
        if flag.startswith("Outside"):
            st.warning(flag + ". Treat this estimate as an extrapolation.")
        else:
            st.caption(flag + ". Individual ranges alone do not establish applicability.")
    if bundle:
        reference = reference_for(model)
        export = pd.DataFrame([{
            "name": bundle.identity.get("preferredName"),
            "casrn": bundle.identity.get("casrn"),
            "dtxsid": bundle.identity.get("dtxsid"),
            "log_kow": values.get("log_kow"),
            "log_kow_basis": bundle.log_kow.flag_label,
            "log_kow_selection": bundle.log_kow.method,
            "log_kaw": values.get("log_kaw"),
            "log_kaw_basis": bundle.log_kaw.flag_label,
            "log_kaw_selection": bundle.log_kaw.method,
            "overall_input_basis": bundle.overall_label,
            "model": model["name"],
            "response": model["response_label"],
            "estimate": result["estimate"],
            "species": species,
            "retrieved_at_utc": bundle.retrieved_at,
            "model_citation": reference["citation"],
        }])
        if is_cuticle(model):
            export.pop("species")
            export[model["result_column"]] = result["estimate"]
            export = add_cuticle_metadata(export, [model])
        st.download_button(
            "Download result with input provenance",
            export.to_csv(index=False).encode("utf-8"),
            file_name="chempartition_atlas_result_with_provenance.csv",
            mime="text/csv", width="stretch", on_click="ignore",
        )

    elif is_cuticle(model):
        export = pd.DataFrame([{
            **values, **(manual_details or {}), model["result_column"]: result["estimate"],
            "model_id": model["id"], "input_basis": "Manual entry",
        }])
        export = add_cuticle_metadata(export, [model])
        st.download_button(
            "Download plant cuticle result", export.to_csv(index=False).encode("utf-8"),
            file_name=f"{model['result_column']}.csv", mime="text/csv", width="stretch", on_click="ignore",
        )


def reference_block(model: dict) -> None:
    reference = reference_for(model)
    with st.expander("Equation, evidence, and citation", expanded=False):
        st.markdown(f'<div class="formula">{equation_text(model)}</div>', unsafe_allow_html=True)
        metrics = st.columns(3)
        metrics[0].metric("Calibration n", model["n"])
        metrics[1].metric("Fit R²", f'{model["r2"]:.3f}')
        metrics[2].metric("Fit RMSE", f'{model["rmse"]:.3f}')
        if is_cuticle(model):
            held = model["held_out"]
            st.caption(
                f"Internal split · {held['training_n']} training, {held['test_n']} held out. "
                f"Test RMSE {held['rmse']:.4f} log units using the training-only fit. "
                "The calculator uses the full-data coefficients. The displayed equation is rounded."
            )
            st.write(f"Concentration ratio · {model['direction']}")
            st.caption("Input ranges observed in the full dataset")
            st.dataframe(pd.DataFrame([
                {"Input": key, "Minimum": low, "Maximum": high}
                for key, (low, high) in model["input_bounds"].items()
            ]), hide_index=True, width="stretch")
            st.download_button(
                "Download full-precision model", json.dumps(model, ensure_ascii=False, indent=2),
                file_name=f"{model['id']}.json", mime="application/json",
            )
        st.write(f'**Model location:** {model["model_location"]}')
        st.write(f'**Applicability:** {model["applicability"]}')
        st.write(reference["citation"])
        if reference.get("doi"):
            st.link_button("Open the publication", reference["doi"])
        else:
            st.caption("Unpublished model · See Evidence & datasets for the calculation checks.")


def overview_page() -> None:
    st.markdown(
        f"""
        <section class="hero">
          <div class="eyebrow">Research software · Version {VERSION}</div>
          <h1>ChemPartition Atlas</h1>
          <p>Estimate plant cuticle partitioning, biological, dermal, sensory and
          passive-sampling properties of neutral organic chemicals from
          logKow and logKaw or Abraham descriptors.</p>
        </section>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("## Two scientifically complementary routes")
    st.markdown(
        """
        <div class="card-grid four-cards">
          <article class="card"><div class="eyebrow">Rapid screening</div>
          <strong>Two-parameter LFERs</strong><p>Supply logKow and dimensionless
          logKaw for cuticle, skin, lipid, protein, blood and sensory endpoints.</p></article>
          <article class="card"><div class="eyebrow">Mechanistic detail</div>
          <strong>Abraham pp-LFERs</strong><p>Supply E, S, A, B, V, and/or L for
          plant cuticle, sensory, air-blood and PE-water models.</p></article>
          <article class="card"><div class="eyebrow">Database bridge</div>
          <strong>UFZ export import</strong><p>Upload an XLS, XLSX, or CSV export.
          Descriptor provenance and applicability-domain columns are preserved.</p></article>
          <article class="card"><div class="eyebrow">Secure retrieval</div>
          <strong>EPA CompTox inputs</strong><p>Retrieve logKow and Henry-law data.
          Experimental values are preferred, while predictions retain explicit
          applicability-domain flags.</p></article>
        </div>
        """,
        unsafe_allow_html=True,
    )
    count_cols = st.columns(4)
    preview_count = sum(m.get("status") == "research_preview" for m in MODELS)
    count_cols[0].metric("Published models", len(MODELS) - preview_count)
    count_cols[1].metric("Research previews", preview_count)
    count_cols[2].metric("Input routes", 4)
    count_cols[3].metric("Supported file types", 3)
    st.info(
        "**Plant cuticle · Research preview**  \n"
        "Choose **Single chemical → Plant cuticle** to estimate log Kcw or log Kca. "
        "To compare all four equations, choose **Batch screening → Naphthalene example**."
    )
    st.markdown("## Recommended workflow")
    st.write(
        "Start with **Single chemical** to understand one equation. Use "
        "**Batch screening** when your input table is ready, then open "
        "**Tissue distribution** for the five-phase liver, muscle, and plasma "
        "analysis. Inspect **Model library** before reporting estimates."
    )
    st.info(
        "This workbench is for research screening. Predictions do not replace "
        "endpoint-specific experiments, and every estimate should be assessed "
        "against the source model's applicability domain."
    )


def select_model(family: str, key_prefix: str) -> dict:
    family_models = [model for model in MODELS if model["family"] == family]
    categories = sorted({model["category"] for model in family_models})
    category = st.selectbox(
        "Scientific category", categories, key=f"{key_prefix}_category"
    )
    candidates = [model for model in family_models if model["category"] == category]
    selected_id = st.selectbox(
        "Property model",
        [model["id"] for model in candidates],
        format_func=lambda model_id: next(
            model["name"] for model in candidates if model["id"] == model_id
        ),
        key=f"{key_prefix}_model_{family}_{category}",
    )
    return next(model for model in candidates if model["id"] == selected_id)


def single_chemical_page() -> None:
    page_header(
        "Guided calculator",
        "Estimate one chemical",
        "Choose an input route, inspect its provenance, and then run a compatible model.",
    )
    family = st.radio(
        "Input route", ["Two-parameter LFER", "Abraham pp-LFER"], horizontal=True
    )
    model = select_model(family, "single")
    st.markdown(f"### {model['name']}")
    if is_cuticle(model):
        st.info(CUTICLE_NOTE)
        if model["direction"] == "cuticle / air":
            st.caption("Some reference values were calculated from water partitioning and log Kaw.")
    species = model.get("default_species", "human")

    if family == "Two-parameter LFER":
        input_mode = st.radio(
            "How should logKow and logKaw be supplied?",
            ["Retrieve from EPA CompTox", "Enter values manually"],
            horizontal=True,
            index=1 if is_cuticle(model) else 0,
            key="cuticle_input_mode" if is_cuticle(model) else "two_parameter_input_mode",
        )
        if input_mode == "Retrieve from EPA CompTox":
            st.caption(
                "Exact matching accepts a chemical name, CAS RN, DTXSID, DTXCID, or InChIKey. "
                "Experimental values are preferred; predictions are used only when a usable "
                "experimental value is unavailable."
            )
            with st.form("comptox_lookup_form"):
                identifier = st.text_input(
                    "Chemical identifier",
                    placeholder="For example: 80-05-7 or DTXSID7020182",
                )
                target_temperature = st.number_input(
                    "Reference temperature for predicted Henry conversion (°C)",
                    min_value=-20.0, max_value=80.0, value=25.0, step=0.5,
                )
                retrieve = st.form_submit_button(
                    "Retrieve and evaluate inputs", type="primary",
                    width="stretch",
                )
            if retrieve:
                key = comptox_api_key()
                if not key:
                    st.error(
                        "The CompTox connection is not configured on this deployment. "
                        "Use manual input or ask the application administrator to configure it."
                    )
                    st.session_state.pop("comptox_bundle", None)
                else:
                    try:
                        with st.spinner("Retrieving experimental and predicted property records…"):
                            st.session_state["comptox_bundle"] = CompToxClient(key).fetch_inputs(
                                identifier, target_temperature_c=target_temperature
                            )
                    except CompToxError as error:
                        st.session_state.pop("comptox_bundle", None)
                        st.error(str(error))
            bundle = st.session_state.get("comptox_bundle")
            if isinstance(bundle, ChemicalInputBundle):
                render_comptox_bundle(bundle)
                if bundle.log_kow.value is None or bundle.log_kaw.value is None:
                    st.error(
                        "A complete two-parameter input pair could not be assembled. "
                        "Inspect the records or use manual input."
                    )
                else:
                    if model.get("species_offsets"):
                        species_options = list(model["species_offsets"])
                        species = st.selectbox(
                            "Species", species_options,
                            index=species_options.index(
                                model.get("default_species", "human")
                            ),
                            key="comptox_species",
                        )
                    if st.button(
                        "Calculate property with the selected inputs",
                        type="primary", width="stretch",
                        key="calculate_comptox_property",
                    ):
                        render_calculation_result(
                            model,
                            {
                                "log_kow": bundle.log_kow.value,
                                "log_kaw": bundle.log_kaw.value,
                            },
                            species,
                            bundle=bundle,
                        )
            reference_block(model)
            return

    values: dict[str, float] = {}
    defaults = {"log_kow": 3.0, "log_kaw": -2.0, "E": 0.70, "S": 0.80,
                "A": 0.10, "B": 0.40, "V": 1.20, "L": 4.00}
    if is_cuticle(model):
        defaults.update(pd.read_csv(CUTICLE_EXAMPLE).iloc[0].to_dict())
        st.caption(
            "Starting log values and descriptors illustrate naphthalene (CAS RN 91-20-3). "
            "Enter your own values for other compounds."
        )
    if family == "Two-parameter LFER":
        kaw_route = st.radio(
            "Air-water input",
            ["Enter dimensionless logKaw", "Convert a Henry constant"],
            horizontal=True,
        )
    manual_details = {}
    with st.form("single_model_form"):
        if family == "Two-parameter LFER":
            first, second = st.columns(2)
            with first:
                values["log_kow"] = st.number_input(
                    "logKow (octanol-water)", value=defaults["log_kow"], format="%.4f"
                )
            with second:
                if kaw_route == "Enter dimensionless logKaw":
                    values["log_kaw"] = st.number_input(
                        "Dimensionless logKaw", value=defaults["log_kaw"],
                        format="%.15g" if is_cuticle(model) else "%.4f"
                    )
                else:
                    h_value = st.number_input(
                        "Henry volatility constant", min_value=1e-20,
                        value=1e-3, format="%.8g"
                    )
                    h_unit = st.selectbox(
                        "Henry constant unit",
                        ["atm m3 mol-1", "Pa m3 mol-1", "atm L mol-1"],
                    )
                    temperature = st.number_input(
                        "Temperature (K)", min_value=1.0, value=298.15, format="%.2f"
                    )
                    values["log_kaw"] = henry_to_log_kaw(
                        h_value, h_unit, temperature
                    )
                    manual_details = {"henry_volatility_constant": h_value, "henry_unit": h_unit,
                                      "temperature_k": temperature}
                    st.caption(
                        f"Converted dimensionless logKaw: {values['log_kaw']:.4f}"
                    )
        else:
            columns = st.columns(min(3, len(model["required_inputs"])))
            for index, descriptor in enumerate(model["required_inputs"]):
                with columns[index % len(columns)]:
                    values[descriptor] = st.number_input(
                        f"{descriptor} descriptor", value=defaults[descriptor],
                        format="%.4f", key=f"descriptor_{model['id']}_{descriptor}",
                    )
        if model.get("species_offsets"):
            species_options = list(model["species_offsets"])
            species = st.selectbox(
                "Species", species_options,
                index=species_options.index(model.get("default_species", "human")),
            )
        submitted = st.form_submit_button(
            "Calculate property", type="primary", width="stretch"
        )
    if submitted:
        render_calculation_result(model, values, species, manual_details=manual_details)
    reference_block(model)

def render_tissue_distribution_result(
    chemical_name: str,
    log_kow: float,
    log_kaw: float,
    bundle: ChemicalInputBundle | None = None,
) -> None:
    """Render a general two-parameter tissue-distribution calculation."""

    distribution = tissue_distribution_for_compound(
        chemical_name, log_kow, log_kaw
    )
    st.markdown(f"### Calculated distribution: {chemical_name}")
    basis = bundle.overall_label if bundle else "User supplied"
    metrics = st.columns(4)
    metrics[0].metric("Chemical", chemical_name)
    metrics[1].metric("logKow", f"{log_kow:.4f}")
    metrics[2].metric("logKaw", f"{log_kaw:.4f}")
    metrics[3].metric("Input basis", basis)

    st.plotly_chart(
        tissue_distribution_bar(distribution),
        width="stretch",
        key="single_chemical_tissue_distribution",
    )
    st.caption(
        "Each bar totals 100%. The coloured sections show the equilibrium "
        "distribution among water, storage lipid, phospholipid, albumin, and "
        "structural protein within that tissue or fluid."
    )

    summary = (
        distribution.pivot_table(
            index="tissue",
            columns="phase",
            values="relative_percent",
            aggfunc="first",
        )
        .reindex(columns=list(PHASES))
        .reset_index()
    )
    tissue_log_k = (
        distribution.groupby("tissue", sort=False)["log_k_tissue_water"]
        .first()
        .rename("log Ktissue-water")
    )
    summary = summary.merge(tissue_log_k, left_on="tissue", right_index=True)
    summary["Dominant phase"] = summary[list(PHASES)].idxmax(axis=1)

    values_tab, coefficients_tab = st.tabs(
        ["Distribution values", "Calculated phase coefficients"]
    )
    with values_tab:
        display = summary.rename(
            columns={phase: f"{phase} (%)" for phase in PHASES}
        ).copy()
        numeric_columns = display.select_dtypes(include="number").columns
        display[numeric_columns] = display[numeric_columns].round(4)
        st.dataframe(display, width="stretch", hide_index=True)

        export = (
            distribution.drop(columns=["source_row", "phase_order"])
            .rename(columns={"pfas": "chemical"})
            .copy()
        )
        export.insert(0, "input_basis", basis)
        if bundle:
            export.insert(0, "dtxsid", bundle.identity.get("dtxsid"))
            export.insert(0, "casrn", bundle.identity.get("casrn"))
            export["log_kow_basis"] = bundle.log_kow.flag_label
            export["log_kaw_basis"] = bundle.log_kaw.flag_label
            export["retrieved_at_utc"] = bundle.retrieved_at
        st.download_button(
            "Download tissue-distribution result",
            export.to_csv(index=False).encode("utf-8"),
            file_name="tissue_distribution_result.csv",
            mime="text/csv",
            width="stretch",
        )
    with coefficients_tab:
        phase_values = phase_log_partition_values(log_kow, log_kaw)
        coefficient_rows = []
        for phase in PHASES:
            lambda1, lambda2, lambda3 = TWO_PARAMETER_COEFFICIENTS[phase]
            coefficient_rows.append(
                {
                    "Phase": phase,
                    "lambda1": lambda1,
                    "lambda2": lambda2,
                    "lambda3": lambda3,
                    "Calculated log Kphase-water": phase_values[phase],
                }
            )
        st.dataframe(
            pd.DataFrame(coefficient_rows).round(4),
            width="stretch",
            hide_index=True,
        )


def render_pfas_reference_heatmap() -> None:
    """Render the published PFAS example used to validate the general method."""

    st.info(
        "This is the published 47-neutral-PFAS example from Table S8 and Figure 4. "
        "It validates the general calculator; it does not define the calculator's "
        "chemical list."
    )
    reference = load_protein_reference()
    distribution = relative_tissue_distribution(reference)
    selection_columns = st.columns([0.35, 0.65], gap="large")
    with selection_columns[0]:
        tissues = st.multiselect(
            "Tissues or fluids",
            list(TISSUE_COMPOSITIONS),
            default=list(TISSUE_COMPOSITIONS),
            key="reference_tissues",
        )
    with selection_columns[1]:
        chemicals = st.multiselect(
            "Published example chemicals",
            reference["pfas"].tolist(),
            default=reference["pfas"].tolist(),
            help="All 47 Table S8 chemicals are displayed by default.",
            key="reference_chemicals",
        )
    if not tissues or not chemicals:
        st.warning("Select at least one tissue and one published example chemical.")
        return

    filtered = distribution[
        distribution["tissue"].isin(tissues)
        & distribution["pfas"].isin(chemicals)
    ].copy()
    st.plotly_chart(
        tissue_distribution_heatmap(filtered),
        width="stretch",
        key="protein_pfas_tissue_heatmap",
    )
    st.caption(
        "Hover over a cell for its percentage. Every tissue-chemical combination "
        "sums to 100% across the five phases."
    )
    st.download_button(
        "Download published-example distributions",
        filtered.drop(columns=["phase_order"]).to_csv(index=False).encode("utf-8"),
        file_name="published_pfas_tissue_phase_distribution.csv",
        mime="text/csv",
        width="stretch",
    )


def render_tissue_method() -> None:
    """Explain the two-parameter calculation and tissue composition basis."""

    st.markdown("### Tissue composition fractions")
    compositions = composition_table()
    for phase in PHASES:
        compositions[phase] = 100.0 * compositions[phase]
    st.dataframe(
        compositions.rename(
            columns={phase: f"{phase} (%)" for phase in PHASES}
        ).round(4),
        width="stretch",
        hide_index=True,
    )
    st.markdown(
        """
        ### Calculation

        For each chemical and phase:

        **log Kphase-water = lambda1 logKow + lambda2 logKaw + lambda3**

        The capacity of a phase is its tissue fraction multiplied by
        10 raised to log Kphase-water. The five capacities are divided by their
        sum to obtain the relative percentage in that tissue. Water has
        Kwater-water = 1. The same sum also gives the tissue-water partition
        coefficient.

        This is a two-parameter LFER calculation. It does not require Abraham
        solvation descriptors. It applies to neutral chemicals and represents
        equilibrium partitioning; ionization, metabolism, active transport, and
        kinetic limitations are outside its scope.

        The phase equations and tissue fractions reproduce the framework used in
        the protein-partitioning paper. The five-phase biological structure follows
        Endo, Brown, and Goss (2013). The published 47-PFAS matrix is retained as a
        validation example, while the calculator accepts any neutral chemical for
        which logKow and logKaw are available.
        """
    )
    st.write(
        "Khawar, M. I.; Arshad, M.; Achterberg, E. P.; Nabi, D. "
        "Streamlining Linear Free Energy Relationships of Proteins through "
        "Dimensionality Analysis and Linear Modeling. Journal of Chemical "
        "Information and Modeling 2024, 64 (24), 9327-9340. "
        "https://doi.org/10.1021/acs.jcim.4c01289"
    )
    st.write(
        "Endo, S.; Brown, T. N.; Goss, K.-U. General Model for Estimating "
        "Partition Coefficients to Organisms and Their Tissues Using the "
        "Biological Compositions and Polyparameter Linear Free Energy "
        "Relationships. Environmental Science & Technology 2013, 47 (12), "
        "6630-6639. https://doi.org/10.1021/es401772m"
    )
    links = st.columns(2)
    links[0].link_button(
        "Open the protein-model paper",
        "https://doi.org/10.1021/acs.jcim.4c01289",
        width="stretch",
    )
    links[1].link_button(
        "Open the tissue-composition model",
        "https://doi.org/10.1021/es401772m",
        width="stretch",
    )


def tissue_distribution_page() -> None:
    page_header(
        "Two-parameter biological distribution",
        "Tissue distribution of a neutral chemical",
        "Search for a chemical or enter logKow and logKaw, then estimate its "
        "equilibrium distribution in liver, muscle, and plasma.",
    )
    st.warning(
        "Use this calculator for the neutral form of a chemical. Ionized species "
        "require an ionization-aware treatment."
    )
    calculator_tab, example_tab, method_tab = st.tabs(
        ["Calculate a chemical", "Published PFAS example", "Method and tissue fractions"]
    )

    with calculator_tab:
        input_mode = st.radio(
            "How should logKow and logKaw be supplied?",
            ["Retrieve from EPA CompTox", "Enter values manually"],
            horizontal=True,
            key="tissue_input_mode",
        )
        if input_mode == "Retrieve from EPA CompTox":
            st.caption(
                "Search by chemical name, CAS RN, DTXSID, DTXCID, or InChIKey. "
                "Experimental values are preferred; a prediction is used only "
                "when a usable experimental value is unavailable."
            )
            with st.form("tissue_comptox_lookup_form"):
                identifier = st.text_input(
                    "Chemical identifier",
                    placeholder="For example: benzene, 71-43-2, or DTXSID3039242",
                    key="tissue_identifier",
                )
                target_temperature = st.number_input(
                    "Reference temperature for predicted Henry conversion (°C)",
                    min_value=-20.0,
                    max_value=80.0,
                    value=25.0,
                    step=0.5,
                    key="tissue_target_temperature",
                )
                retrieve = st.form_submit_button(
                    "Retrieve logKow and logKaw",
                    type="primary",
                    width="stretch",
                )
            if retrieve:
                key = comptox_api_key()
                if not key:
                    st.error(
                        "The CompTox connection is not configured on this deployment. "
                        "Use manual input or ask the application administrator to configure it."
                    )
                    st.session_state.pop("tissue_comptox_bundle", None)
                else:
                    try:
                        with st.spinner("Retrieving experimental and predicted property records…"):
                            st.session_state["tissue_comptox_bundle"] = CompToxClient(
                                key
                            ).fetch_inputs(
                                identifier,
                                target_temperature_c=target_temperature,
                            )
                    except CompToxError as error:
                        st.session_state.pop("tissue_comptox_bundle", None)
                        st.error(str(error))
            bundle = st.session_state.get("tissue_comptox_bundle")
            if isinstance(bundle, ChemicalInputBundle):
                render_comptox_bundle(bundle)
                if bundle.log_kow.value is None or bundle.log_kaw.value is None:
                    st.error(
                        "A complete two-parameter input pair could not be assembled. "
                        "Inspect the records or use manual input."
                    )
                elif st.button(
                    "Calculate tissue distribution",
                    type="primary",
                    width="stretch",
                    key="calculate_retrieved_tissue_distribution",
                ):
                    st.session_state["tissue_calculation"] = {
                        "chemical_name": bundle.identity.get("preferredName")
                        or identifier
                        or "Retrieved chemical",
                        "log_kow": float(bundle.log_kow.value),
                        "log_kaw": float(bundle.log_kaw.value),
                        "bundle": bundle,
                    }
        else:
            kaw_route = st.radio(
                "Air-water input",
                ["Enter dimensionless logKaw", "Convert a Henry constant"],
                horizontal=True,
                key="manual_tissue_kaw_route",
            )
            with st.form("manual_tissue_distribution_form"):
                chemical_name = st.text_input(
                    "Chemical name or identifier",
                    value="Entered chemical",
                    key="manual_tissue_name",
                )
                first, second = st.columns(2)
                with first:
                    log_kow = st.number_input(
                        "logKow (octanol-water)",
                        value=3.0000,
                        format="%.4f",
                        key="manual_tissue_log_kow",
                    )
                with second:
                    if kaw_route == "Enter dimensionless logKaw":
                        log_kaw = st.number_input(
                            "Dimensionless logKaw",
                            value=-2.0000,
                            format="%.4f",
                            key="manual_tissue_log_kaw",
                        )
                    else:
                        h_value = st.number_input(
                            "Henry volatility constant",
                            min_value=1e-20,
                            value=1e-3,
                            format="%.8g",
                            key="manual_tissue_henry",
                        )
                        h_unit = st.selectbox(
                            "Henry constant unit",
                            ["atm m3 mol-1", "Pa m3 mol-1", "atm L mol-1"],
                            key="manual_tissue_henry_unit",
                        )
                        temperature = st.number_input(
                            "Temperature (K)",
                            min_value=1.0,
                            value=298.15,
                            format="%.2f",
                            key="manual_tissue_temperature",
                        )
                        log_kaw = henry_to_log_kaw(h_value, h_unit, temperature)
                        st.caption(f"Converted dimensionless logKaw: {log_kaw:.4f}")
                calculate = st.form_submit_button(
                    "Calculate tissue distribution",
                    type="primary",
                    width="stretch",
                )
            if calculate:
                st.session_state["tissue_calculation"] = {
                    "chemical_name": chemical_name.strip() or "Entered chemical",
                    "log_kow": float(log_kow),
                    "log_kaw": float(log_kaw),
                    "bundle": None,
                }

        calculation = st.session_state.get("tissue_calculation")
        if isinstance(calculation, dict):
            render_tissue_distribution_result(**calculation)

    with example_tab:
        render_pfas_reference_heatmap()
    with method_tab:
        render_tissue_method()


def batch_page() -> None:
    page_header(
        "Screening workspace", "Batch screening",
        "Upload a table, import a UFZ-LSER export or try the naphthalene example.",
    )
    source_type = st.radio(
        "Table source", ["General CSV or Excel table", "UFZ-LSER export", "Naphthalene example"],
        horizontal=True,
    )
    example = source_type == "Naphthalene example"
    if example:
        st.caption("Compare both model families for naphthalene using the study inputs.")
        st.download_button(
            "Download naphthalene inputs", CUTICLE_EXAMPLE.read_bytes(),
            file_name=CUTICLE_EXAMPLE.name, mime="text/csv",
        )
    else:
        uploaded = st.file_uploader(
            "Input table", type=["csv", "xlsx", "xls"],
            help="One chemical per row. Original uploaded files are processed in memory and are not modified.",
        )
    if not example and uploaded is None:
        template = pd.DataFrame([{
            "name": "replace_with_chemical_name", "casrn": "", "dtxsid": "",
            "dtxcid": "", "smiles": "",
            "log_kow": 3.0, "log_kaw": -2.0, "E": 0.7, "S": 0.8,
            "A": 0.1, "B": 0.4, "V": 1.2, "L": 4.0,
        }])
        st.info("Upload a table to begin, or download the editable template below.")
        st.download_button(
            "Download input template", template.to_csv(index=False).encode("utf-8"),
            file_name="chempartition_atlas_input_template.csv", mime="text/csv",
        )
        return
    try:
        raw = pd.read_csv(CUTICLE_EXAMPLE) if example else read_uploaded_table(uploaded, uploaded.name)
        data, warnings = canonicalise_columns(raw)
    except Exception as exc:
        st.error(f"The table could not be read: {exc}")
        return
    if source_type == "UFZ-LSER export":
        st.success(
            "UFZ-LSER export mode is active. Experimental/QSPR labels, similarity, "
            "leverage, and applicability-domain fields are preserved when present."
        )
    for warning in warnings:
        st.warning(warning)
    source_columns = [
        column for column in ("dtxsid", "casrn", "name") if column in data.columns
    ]
    if source_columns and not example:
        st.markdown("### Optional EPA CompTox enrichment")
        st.caption(
            "Fill only missing logKow or logKaw values. Existing values are preserved. "
            "Each retrieved value retains its experimental or predicted basis and selection method."
        )
        fingerprint = (
            f"{uploaded.name}:{len(data)}:"
            f"{int(pd.util.hash_pandas_object(data.astype(str), index=True).sum())}"
        )
        if len(data) > 50:
            st.warning(
                "Interactive enrichment is limited to the first 50 rows per upload. "
                "Split larger input tables into smaller files."
            )
        if st.button(
            "Retrieve missing inputs from EPA CompTox",
            width="stretch",
            disabled=len(data) > 50,
        ):
            key = comptox_api_key()
            if not key:
                st.error(
                    "The CompTox connection is not configured on this deployment."
                )
            else:
                progress_bar = st.progress(0.0, text="Retrieving property records…")
                try:
                    enriched, retrieval_messages = enrich_table(
                        data,
                        CompToxClient(key),
                        progress=lambda done, total: progress_bar.progress(
                            done / max(total, 1),
                            text=f"Retrieved {done} of {total} rows",
                        ),
                    )
                    st.session_state["batch_comptox_fingerprint"] = fingerprint
                    st.session_state["batch_comptox_data"] = enriched
                    st.session_state["batch_comptox_messages"] = retrieval_messages
                except CompToxError as error:
                    st.error(str(error))
                finally:
                    progress_bar.empty()
        if st.session_state.get("batch_comptox_fingerprint") == fingerprint:
            enriched = st.session_state.get("batch_comptox_data")
            if isinstance(enriched, pd.DataFrame):
                data = enriched.copy()
                st.success("CompTox enrichment is attached to this uploaded table.")
                for message in st.session_state.get("batch_comptox_messages", []):
                    st.warning(message)
                st.download_button(
                    "Download enriched input table",
                    data.to_csv(index=False).encode("utf-8"),
                    file_name="chempartition_atlas_enriched_inputs.csv",
                    mime="text/csv",
                    width="stretch",
                )
    elif not example:
        st.info(
            "Add a DTXSID, CAS RN, or chemical-name column to enable EPA CompTox enrichment."
        )
    st.caption(f"{len(data)} {'row' if len(data) == 1 else 'rows'} · {', '.join(map(str, data.columns))}")
    st.dataframe(data.head(50), width="stretch", hide_index=True)
    available = compatible_models(data.columns)
    scope = "Plant cuticle" if example else st.radio(
        "Model scope", ["Published models", "Plant cuticle", "All models"], horizontal=True
    )
    if scope == "Published models":
        available = [m for m in available if not is_cuticle(m)]
    else:
        if scope == "Plant cuticle":
            available = [m for m in available if is_cuticle(m)]
        st.info(CUTICLE_NOTE)
        st.caption(
            "Use log_kow and log_kaw for both two-parameter models. The Abraham water model "
            "uses E, S, B and V. The air model uses E, S, A, B and L. Enter log₁₀ of dimensionless "
            "Kaw. Convert Henry constants before upload."
        )
        if ambiguous_partition_headers(raw.columns):
            st.warning(
                "A partition column does not specify a logarithm. To enable the two-parameter "
                "cuticle models, supply explicit log_kow and log_kaw columns with base-10 values."
            )
            available = [m for m in available if not (
                is_cuticle(m) and m["family"] == "Two-parameter LFER"
            )]
    if not available:
        st.error(
            "No model has all required columns. Supply log_kow and log_kaw, or "
            "the Abraham descriptors required by the selected equation."
        )
        return
    family_filter = st.multiselect(
        "Model families", sorted({model["family"] for model in available}),
        default=sorted({model["family"] for model in available}),
    )
    filtered = [model for model in available if model["family"] in family_filter]
    selected_ids = st.multiselect(
        "Models to calculate", [model["id"] for model in filtered],
        default=[model["id"] for model in filtered],
        format_func=lambda model_id: next(
            f"{model['name']} · {model['family']}"
            for model in filtered if model["id"] == model_id
        ),
    )
    species_models = [
        model for model in filtered
        if model["id"] in selected_ids and model.get("species_offsets")
    ]
    species = "human"
    if species_models:
        common_species = set(species_models[0]["species_offsets"])
        for model in species_models[1:]:
            common_species &= set(model["species_offsets"])
        species = st.selectbox("Species for air-blood models", sorted(common_species))
    if st.button("Run batch calculation", type="primary", width="stretch"):
        selected = [model for model in filtered if model["id"] in selected_ids]
        if not selected:
            st.warning("Select at least one model.")
            return
        cuticle = [m for m in selected if is_cuticle(m)]
        if cuticle:
            reserved = {"cuticle_source", "cuticle_version"}
            for model in cuticle:
                reserved.update([model["result_column"], model["result_column"] + "_range_flag"])
            if reserved.intersection(data.columns):
                st.error("Rename or remove the previous cuticle result columns before recalculating.")
                return
        output = evaluate_table(data, selected, species=species)
        if cuticle:
            output = add_cuticle_metadata(output, cuticle)
            st.caption(
                "Range flags compare individual inputs with the fitted ranges. A blank result indicates "
                "a missing or invalid input. Check applicability even if every input is within range."
            )
        st.success(f"Calculated {len(selected)} {'model' if len(selected) == 1 else 'models'} "
                   f"for {len(output)} input {'row' if len(output) == 1 else 'rows'}.")
        if example:
            st.markdown("### Naphthalene · equilibrium partitioning")
            comparison = {}
            for model in selected:
                column = model["result_column"]
                label = "log Kcw · water" if column.startswith("log_Kcw_") else "log Kca · air"
                comparison.setdefault(model["family"], {})[label] = output.iloc[0][column]
            summary = pd.DataFrame.from_dict(comparison, orient="index")
            summary = summary.reindex(columns=[c for c in ("log Kcw · water", "log Kca · air") if c in summary])
            summary.index.name = "Model family"
            st.dataframe(
                summary.reset_index(), hide_index=True, width="stretch",
                column_config={c: st.column_config.NumberColumn(format="%.4f") for c in summary},
            )
            st.caption("Both ratios use the cuticle concentration in the numerator. The example illustrates how the equations differ for the same compound.")
            with st.expander("Full results and input range checks"):
                st.dataframe(output, width="stretch", hide_index=True)
        else:
            st.dataframe(output, width="stretch", hide_index=True)
        st.download_button(
            "Download complete results as CSV", output.to_csv(index=False).encode("utf-8"),
            file_name="chempartition_atlas_results.csv", mime="text/csv", on_click="ignore",
            width="stretch",
        )
        if len(output) == 1 and not example:
            rows = [
                {"model": model["result_column"] if is_cuticle(model) else model["name"],
                 "family": model["family"], "estimate": output.iloc[0][model["result_column"]]}
                for model in selected
                if pd.notna(output.iloc[0][model["result_column"]])
            ]
            if rows:
                st.plotly_chart(
                    estimate_bar(pd.DataFrame(rows)), width="stretch",
                    key="batch_single_row_chart",
                )


def model_library_page() -> None:
    page_header(
        "Transparent evidence", "Model library",
        "Every calculation is driven by this source-linked registry.",
    )
    table = pd.DataFrame([{
        "Property": model["name"], "Category": model["category"],
        "Input route": model["family"], "Response": model["response_label"],
        "Inputs": ", ".join(model["required_inputs"]), "n": model["n"],
        "Fit R²": model["r2"], "Fit RMSE": model["rmse"],
        "Status": "Unpublished preview" if is_cuticle(model) else "Published",
        "Source": reference_for(model)["short"],
    } for model in MODELS])
    categories = st.multiselect(
        "Filter categories", sorted(table["Category"].unique()),
        default=sorted(table["Category"].unique()),
    )
    families = st.multiselect(
        "Filter input routes", sorted(table["Input route"].unique()),
        default=sorted(table["Input route"].unique()),
    )
    filtered = table[table["Category"].isin(categories) & table["Input route"].isin(families)]
    st.dataframe(filtered, width="stretch", hide_index=True)
    if filtered.empty:
        st.info("Select at least one compatible category and input route.")
        return
    model_id = st.selectbox(
        "Inspect a model", [MODELS[i]["id"] for i in filtered.index],
        format_func=lambda value: next(
            f"{model['name']} · {model['family']}"
            for model in MODELS if model["id"] == value
        ),
    )
    reference_block(next(model for model in MODELS if model["id"] == model_id))


def connections_page() -> None:
    page_header(
        "Input provenance", "Data connections",
        "A practical bridge to external descriptor and partition-property resources.",
    )
    st.markdown("## UFZ-LSER database")
    st.markdown(
        """
        <div class="connection"><strong>Available now: export-and-upload bridge.</strong><br>
        Search the UFZ-LSER database by chemical name, CAS RN, SMILES, or a list;
        export the result to Excel; then upload it under Batch screening. The workbench
        recognizes E, S, A, B, B0, V, and L and preserves similarity, leverage, and
        applicability-domain columns when they are present.</div>
        """, unsafe_allow_html=True,
    )
    st.link_button(
        "Open UFZ-LSER database", "https://web.app.ufz.de/compbc/lserd/public/start/"
    )
    st.warning(
        "Live automatic UFZ retrieval is not enabled in this release. The public "
        "site documents browser search and XLS export but no supported public API, "
        "and its terms do not clearly authorize a third-party public proxy or "
        "republished mirror. A live adapter should be activated only after written "
        "permission or an official API agreement."
    )
    st.markdown("### Descriptor-quality hierarchy")
    st.write(
        "1. Prefer experimental Abraham descriptors when available.\n"
        "2. If QSPR descriptors are used, retain similarity, leverage, and "
        "applicability-domain information.\n"
        "3. Flag estimates outside the descriptor model's domain rather than "
        "presenting them as equally reliable."
    )
    st.markdown("## EPA CompTox")
    if comptox_api_key():
        st.success("Available now: the server-side EPA CompTox connection is configured.")
    else:
        st.warning(
            "The EPA CompTox connection is not configured on this deployment; manual "
            "entry and uploaded tables remain available."
        )
    st.markdown(
        """
        The single-chemical calculator and batch workspace can retrieve missing
        logKow and Henry-law inputs. The selection policy is explicit:

        1. use a usable experimental value when available;
        2. otherwise use a predicted value and retain its model and applicability-domain flag;
        3. convert Henry volatility constants to dimensionless logKaw with the reported
           experimental temperature, or the selected reference temperature for a prediction;
        4. preserve user-supplied values in uploaded tables.

        Credentials are read only from the deployment's protected secrets and are never
        displayed in the interface or included in downloaded results.
        """
    )
    st.link_button(
        "Open EPA CTX Chemical API documentation",
        "https://comptox.epa.gov/ctx-api/docs/chemical.html",
    )
    st.markdown("## Required canonical columns")
    st.dataframe(pd.DataFrame([
        {"Route": "Two-parameter", "Required": "log_kow, log_kaw", "Optional": "name, casrn, dtxsid, dtxcid, smiles"},
        {"Route": "Abraham", "Required": "model-specific subset of E, S, A, B, V, L", "Optional": "B0, similarity, leverage, ad_flag"},
    ]), width="stretch", hide_index=True)


with st.sidebar:
    st.markdown("### ChemPartition Atlas")
    st.caption(f"Chemical partitioning and distribution · v{VERSION}")
    page = st.radio(
        "Navigate",
        ["Overview", "Single chemical", "Batch screening", "Tissue distribution", "Model library", "Evidence & datasets", "Data connections"],
        label_visibility="collapsed",
    )
    st.divider()
    st.caption(
        "Scope: neutral organic chemicals. Always inspect the source model and applicability domain."
    )

if page == "Overview":
    overview_page()
elif page == "Single chemical":
    single_chemical_page()
elif page == "Batch screening":
    batch_page()
elif page == "Tissue distribution":
    tissue_distribution_page()
elif page == "Model library":
    model_library_page()
elif page == "Evidence & datasets":
    render_evidence_page(PROJECT_ROOT)
else:
    connections_page()

st.markdown(
    '<div class="site-footer">ChemPartition Atlas · Research-screening software · '
    'Published equations remain attributable to their cited sources.</div>',
    unsafe_allow_html=True,
)








