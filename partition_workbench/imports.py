"""Import and normalize general, CompTox-export, and UFZ-LSER tables."""

from __future__ import annotations

import io
import re
from typing import BinaryIO

import pandas as pd


def _normalise_header(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).strip().lower())


ALIASES = {
    "name": {"name", "chemicalname", "compoundname", "substance"},
    "casrn": {"cas", "casrn", "casnumber", "casregistrynumber"},
    "dtxsid": {"dtxsid", "dsstoxsubstanceid"},
    "dtxcid": {"dtxcid", "dsstoxcompoundid"},
    "smiles": {"smiles", "canonicalsmiles", "qsarsmiles"},
    "log_kow": {
        "logkow",
        "logkownonion",
        "octanolwaterpartitioncoefficient",
        "xlogp",
        "logp",
    },
    "log_kaw": {
        "logkaw",
        "loghenrydimensionless",
        "airwaterpartitioncoefficient",
        "dimensionlesshenryconstant",
    },
    "E": {"e", "abrahame", "excessmolarrefraction"},
    "S": {"s", "abrahams", "dipolaritypolarizability"},
    "A": {"a", "abrahama", "hydrogenbondacidity", "hbondacidity"},
    "B": {"b", "abrahamb", "hydrogenbondbasicity", "hbondbasicity"},
    "B0": {"b0", "abrahamb0"},
    "V": {"v", "abrahamv", "mcgowanvolume"},
    "L": {"l", "abrahaml", "logkhexadecaneair"},
    "similarity": {"similarity", "similarityscore", "chemicalsimilarity"},
    "leverage": {"leverage", "hatvalue"},
    "ad_flag": {
        "adflag",
        "applicabilitydomain",
        "applicabilitydomainflag",
        "withinad",
    },
}


def ambiguous_partition_headers(columns) -> bool:
    """Keep ambiguous legacy imports out of the explicit-log cuticle models."""
    ambiguous = {
        "octanolwaterpartitioncoefficient", "airwaterpartitioncoefficient",
        "dimensionlesshenryconstant",
    }
    return any(_normalise_header(column) in ambiguous for column in columns)


def canonicalise_columns(data: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Rename recognized input columns without overwriting duplicates."""

    reverse = {
        alias: canonical
        for canonical, aliases in ALIASES.items()
        for alias in aliases
    }
    rename: dict[object, str] = {}
    used: set[str] = set()
    warnings: list[str] = []
    for column in data.columns:
        exact = str(column).strip()
        canonical = reverse.get(_normalise_header(exact))
        if canonical and canonical not in used:
            rename[column] = canonical
            used.add(canonical)
        elif canonical:
            warnings.append(
                f"Both {rename!r} and {exact!r} map to {canonical}; "
                "the later column was left unchanged."
            )
    normalized = data.rename(columns=rename).copy()
    for numeric in ("log_kow", "log_kaw", "E", "S", "A", "B", "B0", "V", "L"):
        if numeric in normalized:
            normalized[numeric] = pd.to_numeric(
                normalized[numeric], errors="coerce"
            )
    if "B0" in normalized and "B" not in normalized:
        warnings.append(
            "The file contains B0 but not B. B0 is preserved and is not "
            "silently substituted because the published equations require B."
        )
    return normalized, warnings


def read_uploaded_table(upload: BinaryIO, filename: str) -> pd.DataFrame:
    """Read a CSV, XLSX, or legacy XLS upload."""

    suffix = filename.lower().rsplit(".", 1)[-1]
    raw = upload.read()
    if suffix == "csv":
        return pd.read_csv(io.BytesIO(raw))
    if suffix in {"xlsx", "xls"}:
        return pd.read_excel(io.BytesIO(raw))
    raise ValueError("Please upload a CSV, XLSX, or XLS file.")



