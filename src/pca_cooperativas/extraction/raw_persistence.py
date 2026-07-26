"""Deterministic raw persistence and source-discovery extraction."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from pca_cooperativas.extraction.ifdata_client import IFDataClient

LOGGER = logging.getLogger(__name__)
REPORTS_BY_TYPE = {
    1: (1, 2, 3, 4, 5),
    2: (1, 2, 3, 4, 8, 10),
    3: (1, 2, 3, 4),
}


def raw_filename(
    dataset: str,
    year_month: int | None = None,
    institution_type: int | None = None,
    report_number: int | None = None,
) -> str:
    """Build the deterministic filename for one raw IFData dataset."""
    if dataset == "report_list":
        return "lista_de_relatorios.csv"
    if dataset == "registry" and year_month is not None:
        return f"cadastro_{year_month}.csv"
    if (
        dataset == "report"
        and year_month is not None
        and institution_type is not None
        and report_number is not None
    ):
        return (
            f"valores_{year_month}_tipo_{institution_type}_"
            f"relatorio_{report_number:02d}.csv"
        )
    raise ValueError("invalid dataset or incomplete filename parameters")


def persist_raw(data: pd.DataFrame, directory: Path, filename: str) -> Path:
    """Persist a raw frame as UTF-8 CSV without changing its values."""
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / filename
    data.to_csv(destination, index=False, encoding="utf-8")
    LOGGER.info("Saved %d rows to %s", len(data), destination)
    return destination


def download_source_discovery(
    client: IFDataClient,
    output_dir: Path,
    year_month: int = 202412,
) -> dict[str, Path]:
    """Download and persist all raw datasets required by sprint two."""
    saved = {}
    saved["report_list"] = persist_raw(
        client.list_reports(),
        output_dir,
        raw_filename("report_list"),
    )
    saved["registry"] = persist_raw(
        client.get_registry(year_month),
        output_dir,
        raw_filename("registry", year_month),
    )
    for institution_type, report_numbers in REPORTS_BY_TYPE.items():
        for report_number in report_numbers:
            key = f"type_{institution_type}_report_{report_number}"
            saved[key] = persist_raw(
                client.get_report(year_month, institution_type, report_number),
                output_dir,
                raw_filename(
                    "report",
                    year_month,
                    institution_type,
                    report_number,
                ),
            )
    return saved
