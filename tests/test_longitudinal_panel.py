"""Unit tests for longitudinal extraction and panel construction."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest

from pca_cooperativas.extraction.ifdata_client import (
    REGISTRY_COLUMNS,
    REPORT_COLUMNS,
)
from pca_cooperativas.extraction.longitudinal import (
    YEAR_MONTHS,
    extract_period,
    file_sha256,
    quarter_directory_name,
)
from pca_cooperativas.longitudinal_panel import write_panel_formats
from pca_cooperativas.transformation.longitudinal_panel import (
    build_entries_exits,
    build_quarter_population,
    calculate_panel_indicators,
    consecutive_period_pairs,
    panel_coverage,
    quarter_anomalies,
    reconcile_quarter_credit,
)


def registry_frame() -> pd.DataFrame:
    row = {column: "" for column in REGISTRY_COLUMNS.split(",")}
    row.update(
        {
            "CodInst": "0001",
            "NomeInstituicao": "Cooperativa Um",
            "Tcb": "B3S",
            "Td": "I",
            "Tc": "2",
            "Atividade": "Crédito misto",
            "Situacao": "A",
            "Uf": "SP",
            "Municipio": "Cidade",
        }
    )
    return pd.DataFrame([row])


def report_frame(level: int = 3, code: str = "0001") -> pd.DataFrame:
    row = {column: "" for column in REPORT_COLUMNS.split(",")}
    row.update(
        {
            "TipoInstituicao": str(level),
            "CodInst": code,
            "AnoMes": "202412",
            "NomeRelatorio": "Resumo",
            "NumeroRelatorio": "1",
            "Conta": "78182",
            "NomeColuna": "Ativo Total",
            "Saldo": "100,0",
        }
    )
    return pd.DataFrame([row])


def test_explicit_twelve_periods_and_quarter_directories() -> None:
    assert len(YEAR_MONTHS) == 12
    assert YEAR_MONTHS[0] == 202203
    assert YEAR_MONTHS[-1] == 202412
    assert quarter_directory_name(202203) == "2022Q1"
    assert quarter_directory_name(202412) == "2024Q4"
    with pytest.raises(ValueError, match="quarter end"):
        quarter_directory_name(202401)


def test_manifest_sha_resume_and_force(tmp_path: Path) -> None:
    client = Mock()
    client.get_registry.return_value = registry_frame()
    client.get_report.side_effect = lambda _period, level, _report: report_frame(
        level
    )
    manifest = extract_period(client, tmp_path, 202203)
    directory = tmp_path / "2022Q1"
    path = directory / "cadastro_202203.csv"
    assert manifest["files"][0]["sha256"] == file_sha256(path)
    assert manifest["files"][0]["validation_status"] == "valid"
    assert json.loads((directory / "manifest.json").read_text())["AnoMes"] == 202203
    first_calls = client.get_report.call_count
    resumed = extract_period(client, tmp_path, 202203)
    assert client.get_report.call_count == first_calls
    assert all(item["download_status"] == "reused" for item in resumed["files"])
    extract_period(client, tmp_path, 202203, force=True)
    assert client.get_report.call_count == first_calls * 2


def test_population_is_classified_independently_per_quarter() -> None:
    registry = registry_frame()
    active = build_quarter_population(registry, report_frame(), 202203)
    inactive_registry = registry.assign(Situacao="I")
    inactive = build_quarter_population(
        inactive_registry, report_frame(), 202206
    )
    assert bool(active.loc[0, "included_in_analytical_population"])
    assert not bool(inactive.loc[0, "included_in_analytical_population"])


def base_panel() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "AnoMes": ["202203", "202206"],
            "CodInst": ["0001", "0001"],
            "NomeInstituicao": ["Coop", "Coop"],
            "ativo_total": [100.0, 250.0],
            "patrimonio_liquido": [20.0, -25.0],
            "resultado_liquido_reportado": [5.0, -2.0],
            "depositos_total": [50.0, 150.0],
            "carteira_credito_bruta": [40.0, 100.0],
            "provisao_credito_contabil": [-4.0, -10.0],
            "carteira_credito_liquida": [36.0, 90.0],
            "patrimonio_referencia": [25.0, 30.0],
            "indice_basileia": [0.2, 3.0],
            "indice_imobilizacao": [0.1, 0.2],
            "credit_reconciliation_passed": [True, True],
        }
    )


def test_credit_reconciliation_and_per_period_ratios() -> None:
    reconciliation = reconcile_quarter_credit(base_panel())
    assert reconciliation["validation_passed"].all()
    assert reconciliation["residual"].eq(0).all()
    panel = calculate_panel_indicators(base_panel())
    assert panel.loc[0, "provisao_sobre_credito"] == pytest.approx(0.1)
    assert panel.loc[0, "resultado_liquido_reportado"] == 5
    assert panel.loc[0, "resultado_reportado_sobre_ativo"] == pytest.approx(0.05)
    assert panel[["AnoMes", "CodInst"]].duplicated().sum() == 0


def test_positive_provision_is_not_converted_to_economic_ratio() -> None:
    panel = base_panel().iloc[[0]].copy()
    panel["provisao_credito_contabil"] = 4.0
    calculated = calculate_panel_indicators(panel)
    assert bool(calculated.loc[0, "unexpected_provision_sign"])
    assert pd.isna(calculated.loc[0, "provisao_sobre_credito"])


def test_unbalanced_entries_exits_and_coverage() -> None:
    population = pd.DataFrame(
        {
            "AnoMes": ["202203", "202206", "202206"],
            "CodInst": ["A", "A", "B"],
            "NomeInstituicao": ["A", "A", "B"],
            "Situacao": ["A", "A", "A"],
            "included_in_analytical_population": [True, True, True],
        }
    )
    entries = build_entries_exits(population).set_index("CodInst")
    assert entries.loc["B", "entered_during_window"]
    panel = calculate_panel_indicators(
        pd.concat(
            [
                base_panel(),
                base_panel().iloc[[1]].assign(CodInst="B", NomeInstituicao="B"),
            ],
            ignore_index=True,
        )
    )
    coverage = panel_coverage(panel).set_index("CodInst")
    assert coverage.loc["0001", "number_of_periods"] == 2
    assert not bool(coverage.loc["0001", "complete_12_periods"])
    assert "202209" in coverage.loc["0001", "missing_periods"]


def test_consecutive_periods_and_quarter_anomalies() -> None:
    panel = calculate_panel_indicators(base_panel())
    consecutive = consecutive_period_pairs(panel)
    assert len(consecutive) == 1
    anomalies = quarter_anomalies(
        panel,
        {
            "ativo_total": 1.0,
            "patrimonio_liquido": 1.0,
            "depositos_total": 1.5,
            "carteira_credito_bruta": 1.0,
            "indice_basileia_absolute": 2.0,
        },
    )
    assert "ativo_total_change" in set(anomalies["anomaly"])
    assert "equity_sign_change" in set(anomalies["anomaly"])
    assert "extreme_basel" in set(anomalies["anomaly"])


def test_csv_and_parquet_are_equivalent(tmp_path: Path) -> None:
    panel = calculate_panel_indicators(base_panel())
    csv_path, parquet_path = write_panel_formats(panel, tmp_path)
    csv = pd.read_csv(csv_path, dtype={"CodInst": str, "AnoMes": str})
    parquet = pd.read_parquet(parquet_path)
    parquet["AnoMes"] = parquet["AnoMes"].astype(str)
    assert csv.shape == parquet.shape
    assert csv["CodInst"].tolist() == parquet["CodInst"].tolist()
    assert csv["ativo_total"].tolist() == parquet["ativo_total"].tolist()
