"""Tests for identifier, monetary, catalog and snapshot transformations."""

from __future__ import annotations

import pandas as pd
import pytest

from pca_cooperativas.transformation.account_mapping import (
    build_account_catalog,
    build_accounting_validations,
    build_financial_snapshot,
    calculate_snapshot_quality,
)
from pca_cooperativas.transformation.identifiers import (
    normalize_account,
    normalize_identifier,
    normalize_year_month,
)
from pca_cooperativas.transformation.monetary_values import (
    convert_balance_series,
    parse_ifdata_balance,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("001234", "001234"),
        (" 001234 ", "001234"),
        ("", ""),
        (" ", ""),
        ("null", ""),
        ("NaN", ""),
        (None, ""),
        (float("nan"), ""),
    ],
)
def test_identifier_normalization_preserves_zeroes(
    value: object, expected: str
) -> None:
    assert normalize_identifier(value) == expected


def test_account_and_year_month_remain_strings() -> None:
    assert normalize_account("0078182") == "0078182"
    assert normalize_year_month("202412") == "202412"
    with pytest.raises(ValueError, match="AnoMes"):
        normalize_year_month("202413")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("123,45", 123.45),
        ("-123,45", -123.45),
        ("0", 0.0),
        ("1.234,56", 1234.56),
        ("1234.56", 1234.56),
        (" 10,5 ", 10.5),
    ],
)
def test_balance_conversion_valid_formats(raw: str, expected: float) -> None:
    numeric, valid, reason = parse_ifdata_balance(raw)
    assert numeric == pytest.approx(expected)
    assert valid
    assert reason == ""


@pytest.mark.parametrize("raw", ["", " ", None, "null", "R$ 10", "1,2,3", "--2"])
def test_balance_conversion_failures(raw: object) -> None:
    numeric, valid, reason = parse_ifdata_balance(raw)
    assert numeric is None
    assert not valid
    assert reason


def report_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "TipoInstituicao": ["3", "3", "3"],
            "CodInst": ["0001", "0002", "0003"],
            "AnoMes": ["202412"] * 3,
            "NomeRelatorio": ["Resumo"] * 3,
            "NumeroRelatorio": ["1"] * 3,
            "Grupo": ["null"] * 3,
            "Conta": ["78182"] * 3,
            "NomeColuna": ["Ativo Total"] * 3,
            "DescricaoColuna": ["formula"] * 3,
            "Saldo": ["100,00", "null", "inválido"],
        }
    )


def test_account_catalog_calculates_coverage_and_conversion_failures() -> None:
    catalog = build_account_catalog(report_frame())
    assert len(catalog) == 1
    row = catalog.iloc[0]
    assert row["institutions_total"] == 3
    assert row["institutions_with_value"] == 1
    assert row["missing_count"] == 2
    assert row["missing_percentage"] == pytest.approx(66.67)
    assert row["numeric_conversion_failures"] == 1
    assert row["minimum_value"] == pytest.approx(100)


def population_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "CodInst": ["0001", "0002", "07042196"],
            "NomeInstituicao": ["Coop 1", "Coop 2", "UNIVERSICRED"],
            "Uf": ["SP", "MG", "RJ"],
            "Municipio": ["A", "B", "C"],
            "Tcb": ["B3S"] * 3,
            "Atividade": ["Crédito misto"] * 3,
            "Situacao": ["A"] * 3,
            "financial_join_code": ["0001", "0002", "07042196"],
            "prudential_join_code": ["0001", "0002", "07042196"],
        }
    )


def mapping(selected: bool = True) -> list[dict[str, object]]:
    return [
        {
            "id": "ativo_total",
            "status": "selected" if selected else "candidate",
            "source_confirmed": selected,
            "institution_type": 3,
            "report_number": 1,
            "account": "78182",
            "column_name": "Ativo Total",
        }
    ]


def test_snapshot_uses_only_confirmed_and_excludes_unobservable() -> None:
    reports = report_frame().iloc[:2].copy()
    snapshot = build_financial_snapshot(population_frame(), reports, mapping())
    assert snapshot["CodInst"].tolist() == ["0001", "0002"]
    assert "07042196" not in set(snapshot["CodInst"])
    assert "UNIVERSICRED" in set(population_frame()["NomeInstituicao"])
    assert snapshot["CodInst"].is_unique
    assert "ativo_total" in snapshot
    without_selection = build_financial_snapshot(
        population_frame(), reports, mapping(selected=False)
    )
    assert "ativo_total" not in without_selection


def test_snapshot_blocks_ambiguous_indicator_join() -> None:
    duplicated = pd.concat([report_frame().iloc[:1]] * 2, ignore_index=True)
    with pytest.raises(ValueError, match="ambiguous join"):
        build_financial_snapshot(population_frame(), duplicated, mapping())


def test_snapshot_quality_statistics() -> None:
    snapshot = pd.DataFrame(
        {"CodInst": ["1", "2", "3"], "ativo_total": [0.0, -2.0, pd.NA]}
    )
    quality = calculate_snapshot_quality(snapshot, mapping()).iloc[0]
    assert quality["row_count"] == 3
    assert quality["available_count"] == 2
    assert quality["missing_count"] == 1
    assert quality["zero_count"] == 1
    assert quality["negative_count"] == 1
    assert quality["median"] == pytest.approx(-1)


def test_accounting_validations_report_failures_without_correction() -> None:
    snapshot = pd.DataFrame(
        {
            "CodInst": ["1", "2"],
            "ativo_total": [100.0, 50.0],
            "patrimonio_liquido": [20.0, 60.0],
            "resultado_liquido": [5.0, 100.0],
            "depositos_total": [80.0, -1.0],
        }
    )
    validations = build_accounting_validations(snapshot)
    assert (~validations["validation_passed"]).any()
    failed_rules = set(
        validations.loc[~validations["validation_passed"], "validation_rule"]
    )
    assert "patrimonio_liquido_menor_ou_igual_ativo" in failed_rules
    assert "sinal_esperado_depositos_total" in failed_rules


def test_conversion_output_preserves_original_and_audit_fields() -> None:
    converted = convert_balance_series(pd.Series(["1,50", "bad"]))
    assert converted.loc[0, "saldo_original"] == "1,50"
    assert converted.loc[0, "saldo_numerico"] == pytest.approx(1.5)
    assert not bool(converted.loc[1, "conversao_valida"])
    assert converted.loc[1, "motivo_falha_conversao"] == "formato_numerico_invalido"
