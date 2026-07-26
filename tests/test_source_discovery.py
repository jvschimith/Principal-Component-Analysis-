"""Tests for raw persistence and exploratory transformations."""

from __future__ import annotations

import pandas as pd
import pytest

from pca_cooperativas.extraction.raw_persistence import (
    persist_raw,
    raw_filename,
)
from pca_cooperativas.transformation.consolidation import (
    build_consolidation_comparison,
    summarize_join_coverage,
)
from pca_cooperativas.transformation.institution_registry import (
    candidate_mask,
    cooperative_candidate_frequency,
)


def test_raw_persistence_has_deterministic_name(tmp_path) -> None:
    name = raw_filename("report", 202412, 2, 10)
    destination = persist_raw(pd.DataFrame({"Saldo": ["1.234,56"]}), tmp_path, name)
    assert name == "valores_202412_tipo_2_relatorio_10.csv"
    assert destination == tmp_path / name
    assert pd.read_csv(destination, dtype=str).loc[0, "Saldo"] == "1.234,56"


def test_invalid_raw_filename_is_rejected() -> None:
    with pytest.raises(ValueError, match="invalid dataset"):
        raw_filename("report", 202412)


def test_candidate_identification_is_case_and_accent_insensitive() -> None:
    registry = pd.DataFrame(
        {
            "CodInst": ["1", "2", "3"],
            "NomeInstituicao": ["BANCO UM", "COÓPERATIVA DOIS", "Banco Três"],
            "Atividade": ["Cooperativa de Crédito", "Outra", "Banco"],
            "Tcb": ["x", "y", "z"],
            "Td": ["a", "b", "c"],
        }
    )
    assert candidate_mask(registry).tolist() == [True, True, False]
    frequency = cooperative_candidate_frequency(registry)
    assert frequency["quantidade_de_CodInst"].sum() == 3
    assert frequency["candidate_credit_cooperative"].sum() == 2


def test_join_coverage_uses_official_codes_and_counts_cardinality() -> None:
    candidates = pd.DataFrame(
        {
            "CodInst": ["I1", "I2", "I3"],
            "NomeInstituicao": ["Mesmo Nome", "Mesmo Nome", "Terceira"],
            "Tcb": ["t", "t", "t"],
            "Atividade": ["cooper", "cooper", "cooper"],
            "CodConglomeradoFinanceiro": ["F1", "F1", ""],
            "CodConglomeradoPrudencial": ["P1", "P2", "P3"],
        }
    )
    reports = pd.DataFrame(
        {
            "TipoInstituicao": ["1", "1", "2", "2", "3"],
            "CodInst": ["P1", "P1", "F1", "F1", "I1"],
            "Conta": ["A", "B", "A", "B", "A"],
        }
    )

    comparison = build_consolidation_comparison(candidates, reports)
    coverage = summarize_join_coverage(candidates, comparison, reports).set_index(
        "junção"
    )

    assert comparison["presença_no_tipo_1"].tolist() == [False, False, False]
    assert comparison["quantidade_de_contas_tipo_1"].tolist() == [0, 0, 0]
    assert comparison["presença_no_tipo_2"].tolist() == [False, False, False]
    assert comparison["presença_no_tipo_3"].tolist() == [True, False, False]
    financial = coverage.loc["individual_financeiro"]
    assert financial["numero_com_correspondencia"] == 2
    assert financial["percentual_de_cobertura"] == pytest.approx(66.67)
    assert financial["relações_muitos_para_um"] == 1
