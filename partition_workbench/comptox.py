"""Secure EPA CompTox retrieval and transparent input selection."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import http.client
import json
import math
import statistics
import time
from typing import Any, Callable, Iterable
import urllib.error
import urllib.parse
import urllib.request

import pandas as pd

from .inputs import henry_to_log_kaw


DEFAULT_BASE_URL = "https://comptox.epa.gov/ctx-api/chemical"
LOG_KOW_NAME = "LogKow: Octanol-Water"
HENRY_NAME = "Henry's Law Constant"


class CompToxError(RuntimeError):
    """Readable error raised for search, authentication, or transport failures."""


@dataclass
class SelectedProperty:
    key: str
    display_name: str
    value: float | None
    basis: str
    flag: str
    flag_label: str
    method: str
    source: str | None = None
    source_url: str | None = None
    model: str | None = None
    original_value: float | None = None
    original_unit: str | None = None
    temperature_c: float | None = None
    experimental_count: int = 0
    experimental_min: float | None = None
    experimental_max: float | None = None
    applicability_domain: str | None = None
    applicability_reason: str | None = None
    warnings: list[str] = field(default_factory=list)
    experimental_records: list[dict[str, Any]] = field(default_factory=list)
    predicted_records: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ChemicalInputBundle:
    identifier: str
    identity: dict[str, Any]
    log_kow: SelectedProperty
    log_kaw: SelectedProperty
    overall_basis: str
    overall_label: str
    retrieved_at: str
    warnings: list[str] = field(default_factory=list)


def _finite(value: object) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _property_rows(rows: Iterable[dict[str, Any]], name: str) -> list[dict[str, Any]]:
    return [row for row in rows if row.get("propName") == name]


def _summary_row(rows: Iterable[dict[str, Any]], name: str) -> dict[str, Any] | None:
    return next((row for row in rows if row.get("propName") == name), None)


def _first_url(rows: Iterable[dict[str, Any]]) -> str | None:
    for row in rows:
        for field_name in ("directUrl", "publicSourceUrl", "qmrfUrl"):
            value = row.get(field_name)
            if value:
                return str(value)
    return None


def _source_names(rows: Iterable[dict[str, Any]]) -> str | None:
    names = sorted(
        {
            str(row.get("sourceName") or row.get("publicSourceName")).strip()
            for row in rows
            if row.get("sourceName") or row.get("publicSourceName")
        }
    )
    return "; ".join(names) if names else None


def _prediction_flag(row: dict[str, Any]) -> tuple[str, str]:
    conclusion = str(row.get("adConclusionGlobal") or "").strip().lower()
    reasoning = str(row.get("adReasoning") or "").strip().lower()
    if conclusion == "outside" or "outside training" in reasoning:
        return "predicted_outside", "Predicted — outside applicability domain"
    if "poor local" in reasoning or "limited" in reasoning:
        return "predicted_limited", "Predicted — limited local representation"
    if conclusion == "inside" and ("good local" in reasoning or "inside training" in reasoning):
        return "predicted_inside", "Predicted — inside applicability domain"
    return "predicted_no_domain", "Predicted — domain information unavailable"


def _prediction_rank(row: dict[str, Any], preferred_model: str) -> tuple[int, float]:
    model = str(row.get("modelName") or "")
    source = str(row.get("sourceName") or "")
    flag, _ = _prediction_flag(row)
    rank = 0
    if model == preferred_model:
        rank += 100
    if source.upper().startswith("OPERA"):
        rank += 50
    rank += {
        "predicted_inside": 20,
        "predicted_limited": 5,
        "predicted_no_domain": 0,
        "predicted_outside": -20,
    }[flag]
    value = _finite(row.get("propValue"))
    return rank, -(abs(value) if value is not None else float("inf"))


def _select_prediction(
    rows: list[dict[str, Any]],
    property_name: str,
    preferred_model: str,
) -> dict[str, Any] | None:
    candidates = [
        row for row in _property_rows(rows, property_name)
        if _finite(row.get("propValue")) is not None
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda row: _prediction_rank(row, preferred_model))


def select_log_kow(
    summary_rows: list[dict[str, Any]],
    experimental_rows: list[dict[str, Any]],
    predicted_rows: list[dict[str, Any]],
) -> SelectedProperty:
    """Select experimental logKow first, then a provenance-rich prediction."""

    summary = _summary_row(summary_rows, LOG_KOW_NAME)
    raw_experimental = _property_rows(experimental_rows, LOG_KOW_NAME)
    raw_predicted = _property_rows(predicted_rows, LOG_KOW_NAME)
    if summary:
        median = _finite(summary.get("experimentalMedian"))
        count = int(_finite(summary.get("experimentalCount")) or 0)
        if median is not None and count > 0:
            warnings: list[str] = []
            if len(raw_experimental) > count:
                warnings.append(
                    "The raw CompTox table contains repeated or source-linked records; "
                    "the EPA experimental summary is used as the default aggregation."
                )
            return SelectedProperty(
                key="log_kow",
                display_name="logKow",
                value=median,
                basis="experimental",
                flag="experimental",
                flag_label="Experimental",
                method="EPA experimental summary median",
                source=_source_names(raw_experimental) or "EPA CompTox",
                source_url=_first_url(raw_experimental),
                original_value=median,
                original_unit=str(summary.get("unit") or "Log10 unitless"),
                experimental_count=count,
                experimental_min=_finite(summary.get("experimentalMin")),
                experimental_max=_finite(summary.get("experimentalMax")),
                warnings=warnings,
                experimental_records=raw_experimental,
                predicted_records=raw_predicted,
            )

    usable = [
        row for row in raw_experimental
        if _finite(row.get("propValue")) is not None
    ]
    if usable:
        values = [_finite(row.get("propValue")) for row in usable]
        numeric_values = [value for value in values if value is not None]
        return SelectedProperty(
            key="log_kow",
            display_name="logKow",
            value=statistics.median(numeric_values),
            basis="experimental",
            flag="experimental",
            flag_label="Experimental",
            method="Median of available experimental records",
            source=_source_names(usable),
            source_url=_first_url(usable),
            original_unit=str(usable[0].get("propUnit") or "Log10 unitless"),
            experimental_count=len(numeric_values),
            experimental_min=min(numeric_values),
            experimental_max=max(numeric_values),
            warnings=["EPA summary statistics were unavailable for this property."],
            experimental_records=raw_experimental,
            predicted_records=raw_predicted,
        )

    selected = _select_prediction(predicted_rows, LOG_KOW_NAME, "OPERA_LogP")
    if selected:
        flag, label = _prediction_flag(selected)
        candidates = [
            _finite(row.get("propValue")) for row in raw_predicted
            if _finite(row.get("propValue")) is not None
        ]
        warnings = []
        if len(candidates) > 1 and max(candidates) - min(candidates) > 0.5:
            warnings.append(
                "Available prediction models differ by more than 0.5 log units."
            )
        return SelectedProperty(
            key="log_kow",
            display_name="logKow",
            value=_finite(selected.get("propValue")),
            basis="predicted",
            flag=flag,
            flag_label=label,
            method=f"{selected.get('modelName') or 'CompTox model'} prediction",
            source=str(selected.get("sourceName") or "EPA CompTox"),
            source_url=_first_url([selected]),
            model=str(selected.get("modelName") or "") or None,
            original_value=_finite(selected.get("propValue")),
            original_unit=str(selected.get("propUnit") or "Log10 unitless"),
            applicability_domain=str(selected.get("adConclusionGlobal") or "") or None,
            applicability_reason=str(selected.get("adReasoning") or "") or None,
            warnings=warnings,
            experimental_records=raw_experimental,
            predicted_records=raw_predicted,
        )

    return SelectedProperty(
        key="log_kow",
        display_name="logKow",
        value=None,
        basis="unavailable",
        flag="unavailable",
        flag_label="Unavailable",
        method="No usable experimental or predicted value",
        experimental_records=raw_experimental,
        predicted_records=raw_predicted,
    )


def canonical_henry_unit(unit: object) -> str | None:
    token = "".join(character for character in str(unit).lower() if character.isalnum())
    aliases = {
        "atmm3mole": "atm m3 mol-1",
        "atmm3mol": "atm m3 mol-1",
        "pam3mole": "Pa m3 mol-1",
        "pam3mol": "Pa m3 mol-1",
        "atmlmole": "atm L mol-1",
        "atmlmol": "atm L mol-1",
    }
    return aliases.get(token)


def select_log_kaw(
    experimental_rows: list[dict[str, Any]],
    predicted_rows: list[dict[str, Any]],
    target_temperature_c: float = 25.0,
) -> SelectedProperty:
    """Derive dimensionless logKaw from a usable Henry volatility constant."""

    raw_experimental = _property_rows(experimental_rows, HENRY_NAME)
    raw_predicted = _property_rows(predicted_rows, HENRY_NAME)
    usable: list[tuple[float, dict[str, Any], str, float]] = []
    for row in raw_experimental:
        value = _finite(row.get("propValue"))
        temperature_c = _finite(row.get("expDetailsTemperatureC"))
        unit = canonical_henry_unit(row.get("propUnit"))
        if value is None or value <= 0 or temperature_c is None or unit is None:
            continue
        log_kaw = henry_to_log_kaw(value, unit, temperature_c + 273.15)
        usable.append((abs(temperature_c - target_temperature_c), row, unit, log_kaw))

    if usable:
        nearest_distance = min(item[0] for item in usable)
        nearest = [item for item in usable if abs(item[0] - nearest_distance) < 1e-9]
        selected_logs = [item[3] for item in nearest]
        representative = nearest[0][1]
        temperature_c = _finite(representative.get("expDetailsTemperatureC"))
        warnings: list[str] = []
        if nearest_distance > 5:
            warnings.append(
                f"The nearest usable experimental Henry record is {nearest_distance:.1f} °C "
                "from the 25 °C reference temperature."
            )
        return SelectedProperty(
            key="log_kaw",
            display_name="logKaw",
            value=statistics.median(selected_logs),
            basis="experimental",
            flag="experimental",
            flag_label="Experimental",
            method="Converted from the nearest-temperature experimental Henry record",
            source=_source_names(item[1] for item in nearest),
            source_url=_first_url(item[1] for item in nearest),
            original_value=_finite(representative.get("propValue")),
            original_unit=str(representative.get("propUnit") or ""),
            temperature_c=temperature_c,
            experimental_count=len(usable),
            experimental_min=min(item[3] for item in usable),
            experimental_max=max(item[3] for item in usable),
            warnings=warnings,
            experimental_records=raw_experimental,
            predicted_records=raw_predicted,
        )

    selected = _select_prediction(predicted_rows, HENRY_NAME, "OPERA_HL")
    if selected:
        original_value = _finite(selected.get("propValue"))
        unit = canonical_henry_unit(selected.get("propUnit"))
        if original_value is not None and original_value > 0 and unit:
            flag, label = _prediction_flag(selected)
            warnings = []
            if raw_experimental:
                warnings.append(
                    "Experimental Henry records were found but lacked a usable "
                    "temperature, unit, or positive numeric value."
                )
            return SelectedProperty(
                key="log_kaw",
                display_name="logKaw",
                value=henry_to_log_kaw(
                    original_value, unit, target_temperature_c + 273.15
                ),
                basis="predicted",
                flag=flag,
                flag_label=label,
                method=(
                    f"Converted from {selected.get('modelName') or 'CompTox'} "
                    f"predicted Henry constant at {target_temperature_c:.1f} °C"
                ),
                source=str(selected.get("sourceName") or "EPA CompTox"),
                source_url=_first_url([selected]),
                model=str(selected.get("modelName") or "") or None,
                original_value=original_value,
                original_unit=str(selected.get("propUnit") or ""),
                temperature_c=target_temperature_c,
                applicability_domain=str(selected.get("adConclusionGlobal") or "") or None,
                applicability_reason=str(selected.get("adReasoning") or "") or None,
                warnings=warnings,
                experimental_records=raw_experimental,
                predicted_records=raw_predicted,
            )

    warning = (
        "Experimental Henry records were present but could not be converted automatically."
        if raw_experimental else ""
    )
    return SelectedProperty(
        key="log_kaw",
        display_name="logKaw",
        value=None,
        basis="unavailable",
        flag="unavailable",
        flag_label="Unavailable",
        method="No usable experimental or predicted Henry constant",
        warnings=[warning] if warning else [],
        experimental_records=raw_experimental,
        predicted_records=raw_predicted,
    )


def overall_basis(log_kow: SelectedProperty, log_kaw: SelectedProperty) -> tuple[str, str]:
    bases = {log_kow.basis, log_kaw.basis}
    if "unavailable" in bases:
        return "incomplete", "Incomplete — one or more inputs unavailable"
    if bases == {"experimental"}:
        return "experimental", "Experimental / Experimental"
    if bases == {"predicted"}:
        return "predicted", "Predicted / Predicted"
    return "mixed", "Experimental / Predicted"


class CompToxClient:
    """Minimal read-only client for EPA CTX Chemical API endpoints."""

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
    ) -> None:
        self.api_key = str(api_key).strip()
        if not self.api_key:
            raise CompToxError("The CompTox API credential is not configured.")
        self.base_url = base_url.rstrip("/")
        self.timeout = float(timeout)

    def _get_json(self, path: str) -> Any:
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
            },
            method="GET",
        )
        transient_codes = {429, 502, 503, 504}
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as error:
                if error.code in transient_codes and attempt < 2:
                    time.sleep(1.0 * (2**attempt))
                    continue
                if error.code in {401, 403}:
                    raise CompToxError("CompTox authentication was rejected.") from error
                if error.code in {400, 404}:
                    raise CompToxError("No exact CompTox match was found.") from error
                if error.code in transient_codes:
                    raise CompToxError(
                        "The EPA CompTox service is temporarily unavailable. "
                        "Try the retrieval again later or enter the values manually."
                    ) from error
                raise CompToxError(f"CompTox returned HTTP {error.code}.") from error
            except (
                urllib.error.URLError,
                http.client.HTTPException,
                OSError,
            ) as error:
                if attempt < 2:
                    time.sleep(1.0 * (2**attempt))
                    continue
                raise CompToxError(
                    "The EPA CompTox connection was interrupted. "
                    "Try the retrieval again later or enter the values manually."
                ) from error
            except json.JSONDecodeError as error:
                raise CompToxError(
                    "CompTox returned an unreadable response."
                ) from error
        raise CompToxError("CompTox could not be reached.")

    def search_exact(self, identifier: str) -> dict[str, Any]:
        word = str(identifier).strip()
        if not word:
            raise CompToxError("Enter a chemical name, CAS RN, DTXSID, or InChIKey.")
        payload = self._get_json(f"/search/equal/{urllib.parse.quote(word, safe='')}")
        matches = payload if isinstance(payload, list) else []
        if not matches:
            raise CompToxError("No exact CompTox match was found.")
        if len(matches) == 1:
            return matches[0]
        normalized = word.casefold()
        exact = [
            row for row in matches
            if normalized in {
                str(row.get("dtxsid") or "").casefold(),
                str(row.get("dtxcid") or "").casefold(),
                str(row.get("casrn") or "").casefold(),
                str(row.get("preferredName") or "").casefold(),
            }
        ]
        if len(exact) == 1:
            return exact[0]
        alternatives = ", ".join(
            f"{row.get('preferredName')} ({row.get('dtxsid')})"
            for row in matches[:5]
        )
        raise CompToxError(
            "The identifier matched multiple substances. Use an exact DTXSID. "
            f"Possible matches: {alternatives}"
        )

    def fetch_inputs(
        self,
        identifier: str,
        target_temperature_c: float = 25.0,
    ) -> ChemicalInputBundle:
        identity = self.search_exact(identifier)
        dtxsid = str(identity.get("dtxsid") or "").strip()
        if not dtxsid:
            raise CompToxError("The exact match does not provide a DTXSID.")
        summary = self._get_json(f"/property/summary/search/by-dtxsid/{dtxsid}")
        experimental = self._get_json(
            f"/property/experimental/search/by-dtxsid/{dtxsid}"
        )
        predicted = self._get_json(
            f"/property/predicted/search/by-dtxsid/{dtxsid}"
        )
        summary_rows = summary if isinstance(summary, list) else []
        experimental_rows = experimental if isinstance(experimental, list) else []
        predicted_rows = predicted if isinstance(predicted, list) else []
        log_kow = select_log_kow(summary_rows, experimental_rows, predicted_rows)
        log_kaw = select_log_kaw(
            experimental_rows, predicted_rows, target_temperature_c
        )
        basis, label = overall_basis(log_kow, log_kaw)
        warnings = list(log_kow.warnings) + list(log_kaw.warnings)
        if identity.get("isMarkush"):
            warnings.append(
                "The matched record is a Markush representation and may not identify "
                "one discrete neutral structure."
            )
        return ChemicalInputBundle(
            identifier=str(identifier).strip(),
            identity=identity,
            log_kow=log_kow,
            log_kaw=log_kaw,
            overall_basis=basis,
            overall_label=label,
            retrieved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            warnings=warnings,
        )


def enrich_table(
    data: pd.DataFrame,
    client: CompToxClient,
    progress: Callable[[int, int], None] | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    """Fill missing two-parameter inputs while preserving supplied values."""

    output = data.copy()
    metadata_columns = {
        "dtxsid": None,
        "comptox_preferred_name": None,
        "log_kow_basis": None,
        "log_kaw_basis": None,
        "comptox_input_basis": None,
        "log_kow_selection": None,
        "log_kaw_selection": None,
        "comptox_retrieved_at": None,
        "comptox_warning": None,
    }
    for column, default in metadata_columns.items():
        if column not in output:
            output[column] = default
    if "log_kow" not in output:
        output["log_kow"] = float("nan")
    if "log_kaw" not in output:
        output["log_kaw"] = float("nan")

    messages: list[str] = []
    total = len(output)
    for position, (index, row) in enumerate(output.iterrows(), start=1):
        if progress:
            progress(position, total)
        identifier = next(
            (
                str(row.get(column)).strip()
                for column in ("dtxsid", "casrn", "name")
                if pd.notna(row.get(column)) and str(row.get(column)).strip()
            ),
            "",
        )
        if not identifier:
            message = f"Row {position}: no DTXSID, CAS RN, or chemical name."
            output.at[index, "comptox_warning"] = message
            messages.append(message)
            continue
        need_kow = pd.isna(row.get("log_kow"))
        need_kaw = pd.isna(row.get("log_kaw"))
        if not need_kow and not need_kaw:
            output.at[index, "log_kow_basis"] = "User supplied"
            output.at[index, "log_kaw_basis"] = "User supplied"
            output.at[index, "comptox_input_basis"] = "User supplied / User supplied"
            continue
        try:
            bundle = client.fetch_inputs(identifier)
        except CompToxError as error:
            message = f"Row {position}: {error}"
            output.at[index, "comptox_warning"] = message
            messages.append(message)
            continue
        output.at[index, "dtxsid"] = bundle.identity.get("dtxsid")
        output.at[index, "comptox_preferred_name"] = bundle.identity.get("preferredName")
        if need_kow and bundle.log_kow.value is not None:
            output.at[index, "log_kow"] = bundle.log_kow.value
            output.at[index, "log_kow_basis"] = bundle.log_kow.flag_label
            output.at[index, "log_kow_selection"] = bundle.log_kow.method
        elif not need_kow:
            output.at[index, "log_kow_basis"] = "User supplied"
        if need_kaw and bundle.log_kaw.value is not None:
            output.at[index, "log_kaw"] = bundle.log_kaw.value
            output.at[index, "log_kaw_basis"] = bundle.log_kaw.flag_label
            output.at[index, "log_kaw_selection"] = bundle.log_kaw.method
        elif not need_kaw:
            output.at[index, "log_kaw_basis"] = "User supplied"
        kow_basis = output.at[index, "log_kow_basis"] or "Unavailable"
        kaw_basis = output.at[index, "log_kaw_basis"] or "Unavailable"
        output.at[index, "comptox_input_basis"] = f"{kow_basis} / {kaw_basis}"
        output.at[index, "comptox_retrieved_at"] = bundle.retrieved_at
        if bundle.warnings:
            output.at[index, "comptox_warning"] = " | ".join(bundle.warnings)
    return output, messages

