"""Semantic, temporal and statistical validation of candidate indicators."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from pca_cooperativas.transformation.account_mapping import PCA_FAMILIES
from pca_cooperativas.transformation.identifiers import normalize_identifier
from pca_cooperativas.transformation.monetary_values import convert_balance_series

CREDIT_ACCOUNTS = {
    "78183",
    "78191",
    "78192",
    "78193",
    "23349",
    "23350",
    "23351",
    "23352",
    "23353",
    "23354",
    "23355",
    "23356",
    "23357",
    "24454",
    "113786",
    "113787",
}
CAPITAL_ACCOUNTS = {"79649", "79662", "79664"}


def _family(indicator_id: str) -> str:
    return next(
        (
            family
            for family, indicators in PCA_FAMILIES.items()
            if indicator_id in indicators
        ),
        "",
    )


def _mapping(path: Path) -> list[dict[str, object]]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["indicators"]


def build_indicator_accounting_review(
    catalog: pd.DataFrame,
    candidates: pd.DataFrame,
    mapping: list[dict[str, object]],
) -> pd.DataFrame:
    """Combine controlled mapping decisions with every supporting catalog row."""
    rows = []
    for indicator in mapping:
        if indicator["status"] not in {"candidate", "needs_review"}:
            continue
        identifier = str(indicator["id"])
        account = normalize_identifier(indicator.get("account"))
        matches = (
            catalog.loc[catalog["Conta"].astype(str).eq(account)]
            if account
            else catalog.merge(
                candidates.loc[
                    candidates["indicator_concept"].eq(identifier),
                    [
                        "TipoInstituicao",
                        "NumeroRelatorio",
                        "Conta",
                        "NomeColuna",
                    ],
                ].drop_duplicates(),
                on=[
                    "TipoInstituicao",
                    "NumeroRelatorio",
                    "Conta",
                    "NomeColuna",
                ],
                how="inner",
            )
        )
        alternatives = " | ".join(sorted(matches["Conta"].astype(str).unique()))
        if matches.empty:
            rows.append(
                {
                    "indicator_id": identifier,
                    "indicator_concept": identifier,
                    "pca_family": _family(identifier),
                    "institution_type": indicator.get("institution_type"),
                    "report_number": indicator.get("report_number"),
                    "report_name": "",
                    "group": "",
                    "account": "",
                    "column_name": "",
                    "official_description": "",
                    "unit": indicator.get("unit"),
                    "observed_coverage": 0.0,
                    "minimum": pd.NA,
                    "median": pd.NA,
                    "maximum": pd.NA,
                    "negative_count": 0,
                    "zero_count": 0,
                    "suspected_accounting_nature": indicator.get(
                        "accounting_nature"
                    ),
                    "suspected_stock_or_flow": indicator.get("stock_or_flow"),
                    "alternative_accounts": "",
                    "selected_account": "",
                    "validation_status": "unavailable",
                    "validation_evidence": "sem correspondência textual inequívoca",
                    "unresolved_questions": indicator.get("notes"),
                }
            )
            continue
        for match in matches.itertuples(index=False):
            status = "ambiguous"
            evidence = "múltiplas contas ou definição ainda não confirmada"
            if identifier in {
                "indice_de_basileia",
                "patrimonio_de_referencia",
                "imobilizacao",
                "despesas_administrativas",
                "quantidade_de_operacoes",
                "quantidade_de_clientes",
            }:
                status = "probable"
                evidence = "descrição oficial específica; escala/período ainda pendente"
            selected_account = ""
            if identifier == "carteira_de_credito":
                if str(match.TipoInstituicao) == "3" and str(match.Conta) == "78191":
                    status = "probable"
                    selected_account = "78191"
                    evidence = (
                        "conta bruta individual; reconcilia com provisão "
                        "e carteira líquida"
                    )
                elif str(match.Conta) in {"78183", "78193"}:
                    status = "rejected"
                    evidence = (
                        "não representa carteira bruta: classificada ou líquida"
                    )
            if identifier == "provisoes" and str(match.Conta) == "78192":
                if str(match.TipoInstituicao) == "3":
                    status = "probable"
                    selected_account = "78192"
                    evidence = (
                        "provisão individual negativa; reconcilia "
                        "exatamente com 78191/78193"
                    )
            if account and status == "probable":
                selected_account = account
            rows.append(
                {
                    "indicator_id": identifier,
                    "indicator_concept": identifier,
                    "pca_family": _family(identifier),
                    "institution_type": match.TipoInstituicao,
                    "report_number": match.NumeroRelatorio,
                    "report_name": match.NomeRelatorio,
                    "group": match.Grupo,
                    "account": match.Conta,
                    "column_name": match.NomeColuna,
                    "official_description": match.DescricaoColuna,
                    "unit": indicator.get("unit"),
                    "observed_coverage": round(
                        100
                        * match.institutions_with_value
                        / match.institutions_total,
                        2,
                    ),
                    "minimum": match.minimum_value,
                    "median": match.median_value,
                    "maximum": match.maximum_value,
                    "negative_count": match.negative_values_count,
                    "zero_count": match.zero_values_count,
                    "suspected_accounting_nature": indicator.get(
                        "accounting_nature"
                    ),
                    "suspected_stock_or_flow": indicator.get("stock_or_flow"),
                    "alternative_accounts": alternatives,
                    "selected_account": selected_account,
                    "validation_status": status,
                    "validation_evidence": evidence,
                    "unresolved_questions": indicator.get("notes"),
                }
            )
    return pd.DataFrame(rows)


def _numeric_reports(reports: pd.DataFrame) -> pd.DataFrame:
    result = reports.copy()
    converted = convert_balance_series(result["Saldo"])
    result["value"] = converted["saldo_numerico"]
    result["conversion_valid"] = converted["conversao_valida"]
    return result


def reconcile_credit_accounts(reports: pd.DataFrame) -> pd.DataFrame:
    """Document credit accounts and test, rather than assume, their identities."""
    numeric = _numeric_reports(reports)
    credit = numeric.loc[numeric["Conta"].isin(CREDIT_ACCOUNTS)].copy()
    pivot = credit.pivot_table(
        index=["TipoInstituicao", "NumeroRelatorio", "CodInst"],
        columns="Conta",
        values="value",
        aggfunc="first",
    )
    relationship = pivot.dropna(subset=["78191", "78192", "78193"])
    relationship["residual_gross_plus_provision_minus_net"] = (
        relationship["78191"] + relationship["78192"] - relationship["78193"]
    )
    rows = []
    for keys, group in credit.groupby(
        [
            "TipoInstituicao",
            "NumeroRelatorio",
            "NomeRelatorio",
            "Grupo",
            "Conta",
            "NomeColuna",
            "DescricaoColuna",
        ],
        dropna=False,
    ):
        level, report, report_name, group_name, account, column, description = keys
        rel = (
            relationship.xs((level, report), level=(0, 1), drop_level=False)
            if (level, report) in relationship.index.droplevel(2)
            else relationship.iloc[0:0]
        )
        residual = rel["residual_gross_plus_provision_minus_net"]
        rows.append(
            {
                "TipoInstituicao": level,
                "NumeroRelatorio": report,
                "NomeRelatorio": report_name,
                "Grupo": group_name,
                "Conta": account,
                "NomeColuna": column,
                "DescricaoColuna": description,
                "institutions_total": group["CodInst"].nunique(),
                "institutions_with_value": group.loc[
                    group["conversion_valid"], "CodInst"
                ].nunique(),
                "minimum": group["value"].min(),
                "median": group["value"].median(),
                "maximum": group["value"].max(),
                "negative_count": int(group["value"].lt(0).sum()),
                "zero_count": int(group["value"].eq(0).sum()),
                "related_formula_tested": (
                    "78191 + 78192 = 78193"
                    if account in {"78191", "78192", "78193"}
                    else "nenhuma fórmula assumida para esta conta"
                ),
                "comparable_institutions": len(rel),
                "matches_with_tolerance_0_01": int(residual.abs().le(0.01).sum()),
                "median_residual": residual.median() if len(rel) else pd.NA,
                "maximum_absolute_residual": (
                    residual.abs().max() if len(rel) else pd.NA
                ),
                "reconciliation_status": (
                    "confirmed"
                    if account in {"78191", "78192", "78193"}
                    and len(rel)
                    and residual.abs().le(0.01).all()
                    else "ambiguous"
                ),
                "divergence_notes": (
                    "resíduos compatíveis com arredondamento"
                    if len(rel) and residual.abs().le(0.01).all()
                    else (
                        "faixas AA-H, totais e contagens exigem definição "
                        "antes de qualquer agregação"
                    )
                ),
            }
        )
    return pd.DataFrame(rows)


def review_capital_accounts(reports: pd.DataFrame) -> pd.DataFrame:
    """Review scale, signs, coverage and integration of prudential accounts."""
    numeric = _numeric_reports(reports)
    capital = numeric.loc[numeric["Conta"].isin(CAPITAL_ACCOUNTS)]
    rows = []
    for keys, group in capital.groupby(
        [
            "TipoInstituicao",
            "NumeroRelatorio",
            "NomeRelatorio",
            "Conta",
            "NomeColuna",
            "DescricaoColuna",
        ],
        dropna=False,
    ):
        level, report, report_name, account, column, description = keys
        values = group["value"].dropna()
        is_ratio = account in {"79662", "79664"}
        rows.append(
            {
                "TipoInstituicao": level,
                "NumeroRelatorio": report,
                "NomeRelatorio": report_name,
                "Conta": account,
                "NomeColuna": column,
                "DescricaoColuna": description,
                "value_nature": "ratio" if is_ratio else "monetary",
                "observed_scale": (
                    "fraction; multiply by 100 only for display"
                    if is_ratio
                    else "absolute monetary value"
                ),
                "institutions_total": group["CodInst"].nunique(),
                "coverage_percentage": round(
                    100 * values.count() / group["CodInst"].nunique(), 2
                ),
                "minimum": values.min(),
                "median": values.median(),
                "maximum": values.max(),
                "negative_count": int(values.lt(0).sum()),
                "zero_count": int(values.eq(0).sum()),
                "implausible_limits_count": (
                    int((values.abs() > 2).sum()) if is_ratio else 0
                ),
                "institutional_level": "prudential",
                "individual_integration": "CodInst fallback validated for 753",
                "validation_status": "probable",
                "unresolved_questions": (
                    "investigar denominadores próximos de zero e valores negativos"
                    if is_ratio
                    else "investigar patrimônio de referência negativo"
                ),
            }
        )
    return pd.DataFrame(rows)


def build_temporal_review(mapping: list[dict[str, object]]) -> pd.DataFrame:
    """Expose temporal assumptions separately from accounting selection."""
    return pd.DataFrame(
        [
            {
                "indicator_id": item["id"],
                "accounting_nature": item["accounting_nature"],
                "stock_or_flow": item["stock_or_flow"],
                "temporal_nature": item["temporal_nature"],
                "aggregation_rule": item["aggregation_rule"],
                "annualization_rule": item["annualization_rule"],
                "temporal_validation_status": item["temporal_validation_status"],
                "notes": item["notes"],
            }
            for item in mapping
        ]
    )


def extract_account(
    reports: pd.DataFrame,
    level: int,
    report_number: int,
    account: str,
) -> pd.Series:
    """Extract one unambiguous account series indexed by normalized CodInst."""
    mask = (
        pd.to_numeric(reports["TipoInstituicao"], errors="coerce").eq(level)
        & reports["NumeroRelatorio"].astype(str).eq(str(report_number))
        & reports["Conta"].astype(str).eq(account)
    )
    values = reports.loc[mask, ["CodInst", "Saldo"]].copy()
    if values["CodInst"].duplicated().any():
        raise ValueError(f"ambiguous account join for {account}")
    values["value"] = convert_balance_series(values["Saldo"])["saldo_numerico"]
    return values.set_index("CodInst")["value"]


def audit_zero_deposits(
    snapshot: pd.DataFrame,
    population: pd.DataFrame,
    reports: pd.DataFrame,
) -> pd.DataFrame:
    """Keep and explain zero deposits while adding alternative funding accounts."""
    zeros = snapshot.loc[snapshot["depositos_total"].eq(0)].copy()
    extra_columns = ["CodInst", "Td", "Tc"]
    zeros = zeros.merge(
        population[extra_columns].drop_duplicates("CodInst"),
        on="CodInst",
        how="left",
    )
    zeros["captacoes_resumo"] = zeros["CodInst"].map(
        extract_account(reports, 3, 1, "78185")
    )
    deposit_accounts = ["78282", "78283", "78284", "78285", "78286"]
    for account in deposit_accounts:
        zeros[f"deposito_componente_{account}"] = zeros["CodInst"].map(
            extract_account(reports, 3, 3, account)
        )
    zeros["provável_explicação"] = np.where(
        zeros["captacoes_resumo"].fillna(0).gt(0),
        "captações positivas apesar de depósito total zero; revisar outras fontes",
        "depósitos e captações resumo zerados; validar modelo operacional",
    )
    zeros["validation_status"] = "probable"
    quartiles = (
        snapshot["ativo_total"]
        .quantile([0, 0.25, 0.5, 0.75, 1])
        .to_numpy()
        .copy()
    )
    quartiles[0] = -np.inf
    quartiles[-1] = np.inf
    zeros["faixa_de_ativo"] = pd.cut(
        zeros["ativo_total"],
        bins=np.unique(quartiles),
        labels=["Q1", "Q2", "Q3", "Q4"][: len(np.unique(quartiles)) - 1],
        include_lowest=True,
    )
    zeros["grupo_institucional"] = zeros["financial_join_code"]
    for column, output in (
        ("Uf", "zeros_na_UF"),
        ("Tcb", "zeros_no_Tcb"),
        ("Td", "zeros_no_Td"),
        ("Tc", "zeros_no_Tc"),
        ("grupo_institucional", "zeros_no_grupo"),
        ("faixa_de_ativo", "zeros_na_faixa_de_ativo"),
    ):
        zeros[output] = zeros.groupby(column, dropna=False)["CodInst"].transform(
            "size"
        )
    return zeros


def calculate_outlier_audit(
    snapshot: pd.DataFrame, indicators: list[str]
) -> pd.DataFrame:
    """Calculate five exploratory outlier diagnostics without removing values."""
    rows = []
    for indicator in indicators:
        values = pd.to_numeric(snapshot[indicator], errors="coerce")
        mean, std = values.mean(), values.std(ddof=0)
        median = values.median()
        mad = (values - median).abs().median()
        q1, q3 = values.quantile([0.25, 0.75])
        iqr = q3 - q1
        zscore = (values - mean) / std if std else pd.Series(0.0, index=values.index)
        robust = (
            0.6745 * (values - median) / mad
            if mad
            else pd.Series(0.0, index=values.index)
        )
        rank = values.rank(method="min", ascending=False)
        for index in snapshot.index:
            value = values.at[index]
            rows.append(
                {
                    "CodInst": snapshot.at[index, "CodInst"],
                    "NomeInstituicao": snapshot.at[index, "NomeInstituicao"],
                    "indicator": indicator,
                    "value": value,
                    "z_score": zscore.at[index],
                    "robust_z_score": robust.at[index],
                    "flag_z_score_3": abs(zscore.at[index]) > 3,
                    "flag_robust_z_score_3_5": abs(robust.at[index]) > 3.5,
                    "flag_1_5_iqr": not q1 - 1.5 * iqr <= value <= q3 + 1.5 * iqr,
                    "flag_3_iqr": not q1 - 3 * iqr <= value <= q3 + 3 * iqr,
                    "flag_10_iqr": not q1 - 10 * iqr <= value <= q3 + 10 * iqr,
                    "percentile_rank": values.rank(pct=True).at[index],
                    "ranking_position": int(rank.at[index]),
                    "possible_conversion_error": False,
                    "treatment_status": "keep_pending_analysis",
                }
            )
    return pd.DataFrame(rows)


def build_derived_indicators(
    snapshot: pd.DataFrame,
    reports: pd.DataFrame,
) -> pd.DataFrame:
    """Calculate only ratios whose base accounts have supporting evidence."""
    result = snapshot.copy()
    result["carteira_credito_bruta"] = result["CodInst"].map(
        extract_account(reports, 3, 2, "78191")
    )
    result["provisao_credito_contabil"] = result["CodInst"].map(
        extract_account(reports, 3, 2, "78192")
    )
    result["unexpected_provision_sign"] = result[
        "provisao_credito_contabil"
    ].gt(0)
    result["indice_basileia"] = result["CodInst"].map(
        extract_account(reports, 1, 1, "79664")
    )
    result["indice_imobilizacao"] = result["CodInst"].map(
        extract_account(reports, 1, 1, "79662")
    )
    result["log_ativo_total"] = np.log1p(result["ativo_total"].where(lambda x: x >= 0))
    result["patrimonio_sobre_ativo"] = (
        result["patrimonio_liquido"] / result["ativo_total"].replace(0, np.nan)
    )
    result["depositos_sobre_ativo"] = (
        result["depositos_total"] / result["ativo_total"].replace(0, np.nan)
    )
    result["resultado_sobre_ativo"] = (
        result["resultado_liquido"] / result["ativo_total"].replace(0, np.nan)
    )
    result["credito_sobre_ativo"] = (
        result["carteira_credito_bruta"] / result["ativo_total"].replace(0, np.nan)
    )
    valid_provision_ratio = result["carteira_credito_bruta"].gt(0) & result[
        "provisao_credito_contabil"
    ].le(0)
    result["provisao_sobre_credito"] = (
        -result["provisao_credito_contabil"].where(valid_provision_ratio)
        / result["carteira_credito_bruta"].where(valid_provision_ratio)
    )
    result["provisao_sobre_credito_missing_reason"] = np.select(
        [
            result["carteira_credito_bruta"].isna()
            | result["provisao_credito_contabil"].isna(),
            result["carteira_credito_bruta"].le(0),
            result["provisao_credito_contabil"].gt(0),
        ],
        [
            "conta_base_ausente",
            "carteira_credito_nao_positiva",
            "sinal_provisao_positivo_inesperado",
        ],
        default="",
    )
    result["resultado_sobre_patrimonio"] = (
        result["resultado_liquido"]
        / result["patrimonio_liquido"].where(lambda x: x > 0)
    )
    return result


def build_ratio_integrity_audit(
    snapshot: pd.DataFrame,
    derived: pd.DataFrame,
) -> pd.DataFrame:
    """Recalculate ratios after explicit CodInst joins, never positional alignment."""
    if snapshot["CodInst"].duplicated().any() or derived["CodInst"].duplicated().any():
        raise ValueError("ratio audit requires unique CodInst in both inputs")
    base_columns = [
        "CodInst",
        "ativo_total",
        "patrimonio_liquido",
        "resultado_liquido",
        "depositos_total",
    ]
    derived_columns = [
        "CodInst",
        "carteira_credito_bruta",
        "provisao_credito_contabil",
        "resultado_sobre_ativo",
        "resultado_sobre_patrimonio",
        "credito_sobre_ativo",
        "patrimonio_sobre_ativo",
        "depositos_sobre_ativo",
        "provisao_sobre_credito",
    ]
    aligned = snapshot[base_columns].merge(
        derived[derived_columns],
        on="CodInst",
        how="outer",
        validate="one_to_one",
        indicator=True,
    ).rename(columns={"_merge": "merge_status"})
    definitions = {
        "resultado_sobre_ativo": (
            "resultado_liquido",
            "ativo_total",
            lambda numerator, denominator: numerator / denominator
            if denominator > 0
            else np.nan,
        ),
        "resultado_sobre_patrimonio": (
            "resultado_liquido",
            "patrimonio_liquido",
            lambda numerator, denominator: numerator / denominator
            if denominator > 0
            else np.nan,
        ),
        "credito_sobre_ativo": (
            "carteira_credito_bruta",
            "ativo_total",
            lambda numerator, denominator: numerator / denominator
            if denominator > 0
            else np.nan,
        ),
        "patrimonio_sobre_ativo": (
            "patrimonio_liquido",
            "ativo_total",
            lambda numerator, denominator: numerator / denominator
            if denominator > 0
            else np.nan,
        ),
        "depositos_sobre_ativo": (
            "depositos_total",
            "ativo_total",
            lambda numerator, denominator: numerator / denominator
            if denominator > 0
            else np.nan,
        ),
        "provisao_sobre_credito": (
            "provisao_credito_contabil",
            "carteira_credito_bruta",
            lambda numerator, denominator: -numerator / denominator
            if denominator > 0 and numerator <= 0
            else np.nan,
        ),
    }
    rows = []
    for ratio, (numerator_column, denominator_column, formula) in definitions.items():
        for row in aligned.itertuples(index=False):
            numerator = getattr(row, numerator_column)
            denominator = getattr(row, denominator_column)
            stored = getattr(row, ratio)
            if pd.isna(numerator) or pd.isna(denominator):
                recalculated = np.nan
                reason = "conta_base_ausente"
            else:
                recalculated = formula(numerator, denominator)
                reason = ""
                if denominator <= 0:
                    reason = "denominador_nao_positivo"
                if ratio == "provisao_sobre_credito" and numerator > 0:
                    reason = "sinal_provisao_positivo_inesperado"
            difference = (
                recalculated - stored
                if pd.notna(recalculated) and pd.notna(stored)
                else np.nan
            )
            both_missing = pd.isna(recalculated) and pd.isna(stored)
            rows.append(
                {
                    "CodInst": row.CodInst,
                    "indicator": ratio,
                    "same_CodInst_match": row.merge_status == "both",
                    "positional_alignment_used": False,
                    "unique_CodInst": True,
                    "numerator_name": numerator_column,
                    "numerator_used": numerator,
                    "denominator_name": denominator_column,
                    "denominator_used": denominator,
                    "recalculated_value": recalculated,
                    "stored_value": stored,
                    "difference": difference,
                    "missing_reason": reason,
                    "validation_passed": bool(
                        row.merge_status == "both"
                        and (
                            both_missing
                            or (
                                pd.notna(difference)
                                and abs(difference) <= 1e-12
                            )
                        )
                    ),
                }
            )
    return pd.DataFrame(rows)


def audit_suspicious_correlation(
    derived: pd.DataFrame,
    ratio_audit: pd.DataFrame,
) -> pd.DataFrame:
    """Recalculate the suspicious profitability/credit relationship robustly."""
    columns = [
        "CodInst",
        "NomeInstituicao",
        "resultado_sobre_ativo",
        "credito_sobre_ativo",
    ]
    data = derived[columns].dropna().copy()
    full_pearson = data["resultado_sobre_ativo"].corr(
        data["credito_sobre_ativo"], method="pearson"
    )
    full_spearman = data["resultado_sobre_ativo"].corr(
        data["credito_sobre_ativo"], method="spearman"
    )
    quantiles = data[
        ["resultado_sobre_ativo", "credito_sobre_ativo"]
    ].quantile([0.01, 0.99])
    trimmed_mask = pd.Series(True, index=data.index)
    for column in ("resultado_sobre_ativo", "credito_sobre_ativo"):
        trimmed_mask &= data[column].between(
            quantiles.at[0.01, column], quantiles.at[0.99, column]
        )
    trimmed = data.loc[trimmed_mask]
    trimmed_pearson = trimmed["resultado_sobre_ativo"].corr(
        trimmed["credito_sobre_ativo"], method="pearson"
    )
    trimmed_spearman = trimmed["resultado_sobre_ativo"].corr(
        trimmed["credito_sobre_ativo"], method="spearman"
    )
    no_outlier = pd.Series(True, index=data.index)
    for column in ("resultado_sobre_ativo", "credito_sobre_ativo"):
        q1, q3 = data[column].quantile([0.25, 0.75])
        iqr = q3 - q1
        no_outlier &= data[column].between(q1 - 10 * iqr, q3 + 10 * iqr)
    robust = data.loc[no_outlier]
    robust_pearson = robust["resultado_sobre_ativo"].corr(
        robust["credito_sobre_ativo"], method="pearson"
    )
    robust_spearman = robust["resultado_sobre_ativo"].corr(
        robust["credito_sobre_ativo"], method="spearman"
    )
    standardized = data[
        ["resultado_sobre_ativo", "credito_sobre_ativo"]
    ].apply(lambda values: (values - values.mean()) / values.std(ddof=0))
    data["apparent_influence"] = standardized.abs().sum(axis=1)
    selected_indices: dict[int, set[str]] = {}
    for column in ("resultado_sobre_ativo", "credito_sobre_ativo"):
        for index in data.nlargest(5, column).index:
            selected_indices.setdefault(index, set()).add(f"maior_{column}")
        for index in data.nsmallest(5, column).index:
            selected_indices.setdefault(index, set()).add(f"menor_{column}")
    for index in data.nlargest(10, "apparent_influence").index:
        selected_indices.setdefault(index, set()).add("maior_influencia_aparente")
    formula_errors = ratio_audit.loc[
        ratio_audit["indicator"].isin(
            ["resultado_sobre_ativo", "credito_sobre_ativo"]
        )
        & ~ratio_audit["validation_passed"]
    ]
    conclusion = (
        "correlação sensível a extremos; fórmulas por CodInst foram validadas"
        if formula_errors.empty
        else "há falhas de integridade de fórmula a investigar"
    )
    rows = []
    for index, categories in selected_indices.items():
        row = data.loc[index]
        rows.append(
            {
                "CodInst": row["CodInst"],
                "NomeInstituicao": row["NomeInstituicao"],
                "observation_role": " | ".join(sorted(categories)),
                "pearson_full": full_pearson,
                "spearman_full": full_spearman,
                "pearson_percentiles_1_99_removed": trimmed_pearson,
                "spearman_percentiles_1_99_removed": trimmed_spearman,
                "pearson_without_10_iqr": robust_pearson,
                "spearman_without_10_iqr": robust_spearman,
                "observations_full": len(data),
                "observations_percentiles_1_99_removed": len(trimmed),
                "observations_without_10_iqr": len(robust),
                "resultado_sobre_ativo_recalculado": row[
                    "resultado_sobre_ativo"
                ],
                "credito_sobre_ativo_recalculado": row["credito_sobre_ativo"],
                "apparent_influence_score": row["apparent_influence"],
                "provisional_conclusion": conclusion,
                "possible_formula_error": not formula_errors.empty,
            }
        )
    return pd.DataFrame(rows)


def preliminary_feature_set() -> pd.DataFrame:
    """Propose a balanced set without automatically including ambiguity."""
    definitions = [
        (
            "log_ativo_total",
            "size_and_growth",
            "confirmed",
            "porte",
            "higher",
            "main_candidate",
        ),
        (
            "resultado_sobre_ativo",
            "profitability_and_efficiency",
            "probable",
            "rentabilidade",
            "higher",
            "blocked",
        ),
        (
            "resultado_sobre_patrimonio",
            "profitability_and_efficiency",
            "probable",
            "rentabilidade",
            "higher",
            "sensitivity_only",
        ),
        (
            "credito_sobre_ativo",
            "credit_risk",
            "probable",
            "credito",
            "mixed",
            "main_candidate",
        ),
        (
            "provisao_sobre_credito",
            "credit_risk",
            "probable",
            "risco_credito",
            "lower",
            "main_candidate",
        ),
        (
            "patrimonio_sobre_ativo",
            "capital_and_structure",
            "confirmed",
            "capital",
            "higher",
            "main_candidate",
        ),
        (
            "depositos_sobre_ativo",
            "capital_and_structure",
            "confirmed",
            "funding",
            "mixed",
            "main_candidate",
        ),
        (
            "indice_basileia",
            "capital_and_structure",
            "probable",
            "capital_regulatorio",
            "higher",
            "sensitivity_only",
        ),
        (
            "indice_imobilizacao",
            "capital_and_structure",
            "probable",
            "imobilizacao",
            "lower",
            "sensitivity_only",
        ),
    ]
    return pd.DataFrame(
        [
            {
                "indicator": identifier,
                "pca_family": family,
                "include_in_future_pca": role == "main_candidate",
                "inclusion_reason": (
                    "evidência confirmada"
                    if status == "confirmed"
                    else "inclusão preliminar condicionada à validação pendente"
                ),
                "redundancy_group": group,
                "expected_direction": direction,
                "validation_status": status,
                "feature_role": role,
            }
            for identifier, family, status, group, direction, role in definitions
        ]
    )


def feature_correlations(
    values: pd.DataFrame,
    features: pd.DataFrame,
    derived_mapping: list[dict[str, object]],
) -> pd.DataFrame:
    """Calculate Pearson/Spearman correlations and semantic redundancy flags."""
    included = features.loc[features["include_in_future_pca"], "indicator"].tolist()
    formula_parts = {
        item["id"]: {
            normalize_identifier(item.get("numerator")),
            normalize_identifier(item.get("denominator")),
        }
        - {""}
        for item in derived_mapping
    }
    rows = []
    for left_index, left in enumerate(included):
        for right in included[left_index + 1 :]:
            pair = values[[left, right]].dropna()
            shared = formula_parts.get(left, set()) & formula_parts.get(right, set())
            for method in ("pearson", "spearman"):
                correlation = pair[left].corr(pair[right], method=method)
                rows.append(
                    {
                        "feature_left": left,
                        "feature_right": right,
                        "method": method,
                        "correlation": correlation,
                        "absolute_correlation_above_0_90": (
                            abs(correlation) > 0.9
                            if not math.isnan(correlation)
                            else False
                        ),
                        "shared_numerator_or_denominator": " | ".join(sorted(shared)),
                        "both_measure_size": left.startswith("log_ativo")
                        and right.startswith("log_ativo"),
                        "probable_accounting_duplication": (
                            bool(shared) and abs(correlation) > 0.9
                        ),
                        "observations": len(pair),
                    }
                )
    return pd.DataFrame(rows)
