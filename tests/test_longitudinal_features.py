"""Tests for 2024Q4 longitudinal feature engineering."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pca_cooperativas.longitudinal_features import write_candidate_formats
from pca_cooperativas.transformation.longitudinal_features import (
    CONFIRMED_MAIN_FEATURES,
    build_candidate_features,
    correlation_sensitivity,
    derive_quarterly_income,
    validate_panel,
    winsorize_frame,
)

PERIODS = [
    "202203",
    "202206",
    "202209",
    "202212",
    "202303",
    "202306",
    "202309",
    "202312",
    "202403",
    "202406",
    "202409",
    "202412",
]


def complete_panel(code: str = "0001") -> pd.DataFrame:
    rows = []
    for index, period in enumerate(PERIODS):
        month = int(period[-2:])
        quarter = month // 3
        year = int(period[:4])
        ytd_income = [1.0, 3.0, 6.0, 10.0][quarter - 1]
        assets = 100.0 + 10 * index
        equity = 20.0 + index
        credit = 50.0 + 5 * index
        provision = -5.0 - 0.5 * index
        deposits = 40.0 + 4 * index
        rows.append(
            {
                "AnoMes": period,
                "CodInst": code,
                "NomeInstituicao": f"Coop {code}",
                "Uf": "SP",
                "Municipio": "Cidade",
                "year": year,
                "quarter_number": quarter,
                "ativo_total": assets,
                "patrimonio_liquido": equity,
                "resultado_liquido_reportado": ytd_income,
                "depositos_total": deposits,
                "carteira_credito_bruta": credit,
                "carteira_credito_liquida": credit + provision,
                "provisao_credito_contabil": provision,
                "log_ativo_total": np.log1p(assets),
                "provisao_sobre_credito": -provision / credit,
                "patrimonio_sobre_ativo": equity / assets,
                "depositos_sobre_ativo": deposits / assets,
                "indice_basileia": 0.2,
                "indice_imobilizacao": 0.1,
                "credit_reconciliation_passed": True,
                "unexpected_provision_sign": False,
            }
        )
    return pd.DataFrame(rows)


def test_q1_q2_q3_q4_and_twelve_month_income() -> None:
    panel = complete_panel()
    derived = derive_quarterly_income(panel)
    values = derived.loc[derived["year"].eq(2024)].sort_values("quarter_number")[
        "resultado_liquido_trimestral_derivado"
    ]
    assert values.tolist() == [1.0, 2.0, 3.0, 4.0]
    candidates, _ = build_candidate_features(panel)
    assert candidates.loc[0, "resultado_12m"] == pytest.approx(10.0)


def test_average_balances_roa_and_roe() -> None:
    candidates, _ = build_candidate_features(complete_panel())
    row = candidates.iloc[0]
    expected_assets = (170 + 210) / 2
    expected_equity = (27 + 31) / 2
    assert row["ativo_medio_12m"] == pytest.approx(expected_assets)
    assert row["patrimonio_medio_12m"] == pytest.approx(expected_equity)
    assert row["roa_12m"] == pytest.approx(10 / expected_assets)
    assert row["roe_12m"] == pytest.approx(10 / expected_equity)


def test_roe_invalid_for_negative_or_sign_changing_equity() -> None:
    panel = complete_panel()
    panel.loc[panel["AnoMes"].eq("202403"), "patrimonio_liquido"] = -1
    candidates, _ = build_candidate_features(panel)
    assert pd.isna(candidates.loc[0, "roe_12m"])
    assert bool(candidates.loc[0, "equity_sign_changed_12m"])


def test_exact_four_quarter_growth_and_percentage() -> None:
    candidates, _ = build_candidate_features(complete_panel())
    row = candidates.iloc[0]
    assert row["crescimento_log_ativo_12m"] == pytest.approx(
        np.log1p(210) - np.log1p(170)
    )
    assert row["crescimento_ativo_12m_pct"] == pytest.approx((210 - 170) / 170)
    assert row["delta_patrimonio_sobre_ativo_12m"] == pytest.approx(
        31 / 210 - 27 / 170
    )
    assert row[
        "delta_patrimonio_sobre_ativo_12m_percentage_points"
    ] == pytest.approx(100 * (31 / 210 - 27 / 170))


def test_percentage_growth_zero_denominator_is_missing_not_zero() -> None:
    panel = complete_panel()
    panel.loc[panel["AnoMes"].eq("202312"), "depositos_total"] = 0
    candidates, _ = build_candidate_features(panel)
    assert pd.isna(candidates.loc[0, "crescimento_depositos_12m_pct"])
    assert (
        candidates.loc[0, "crescimento_depositos_12m_pct_missing_reason"]
        == "prior_denominator_not_positive"
    )


def test_unbalanced_panel_complete_case_and_no_imputation() -> None:
    panel = complete_panel()
    panel = panel.loc[~panel["AnoMes"].eq("202406")]
    candidates, eligibility = build_candidate_features(panel)
    assert not bool(eligibility.loc[0, "four_quarter_results_available"])
    assert not bool(eligibility.loc[0, "eligible_complete_matrix"])
    assert pd.isna(candidates.loc[0, "resultado_12m"])
    assert "quarterly_income_incomplete" in eligibility.loc[
        0, "ineligibility_reasons"
    ]


def test_duplicate_entity_period_is_rejected() -> None:
    panel = complete_panel()
    duplicated = pd.concat([panel, panel.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="unique"):
        validate_panel(duplicated)


def test_correlation_sensitivity_changes_after_extreme_removal() -> None:
    frame = pd.DataFrame(
        {
            "CodInst": [str(index) for index in range(101)],
            "a": np.arange(101, dtype=float),
            "b": np.random.default_rng(1).normal(size=101),
        }
    )
    frame.loc[100, ["a", "b"]] = [10000.0, 10000.0]
    audit = correlation_sensitivity(frame, ["a", "b"])
    pearson = audit.loc[audit["method"].eq("pearson")].iloc[0]
    assert pearson["correlation_full"] > pearson[
        "correlation_without_percentiles_1_99"
    ]


def test_winsorization_only_changes_winsorized_scenario() -> None:
    frame = pd.DataFrame(
        {
            "CodInst": ["1", "2", "3", "4", "5"],
            "feature": [1.0, 2.0, 3.0, 4.0, 1000.0],
        }
    )
    original = frame.copy()
    robust = frame.copy()
    winsorized = winsorize_frame(frame, ["feature"])
    pd.testing.assert_frame_equal(frame, original)
    pd.testing.assert_frame_equal(robust, original)
    assert winsorized["feature"].max() < original["feature"].max()


def test_confirmed_main_matrix_contains_no_temporal_roa() -> None:
    assert "roa_12m" not in CONFIRMED_MAIN_FEATURES
    assert "delta_roa_12m" not in CONFIRMED_MAIN_FEATURES


def test_candidate_csv_and_parquet_are_equivalent(tmp_path: Path) -> None:
    candidates, _ = build_candidate_features(complete_panel())
    csv_path, parquet_path = write_candidate_formats(candidates, tmp_path)
    csv = pd.read_csv(csv_path, dtype={"CodInst": str, "AnoMes": str})
    parquet = pd.read_parquet(parquet_path)
    parquet["AnoMes"] = parquet["AnoMes"].astype(str)
    assert csv.shape == parquet.shape
    assert csv["CodInst"].tolist() == parquet["CodInst"].tolist()
    assert csv["ativo_total"].tolist() == parquet["ativo_total"].tolist()
