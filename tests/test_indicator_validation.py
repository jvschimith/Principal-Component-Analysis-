"""Tests for Sprint 3.1 accounting and indicator validation."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pca_cooperativas.transformation.indicator_validation import (
    audit_suspicious_correlation,
    build_derived_indicators,
    build_ratio_integrity_audit,
    build_temporal_review,
    calculate_outlier_audit,
    extract_account,
    feature_correlations,
    preliminary_feature_set,
    review_capital_accounts,
)


def snapshot_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "CodInst": ["0001", "0002", "0003"],
            "NomeInstituicao": ["A", "B", "C"],
            "ativo_total": [99.0, 0.0, 200.0],
            "patrimonio_liquido": [20.0, -10.0, 100.0],
            "resultado_liquido": [5.0, -2.0, 20.0],
            "depositos_total": [0.0, 0.0, 100.0],
        }
    )


def reports_frame() -> pd.DataFrame:
    rows = []
    for code, credit, provision, basel, immobilization in (
        ("0001", "50,0", "-5,0", "0,15", "0,05"),
        ("0002", "0", "0", "15", "0,10"),
        ("0003", "100,0", "-20,0", "-0,1", "0"),
    ):
        for level, report, account, name, value in (
            ("3", "2", "78191", "Operações de Crédito", credit),
            ("3", "2", "78192", "Provisão", provision),
            ("1", "1", "79664", "Índice de Basileia", basel),
            ("1", "1", "79662", "Índice de Imobilização", immobilization),
        ):
            rows.append(
                {
                    "TipoInstituicao": level,
                    "CodInst": code,
                    "AnoMes": "202412",
                    "NomeRelatorio": "Resumo",
                    "NumeroRelatorio": report,
                    "Grupo": "null",
                    "Conta": account,
                    "NomeColuna": name,
                    "DescricaoColuna": "descrição",
                    "Saldo": value,
                }
            )
    return pd.DataFrame(rows)


def test_derived_ratios_handle_zero_negative_equity_and_log1p() -> None:
    derived = build_derived_indicators(snapshot_frame(), reports_frame())
    assert derived["CodInst"].is_unique
    assert derived.loc[0, "log_ativo_total"] == pytest.approx(np.log1p(99))
    assert pd.isna(derived.loc[1, "patrimonio_sobre_ativo"])
    assert pd.isna(derived.loc[1, "credito_sobre_ativo"])
    assert pd.isna(derived.loc[1, "provisao_sobre_credito"])
    assert pd.isna(derived.loc[1, "resultado_sobre_patrimonio"])
    assert derived.loc[0, "depositos_sobre_ativo"] == 0
    assert derived.loc[0, "resultado_sobre_ativo"] == pytest.approx(5 / 99)
    assert derived.loc[0, "provisao_sobre_credito"] == pytest.approx(0.1)
    assert derived.loc[0, "provisao_credito_contabil"] == -5
    assert not bool(derived.loc[0, "unexpected_provision_sign"])
    assert (
        derived.loc[1, "provisao_sobre_credito_missing_reason"]
        == "carteira_credito_nao_positiva"
    )


def test_positive_provision_is_flagged_and_never_silently_absolute() -> None:
    reports = reports_frame()
    mask = reports["Conta"].eq("78192") & reports["CodInst"].eq("0001")
    reports.loc[mask, "Saldo"] = "5,0"
    derived = build_derived_indicators(snapshot_frame(), reports)
    assert bool(derived.loc[0, "unexpected_provision_sign"])
    assert pd.isna(derived.loc[0, "provisao_sobre_credito"])
    assert (
        derived.loc[0, "provisao_sobre_credito_missing_reason"]
        == "sinal_provisao_positivo_inesperado"
    )


def test_outlier_methods_flag_extreme_and_keep_values() -> None:
    snapshot = pd.DataFrame(
        {
            "CodInst": [str(index) for index in range(21)],
            "NomeInstituicao": ["Coop"] * 21,
            "value": [1.0] * 20 + [1000.0],
        }
    )
    audit = calculate_outlier_audit(snapshot, ["value"])
    extreme = audit.loc[audit["value"].eq(1000)].iloc[0]
    assert bool(extreme["flag_1_5_iqr"])
    assert bool(extreme["flag_10_iqr"])
    assert extreme["treatment_status"] == "keep_pending_analysis"


def test_extract_account_blocks_ambiguous_rows() -> None:
    duplicated = pd.concat([reports_frame().iloc[[0]]] * 2, ignore_index=True)
    with pytest.raises(ValueError, match="ambiguous account join"):
        extract_account(duplicated, 3, 2, "78191")


def test_capital_review_detects_fraction_scale_and_implausible_values() -> None:
    review = review_capital_accounts(reports_frame())
    basel = review.loc[review["Conta"].eq("79664")].iloc[0]
    assert basel["value_nature"] == "ratio"
    assert basel["observed_scale"].startswith("fraction")
    assert basel["implausible_limits_count"] == 1
    assert basel["negative_count"] == 1


def test_temporal_classification_preserves_unknown_flow() -> None:
    mapping = [
        {
            "id": "resultado",
            "accounting_nature": "resultado_contabil",
            "stock_or_flow": "flow",
            "temporal_nature": "unknown",
            "aggregation_rule": "needs_review",
            "annualization_rule": "needs_review",
            "temporal_validation_status": "ambiguous",
            "notes": "período não confirmado",
        }
    ]
    review = build_temporal_review(mapping).iloc[0]
    assert review["temporal_nature"] == "unknown"
    assert review["aggregation_rule"] == "needs_review"


def test_preliminary_set_blocks_ambiguous_or_unknown() -> None:
    features = preliminary_feature_set()
    invalid = features["validation_status"].isin(["ambiguous", "unknown"])
    assert not features.loc[invalid, "include_in_future_pca"].any()
    counts = features.groupby("pca_family")["indicator"].count()
    assert counts["profitability_and_efficiency"] >= 2
    assert counts["credit_risk"] >= 2
    assert counts["capital_and_structure"] >= 2
    roles = features.set_index("indicator")["feature_role"]
    assert roles["log_ativo_total"] == "main_candidate"
    assert roles["resultado_sobre_ativo"] == "blocked"
    assert roles["resultado_sobre_patrimonio"] == "sensitivity_only"
    assert roles["indice_basileia"] == "sensitivity_only"
    main = features.loc[features["include_in_future_pca"], "indicator"]
    assert "resultado_sobre_ativo" not in set(main)
    assert "indice_basileia" not in set(main)


def test_redundancy_detects_shared_denominator_and_high_correlation() -> None:
    values = pd.DataFrame(
        {
            "a": [1.0, 2.0, 3.0, 4.0],
            "b": [2.0, 4.0, 6.0, 8.0],
        }
    )
    features = pd.DataFrame(
        {
            "indicator": ["a", "b"],
            "include_in_future_pca": [True, True],
        }
    )
    mapping = [
        {"id": "a", "numerator": "x", "denominator": "total"},
        {"id": "b", "numerator": "y", "denominator": "total"},
    ]
    correlations = feature_correlations(values, features, mapping)
    assert correlations["absolute_correlation_above_0_90"].all()
    assert correlations["probable_accounting_duplication"].all()
    assert correlations["shared_numerator_or_denominator"].eq("total").all()


def test_ratio_audit_joins_by_codinst_independent_of_order_and_index() -> None:
    snapshot = snapshot_frame()
    derived = build_derived_indicators(snapshot, reports_frame())
    shuffled = derived.sample(frac=1, random_state=1)
    shuffled.index = [100, 200, 300]
    audit = build_ratio_integrity_audit(snapshot, shuffled)
    assert audit["validation_passed"].all()
    assert not audit["positional_alignment_used"].any()
    assert audit["same_CodInst_match"].all()
    with pytest.raises(ValueError, match="unique CodInst"):
        build_ratio_integrity_audit(
            snapshot, pd.concat([derived, derived.iloc[[0]]], ignore_index=True)
        )


def test_suspicious_correlation_is_recalculated_from_ratios() -> None:
    snapshot = snapshot_frame()
    derived = build_derived_indicators(snapshot, reports_frame())
    audit = build_ratio_integrity_audit(snapshot, derived)
    result = audit_suspicious_correlation(derived, audit)
    expected = derived["resultado_sobre_ativo"].corr(
        derived["credito_sobre_ativo"], method="pearson"
    )
    assert result["pearson_full"].iloc[0] == pytest.approx(expected)
    assert not result["possible_formula_error"].any()
