"""Tests for institutional classification and corrected join coverage."""

from __future__ import annotations

import pandas as pd
import pytest

from pca_cooperativas.transformation.institution_population import (
    add_join_codes,
    build_individual_cooperative_population,
    classify_institutions,
    coalesce_join_code,
)
from pca_cooperativas.transformation.join_validation import (
    calculate_corrected_join_coverage,
    validate_no_automatic_consolidated_balance_repetition,
)


def registry_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "CodInst": ["0001", "0002", "0003", "0004", "0005"],
            "NomeInstituicao": [
                "Cooperativa Singular",
                "Central Cooperativa",
                "Confederação Cooperativa",
                "Banco Cooperativo Teste",
                "Cooperativa no nome",
            ],
            "Tcb": ["B3S", "B3C", "B3C", "B1", "N1"],
            "Td": ["I", "I", "I", "I", "I"],
            "Tc": ["2", "2", "2", "2", "2"],
            "Atividade": ["Crédito misto", "null", "null", "null", "null"],
            "Situacao": ["A", "A", "A", "A", "A"],
            "CodConglomeradoFinanceiro": ["", "", "", "", ""],
            "CodConglomeradoPrudencial": ["", "", "", "", ""],
        }
    )


@pytest.mark.parametrize("missing", ["", " ", None, "null", " NULL ", pd.NA])
def test_join_code_falls_back_for_missing_values(missing: object) -> None:
    assert coalesce_join_code(missing, "001234") == "001234"


def test_join_code_prefers_conglomerate_and_preserves_zeroes() -> None:
    assert coalesce_join_code(" 000099 ", "001234") == "000099"


def test_institutional_classification_uses_official_fields_first() -> None:
    classified = classify_institutions(registry_frame())
    assert classified["institution_classification"].tolist() == [
        "cooperativa_singular",
        "cooperativa_central",
        "confederacao_cooperativa",
        "banco_cooperativo",
        "a_validar",
    ]
    assert classified.loc[0, "classification_reason"].startswith("Tcb=B3S")


def test_population_deduplicates_filters_status_and_singulars() -> None:
    registry = registry_frame()
    duplicate = registry.iloc[[0]].copy()
    inactive = registry.iloc[[0]].assign(CodInst="0006", Situacao="I")
    population, stages = build_individual_cooperative_population(
        pd.concat([registry, duplicate, inactive], ignore_index=True)
    )
    assert population["CodInst"].tolist() == ["0001"]
    counts = stages.set_index("etapa")["quantidade"]
    assert counts["total_bruto"] == 7
    assert counts["após_remoção_de_duplicidades"] == 6
    assert counts["após_filtro_de_situação"] == 5
    assert counts["após_filtro_de_cooperativas_singulares"] == 1


def test_add_join_codes_coalesces_financial_and_prudential_codes() -> None:
    population = registry_frame().iloc[:2].copy()
    population["CodConglomeradoFinanceiro"] = [" F1 ", "null"]
    population["CodConglomeradoPrudencial"] = [None, " P2 "]
    result = add_join_codes(population)
    assert result["financial_join_code"].tolist() == ["F1", "0002"]
    assert result["prudential_join_code"].tolist() == ["0001", "P2"]


def test_corrected_coverage_uses_unique_institution_denominator_and_fallback() -> None:
    population = registry_frame().iloc[:2].copy()
    population["institution_classification"] = "cooperativa_singular"
    population["CodConglomeradoFinanceiro"] = ["F1", ""]
    population["CodConglomeradoPrudencial"] = ["P1", ""]
    population = add_join_codes(population)
    population = pd.concat([population, population.iloc[[0]]], ignore_index=True)
    reports = pd.DataFrame(
        {
            "TipoInstituicao": ["1", "2", "2", "3"],
            "CodInst": ["P1", "F1", "0002", "0001"],
            "Conta": ["A", "A", "A", "A"],
        }
    )
    coverage, unmatched, _ = calculate_corrected_join_coverage(
        population, reports, registry_frame()
    )
    financial = coverage.set_index("tipo_instituicao").loc[2]
    assert financial["população_singular_total"] == 2
    assert financial["correspondências_por_código_de_conglomerado"] == 1
    assert financial["correspondências_por_fallback_independente"] == 1
    assert financial["correspondências_totais_únicas"] == 2
    assert unmatched.loc[unmatched["tipo_instituicao"].eq(2)].empty


def test_many_to_one_and_one_to_many_are_detected() -> None:
    population = registry_frame().iloc[:2].copy()
    population["institution_classification"] = "cooperativa_singular"
    population["CodConglomeradoFinanceiro"] = ["F1", "F1"]
    population["CodConglomeradoPrudencial"] = ["", ""]
    population = add_join_codes(population)
    reports = pd.DataFrame(
        {
            "TipoInstituicao": ["2", "2"],
            "CodInst": ["F1", "0001"],
            "Conta": ["A", "A"],
        }
    )
    coverage, _, ambiguous = calculate_corrected_join_coverage(
        population, reports, registry_frame()
    )
    financial = coverage.set_index("tipo_instituicao").loc[2]
    assert financial["relações_muitos_para_um"] == 1
    assert financial["relações_um_para_muitos"] == 1
    assert ambiguous["ambiguity_reason"].str.contains("muitos_para_um").any()
    assert ambiguous["ambiguity_reason"].str.contains("um_para_muitos").any()


def test_consolidated_balance_cannot_be_repeated_automatically() -> None:
    relations = pd.DataFrame(
        {
            "source_CodInst": ["0001", "0002"],
            "destination_code": ["F1", "F1"],
        }
    )
    with pytest.raises(ValueError, match="cannot be repeated"):
        validate_no_automatic_consolidated_balance_repetition(relations)
