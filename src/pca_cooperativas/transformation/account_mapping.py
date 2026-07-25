"""Build the account catalog, indicator candidates and controlled snapshot."""

from __future__ import annotations

import unicodedata
from pathlib import Path

import pandas as pd
import yaml

from pca_cooperativas.transformation.identifiers import (
    normalize_account,
    normalize_institution_code,
    normalize_year_month,
)
from pca_cooperativas.transformation.monetary_values import convert_balance_series

ACCOUNT_KEYS = [
    "TipoInstituicao",
    "NumeroRelatorio",
    "NomeRelatorio",
    "Grupo",
    "Conta",
    "NomeColuna",
    "DescricaoColuna",
]

CONCEPT_TERMS = {
    "ativo_total": ["ativo total"],
    "patrimonio_liquido": ["patrimonio liquido"],
    "carteira_de_credito": ["carteira de credito", "operacoes de credito"],
    "depositos": ["deposito total", "depositos"],
    "captacoes": ["captacoes"],
    "resultado_liquido": ["lucro liquido", "resultado liquido"],
    "receitas_de_intermediacao": ["receitas de intermediacao"],
    "despesas_de_intermediacao": ["despesas de intermediacao"],
    "despesas_administrativas": ["despesas administrativas"],
    "despesas_com_provisoes": ["despesa", "provisao"],
    "indice_de_basileia": ["indice de basileia"],
    "patrimonio_de_referencia": ["patrimonio de referencia"],
    "ativos_ponderados_pelo_risco": ["ativos ponderados", "rwa"],
    "capital_principal": ["capital principal"],
    "imobilizacao": ["imobilizacao"],
    "provisoes": ["provisao"],
    "operacoes_vencidas": ["operacoes vencidas", "vencido"],
    "inadimplencia": ["inadimplencia"],
    "ativos_problematicos": ["ativos problematicos"],
    "carteira_por_nivel_de_risco": ["nivel de risco"],
    "quantidade_de_operacoes": ["quantidade de operacoes"],
    "quantidade_de_clientes": ["quantidade de clientes"],
}

PCA_FAMILIES = {
    "size_and_growth": {
        "ativo_total",
        "patrimonio_liquido",
        "carteira_de_credito",
        "depositos",
        "captacoes",
    },
    "profitability_and_efficiency": {
        "resultado_liquido",
        "receitas_de_intermediacao",
        "despesas_de_intermediacao",
        "despesas_administrativas",
        "despesas_com_provisoes",
    },
    "capital_and_structure": {
        "indice_de_basileia",
        "patrimonio_de_referencia",
        "ativos_ponderados_pelo_risco",
        "capital_principal",
        "imobilizacao",
    },
    "credit_risk": {
        "provisoes",
        "operacoes_vencidas",
        "inadimplencia",
        "ativos_problematicos",
        "carteira_por_nivel_de_risco",
        "quantidade_de_operacoes",
        "quantidade_de_clientes",
    },
}


def _normalize_text(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value))
    return "".join(
        character for character in text if not unicodedata.combining(character)
    ).casefold()


def _family_for_concepts(concepts: set[str]) -> str:
    families = [
        family for family, members in PCA_FAMILIES.items() if concepts & members
    ]
    return " | ".join(families) if families else ""


def build_account_catalog(reports: pd.DataFrame) -> pd.DataFrame:
    """Create account-level coverage and numeric-distribution statistics."""
    required = set(ACCOUNT_KEYS) | {"CodInst", "Saldo"}
    missing = required.difference(reports.columns)
    if missing:
        raise ValueError(f"reports missing columns: {sorted(missing)}")
    working = reports.copy()
    working["CodInst"] = working["CodInst"].map(normalize_institution_code)
    working["Conta"] = working["Conta"].map(normalize_account)
    converted = convert_balance_series(working["Saldo"])
    working = pd.concat([working, converted], axis=1)
    normalized_descriptions = (
        working["NomeColuna"].astype(str)
        + " "
        + working["DescricaoColuna"].astype(str)
    ).map(_normalize_text)
    working["_pca_family"] = normalized_descriptions.map(
        lambda text: _family_for_concepts(
            {
                concept
                for concept, terms in CONCEPT_TERMS.items()
                if any(term in text for term in terms)
            }
        )
    )

    def summarize(group: pd.DataFrame) -> pd.Series:
        numeric = group.loc[group["conversao_valida"], "saldo_numerico"]
        institutions_total = group["CodInst"].nunique()
        with_value = group.loc[group["conversao_valida"], "CodInst"].nunique()
        missing_count = institutions_total - with_value
        return pd.Series(
            {
                "institutions_total": institutions_total,
                "institutions_with_value": with_value,
                "missing_count": missing_count,
                "missing_percentage": (
                    round(100 * missing_count / institutions_total, 2)
                    if institutions_total
                    else 0.0
                ),
                "numeric_conversion_failures": int(
                    (
                        ~group["conversao_valida"]
                        & group["motivo_falha_conversao"].ne("valor_ausente")
                    ).sum()
                ),
                "minimum_value": numeric.min() if not numeric.empty else pd.NA,
                "median_value": numeric.median() if not numeric.empty else pd.NA,
                "maximum_value": numeric.max() if not numeric.empty else pd.NA,
                "negative_values_count": int(numeric.lt(0).sum()),
                "zero_values_count": int(numeric.eq(0).sum()),
                "example_original_values": " | ".join(
                    list(dict.fromkeys(group["saldo_original"].astype(str)))[:3]
                ),
                "pca_family": group["_pca_family"].iloc[0],
            }
        )

    return (
        working.groupby(ACCOUNT_KEYS, dropna=False, sort=True)
        .apply(summarize, include_groups=False)
        .reset_index()
    )


def find_indicator_candidates(catalog: pd.DataFrame) -> pd.DataFrame:
    """Return every textual match, ranked without automatically selecting one."""
    rows = []
    for concept, terms in CONCEPT_TERMS.items():
        matches = []
        for row in catalog.itertuples(index=False):
            text = _normalize_text(f"{row.NomeColuna} {row.DescricaoColuna}")
            score = sum(term in text for term in terms)
            if score:
                coverage = (
                    100 * row.institutions_with_value / row.institutions_total
                    if row.institutions_total
                    else 0.0
                )
                matches.append((score, coverage, row))
        matches.sort(key=lambda item: (-item[0], -item[1], str(item[2].Conta)))
        for rank, (_, coverage, row) in enumerate(matches, start=1):
            rows.append(
                {
                    "indicator_concept": concept,
                    "candidate_rank": rank,
                    "TipoInstituicao": row.TipoInstituicao,
                    "NumeroRelatorio": row.NumeroRelatorio,
                    "Conta": row.Conta,
                    "NomeColuna": row.NomeColuna,
                    "DescricaoColuna": row.DescricaoColuna,
                    "coverage_percentage": round(coverage, 2),
                    "selection_status": "candidate",
                    "selection_reason": (
                        "correspondência textual exploratória; requer validação"
                    ),
                    "accounting_questions": (
                        "Definição, perímetro, unidade e sinal estão confirmados?"
                    ),
                }
            )
    return pd.DataFrame(rows)


def load_indicator_mapping(path: Path) -> list[dict[str, object]]:
    """Load and minimally validate the controlled YAML indicator mapping."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    indicators = data.get("indicators", [])
    valid_statuses = {"selected", "candidate", "rejected", "needs_review"}
    for indicator in indicators:
        if indicator.get("status") not in valid_statuses:
            raise ValueError(f"invalid mapping status for {indicator.get('id')}")
        if indicator.get("status") == "selected" and not indicator.get(
            "source_confirmed"
        ):
            raise ValueError("selected indicators must have source_confirmed=true")
    return indicators


def build_financial_snapshot(
    population: pd.DataFrame,
    reports: pd.DataFrame,
    mapping: list[dict[str, object]],
) -> pd.DataFrame:
    """Build one row per observable CodInst using confirmed indicators only."""
    selected = [
        indicator
        for indicator in mapping
        if indicator["status"] == "selected" and indicator["source_confirmed"]
    ]
    report_types = pd.to_numeric(reports["TipoInstituicao"], errors="coerce")
    observable = set(
        reports.loc[report_types.eq(3), "CodInst"].map(normalize_institution_code)
    )
    base = population.copy()
    base["CodInst"] = base["CodInst"].map(normalize_institution_code)
    base = base.loc[base["CodInst"].isin(observable)].drop_duplicates("CodInst")
    id_columns = [
        "CodInst",
        "NomeInstituicao",
        "Uf",
        "Municipio",
        "Tcb",
        "Atividade",
        "Situacao",
        "financial_join_code",
        "prudential_join_code",
    ]
    snapshot = base[id_columns].copy()
    snapshot.insert(0, "AnoMes", "202412")
    for indicator in selected:
        mask = (
            report_types.eq(int(indicator["institution_type"]))
            & reports["NumeroRelatorio"].map(normalize_account).eq(
                normalize_account(indicator["report_number"])
            )
            & reports["Conta"].map(normalize_account).eq(
                normalize_account(indicator["account"])
            )
            & reports["NomeColuna"].eq(indicator["column_name"])
        )
        values = reports.loc[mask, ["CodInst", "Saldo"]].copy()
        values["CodInst"] = values["CodInst"].map(normalize_institution_code)
        if values["CodInst"].duplicated().any():
            raise ValueError(f"ambiguous join for indicator {indicator['id']}")
        converted = convert_balance_series(values["Saldo"])
        values[indicator["id"]] = converted["saldo_numerico"]
        snapshot = snapshot.merge(
            values[["CodInst", indicator["id"]]], on="CodInst", how="left"
        )
    if snapshot["CodInst"].duplicated().any():
        raise ValueError("snapshot must contain one row per CodInst")
    snapshot["AnoMes"] = snapshot["AnoMes"].map(normalize_year_month)
    return snapshot.sort_values("CodInst").reset_index(drop=True)


def calculate_snapshot_quality(
    snapshot: pd.DataFrame,
    mapping: list[dict[str, object]],
) -> pd.DataFrame:
    """Calculate completeness and distribution statistics per indicator."""
    rows = []
    for indicator in mapping:
        identifier = str(indicator["id"])
        if indicator["status"] != "selected" or identifier not in snapshot:
            continue
        values = pd.to_numeric(snapshot[identifier], errors="coerce")
        available = int(values.notna().sum())
        rows.append(
            {
                "indicator": identifier,
                "row_count": len(snapshot),
                "available_count": available,
                "missing_count": int(values.isna().sum()),
                "missing_percentage": (
                    round(100 * values.isna().sum() / len(snapshot), 2)
                    if len(snapshot)
                    else 0.0
                ),
                "unique_count": values.nunique(dropna=True),
                "zero_count": int(values.eq(0).sum()),
                "negative_count": int(values.lt(0).sum()),
                "minimum": values.min(),
                "median": values.median(),
                "maximum": values.max(),
            }
        )
    return pd.DataFrame(rows)


def build_accounting_validations(snapshot: pd.DataFrame) -> pd.DataFrame:
    """Record, but never correct, exploratory accounting validation failures."""
    rows = []

    def add_rule(
        rule: str,
        observed: pd.Series,
        passed: pd.Series,
        expected: str,
        severity: str,
        notes: str,
    ) -> None:
        for index in snapshot.index:
            rows.append(
                {
                    "CodInst": snapshot.at[index, "CodInst"],
                    "validation_rule": rule,
                    "observed_value": observed.at[index],
                    "expected_condition": expected,
                    "validation_passed": bool(passed.at[index]),
                    "severity": severity,
                    "notes": notes,
                }
            )

    if {"patrimonio_liquido", "ativo_total"} <= set(snapshot.columns):
        equity = snapshot["patrimonio_liquido"]
        assets = snapshot["ativo_total"]
        add_rule(
            "patrimonio_liquido_menor_ou_igual_ativo",
            equity / assets,
            equity.le(assets) & assets.ne(0),
            "patrimônio líquido <= ativo total",
            "warning",
            "Falhas são mantidas para revisão humana.",
        )
    if {"resultado_liquido", "ativo_total"} <= set(snapshot.columns):
        ratio = snapshot["resultado_liquido"] / snapshot["ativo_total"]
        add_rule(
            "resultado_liquido_sobre_ativo_extremo",
            ratio,
            ratio.abs().le(1),
            "|resultado líquido / ativo total| <= 1",
            "warning",
            "Limiar exploratório; não implica correção.",
        )
    for column in ("ativo_total", "depositos_total"):
        if column in snapshot:
            values = snapshot[column]
            add_rule(
                f"sinal_esperado_{column}",
                values,
                values.ge(0),
                f"{column} >= 0",
                "error",
                "Sinal contábil inesperado.",
            )
    for column in (
        "ativo_total",
        "patrimonio_liquido",
        "resultado_liquido",
        "depositos_total",
    ):
        if column not in snapshot:
            continue
        values = snapshot[column]
        first_quartile = values.quantile(0.25)
        third_quartile = values.quantile(0.75)
        interquartile_range = third_quartile - first_quartile
        lower = first_quartile - 10 * interquartile_range
        upper = third_quartile + 10 * interquartile_range
        add_rule(
            f"valor_monetario_extremo_{column}",
            values,
            values.between(lower, upper),
            f"{lower} <= {column} <= {upper}",
            "info",
            "Limite exploratório de 10 IQR; valor não é alterado.",
        )
    return pd.DataFrame(rows)
