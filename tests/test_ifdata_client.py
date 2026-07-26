"""Unit tests for the IFData HTTP client (no real network calls)."""

from __future__ import annotations

from unittest.mock import Mock

import pandas as pd
import pytest
import requests

from pca_cooperativas.extraction.ifdata_client import (
    REGISTRY_COLUMNS,
    REPORT_COLUMNS,
    IFDataClient,
)


def response(content: bytes, status_code: int = 200) -> Mock:
    mocked = Mock()
    mocked.content = content
    mocked.text = content.decode("utf-8-sig")
    mocked.status_code = status_code
    if status_code >= 400:
        mocked.raise_for_status.side_effect = requests.HTTPError(
            f"{status_code} error"
        )
    return mocked


def test_registry_builds_parameters_and_reads_utf8_csv() -> None:
    session = Mock()
    session.get.return_value = response(
        "CodInst,NomeInstituicao\n1,Cooperativa São José\n".encode()
    )
    client = IFDataClient(session=session, timeout=12)

    result = client.get_registry(202412)

    assert result.loc[0, "NomeInstituicao"] == "Cooperativa São José"
    _, kwargs = session.get.call_args
    assert kwargs["params"] == {
        "@AnoMes": 202412,
        "$select": REGISTRY_COLUMNS,
        "$format": "text/csv",
    }
    assert kwargs["timeout"] == 12
    assert kwargs["headers"] == {"Accept": "text/csv"}


def test_report_builds_parameters_and_preserves_balance_text() -> None:
    session = Mock()
    session.get.return_value = response(b'Saldo\n"1.234,56"\n')
    client = IFDataClient(session=session)

    result = client.get_report(202412, 2, 10)

    assert result.loc[0, "Saldo"] == "1.234,56"
    _, kwargs = session.get.call_args
    assert kwargs["params"] == {
        "@AnoMes": 202412,
        "@TipoInstituicao": 2,
        "@Relatorio": "'10'",
        "$select": REPORT_COLUMNS,
        "$format": "text/csv",
    }


@pytest.mark.parametrize("year_month", [202400, 202413, 189912, "202412", True])
def test_invalid_year_month_is_rejected(year_month: object) -> None:
    with pytest.raises(ValueError, match="year_month"):
        IFDataClient(session=Mock()).get_registry(year_month)  # type: ignore[arg-type]


@pytest.mark.parametrize("institution_type", [0, 5, "2", True])
def test_invalid_institution_type_is_rejected(institution_type: object) -> None:
    with pytest.raises(ValueError, match="institution_type"):
        IFDataClient(session=Mock()).get_report(
            202412, institution_type, 1  # type: ignore[arg-type]
        )


@pytest.mark.parametrize("report_number", [0, -1, "1", True])
def test_invalid_report_number_is_rejected(report_number: object) -> None:
    with pytest.raises(ValueError, match="report_number"):
        IFDataClient(session=Mock()).get_report(
            202412, 1, report_number  # type: ignore[arg-type]
        )


def test_empty_response_returns_empty_dataframe() -> None:
    session = Mock()
    session.get.return_value = response(b"")
    result = IFDataClient(session=session).list_reports()
    assert isinstance(result, pd.DataFrame)
    assert result.empty


def test_http_error_is_propagated() -> None:
    session = Mock()
    session.get.return_value = response(b"failure", status_code=503)
    with pytest.raises(requests.HTTPError):
        IFDataClient(session=session).list_reports()
