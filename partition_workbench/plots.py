"""Consistent interactive figures for the workbench."""

from __future__ import annotations

from typing import Mapping, Sequence

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


NAVY = "#102a43"
TEAL = "#0f766e"
AMBER = "#d97706"


def estimate_bar(results: pd.DataFrame) -> go.Figure:
    figure = px.bar(
        results,
        x="estimate",
        y="model",
        orientation="h",
        color="family",
        color_discrete_map={
            "Two-parameter LFER": TEAL,
            "Abraham pp-LFER": AMBER,
        },
        labels={"estimate": "Model response (log10 scale)", "model": ""},
    )
    figure.update_layout(
        template="plotly_white",
        height=max(360, 48 * len(results) + 120),
        margin=dict(l=20, r=20, t=40, b=20),
        legend_title_text="Input route",
        font=dict(color=NAVY),
    )
    return figure


def descriptor_profile(values: Mapping[str, float], required: Sequence[str]) -> go.Figure:
    labels = list(required)
    radii = [float(values[label]) for label in labels]
    figure = go.Figure(
        go.Bar(
            x=labels,
            y=radii,
            marker_color=TEAL,
            hovertemplate="%{x}: %{y:.4f}<extra></extra>",
        )
    )
    figure.update_layout(
        template="plotly_white",
        height=330,
        margin=dict(l=20, r=20, t=30, b=20),
        xaxis_title="Required descriptor",
        yaxis_title="Input value",
        font=dict(color=NAVY),
    )
    return figure

def tissue_distribution_bar(distribution: pd.DataFrame) -> go.Figure:
    """Show the phase-resolved distribution of one chemical in each tissue."""

    ordered = distribution.sort_values(["tissue", "phase_order"])
    phase_colors = {
        "Water": "#9bd3e3",
        "Storage lipid": "#e9a23b",
        "Phospholipid": "#d96c3b",
        "Albumin": "#4d8c74",
        "Structural protein": "#674c8c",
    }
    figure = px.bar(
        ordered,
        x="tissue",
        y="relative_percent",
        color="phase",
        category_orders={
            "tissue": list(dict.fromkeys(ordered["tissue"].tolist())),
            "phase": list(dict.fromkeys(ordered["phase"].tolist())),
        },
        color_discrete_map=phase_colors,
        custom_data=["log_k_phase_water", "composition_fraction", "log_k_tissue_water"],
        labels={
            "tissue": "Tissue or fluid",
            "relative_percent": "Relative distribution (%)",
            "phase": "Phase",
        },
    )
    figure.update_traces(
        hovertemplate=(
            "Tissue: %{x}<br>Phase: %{fullData.name}<br>"
            "Relative distribution: %{y:.3f}%<br>"
            "log Kphase-water: %{customdata[0]:.3f}<br>"
            "Tissue fraction: %{customdata[1]:.5f}<br>"
            "log Ktissue-water: %{customdata[2]:.3f}<extra></extra>"
        )
    )
    figure.update_layout(
        template="plotly_white",
        barmode="stack",
        height=500,
        margin=dict(l=20, r=20, t=35, b=20),
        yaxis=dict(range=[0, 100]),
        legend_title_text="Tissue phase",
        font=dict(color=NAVY),
    )
    return figure

def tissue_distribution_heatmap(distribution: pd.DataFrame) -> go.Figure:
    """Create the interactive Figure 4-style tissue-phase heatmap."""

    ordered = distribution.sort_values(["tissue", "phase_order", "source_row"])
    chemicals = list(dict.fromkeys(ordered["pfas"].tolist()))
    tissue_order = list(dict.fromkeys(ordered["tissue"].tolist()))
    phase_order = list(dict.fromkeys(ordered["phase"].tolist()))
    row_labels = [f"{tissue} · {phase}" for tissue in tissue_order for phase in phase_order]
    matrix = (
        ordered.assign(row=lambda frame: frame["tissue"] + " · " + frame["phase"])
        .pivot(index="row", columns="pfas", values="relative_percent")
        .reindex(index=row_labels, columns=chemicals)
    )
    figure = go.Figure(
        go.Heatmap(
            z=matrix.to_numpy(dtype=float),
            x=chemicals,
            y=row_labels,
            zmin=0,
            zmax=100,
            colorscale=[
                [0.00, "#f7fbff"],
                [0.10, "#d8edf3"],
                [0.30, "#8bc4c7"],
                [0.55, "#3a8f8c"],
                [0.80, "#1d5f66"],
                [1.00, "#102a43"],
            ],
            colorbar=dict(title="Relative<br>distribution (%)"),
            hovertemplate=(
                "Chemical: %{x}<br>Tissue and phase: %{y}<br>"
                "Relative distribution: %{z:.2f}%<extra></extra>"
            ),
        )
    )
    for boundary in range(1, len(tissue_order)):
        figure.add_hline(
            y=boundary * len(phase_order) - 0.5,
            line_width=2,
            line_color="white",
        )
    figure.update_layout(
        template="plotly_white",
        height=720,
        margin=dict(l=20, r=20, t=35, b=120),
        xaxis=dict(title="Neutral PFAS in Table S8", tickangle=-55),
        yaxis=dict(title="", autorange="reversed"),
        font=dict(color=NAVY),
    )
    return figure
