"""Resumable IFData extraction and raw manifests for the longitudinal panel."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import pandas as pd

from pca_cooperativas.extraction.ifdata_client import (
    REGISTRY_COLUMNS,
    REPORT_COLUMNS,
    IFDataClient,
)
from pca_cooperativas.extraction.raw_persistence import persist_raw, raw_filename

YEAR_MONTHS = (
    202203,
    202206,
    202209,
    202212,
    202303,
    202306,
    202309,
    202312,
    202403,
    202406,
    202409,
    202412,
)
LONGITUDINAL_REPORTS = {1: (5,), 2: (8, 10), 3: (1, 2, 3, 4)}
REGISTRY_REQUIRED = set(REGISTRY_COLUMNS.split(","))
REPORT_REQUIRED = set(REPORT_COLUMNS.split(","))


def quarter_directory_name(year_month: int) -> str:
    """Return deterministic YYYYQn directory name for a configured quarter."""
    year, month = divmod(year_month, 100)
    if month not in {3, 6, 9, 12}:
        raise ValueError("year_month must be a quarter end")
    return f"{year}Q{month // 3}"


def file_sha256(path: Path) -> str:
    """Calculate SHA-256 without altering the file."""
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_raw_csv(path: Path, required_columns: set[str]) -> tuple[bool, list[str]]:
    """Validate non-empty CSV and required schema without type coercion."""
    if not path.exists() or path.stat().st_size == 0:
        return False, []
    try:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    except (OSError, pd.errors.ParserError, pd.errors.EmptyDataError):
        return False, []
    columns = list(frame.columns)
    return bool(len(frame) and required_columns <= set(columns)), columns


def should_download(
    path: Path,
    required_columns: set[str],
    *,
    force: bool = False,
    expected_sha256: str | None = None,
) -> bool:
    """Decide whether a raw file needs download or can be safely resumed."""
    if force:
        return True
    valid, _ = validate_raw_csv(path, required_columns)
    if not valid:
        return True
    return bool(expected_sha256 and file_sha256(path) != expected_sha256)


def _manifest_entry(
    path: Path,
    endpoint: str,
    year_month: int,
    status: str,
    required_columns: set[str],
) -> dict[str, object]:
    valid, columns = validate_raw_csv(path, required_columns)
    frame = (
        pd.read_csv(path, dtype=str, keep_default_na=False)
        if path.exists() and path.stat().st_size
        else pd.DataFrame()
    )
    return {
        "AnoMes": year_month,
        "file_name": path.name,
        "endpoint": endpoint,
        "collected_at_utc": datetime.now(UTC).isoformat(),
        "rows": len(frame),
        "columns": len(columns),
        "size_bytes": path.stat().st_size if path.exists() else 0,
        "sha256": file_sha256(path) if path.exists() else "",
        "observed_schema": columns,
        "download_status": status,
        "validation_status": "valid" if valid else "invalid",
    }


def extract_period(
    client: IFDataClient,
    raw_root: Path,
    year_month: int,
    *,
    force: bool = False,
) -> dict[str, object]:
    """Download missing/invalid quarterly files and write an auditable manifest."""
    directory = raw_root / quarter_directory_name(year_month)
    directory.mkdir(parents=True, exist_ok=True)
    manifest_path = directory / "manifest.json"
    old_entries: dict[str, dict[str, object]] = {}
    if manifest_path.exists():
        old_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        old_entries = {
            entry["file_name"]: entry for entry in old_manifest.get("files", [])
        }
    entries = []
    registry_name = raw_filename("registry", year_month)
    registry_path = directory / registry_name
    expected = old_entries.get(registry_name, {}).get("sha256")
    download = should_download(
        registry_path,
        REGISTRY_REQUIRED,
        force=force,
        expected_sha256=str(expected) if expected else None,
    )
    if download:
        persist_raw(client.get_registry(year_month), directory, registry_name)
    entries.append(
        _manifest_entry(
            registry_path,
            "IfDataCadastro(AnoMes=@AnoMes)",
            year_month,
            "downloaded" if download else "reused",
            REGISTRY_REQUIRED,
        )
    )
    for institution_type, reports in LONGITUDINAL_REPORTS.items():
        for report_number in reports:
            name = raw_filename(
                "report", year_month, institution_type, report_number
            )
            path = directory / name
            expected = old_entries.get(name, {}).get("sha256")
            download = should_download(
                path,
                REPORT_REQUIRED,
                force=force,
                expected_sha256=str(expected) if expected else None,
            )
            if download:
                persist_raw(
                    client.get_report(year_month, institution_type, report_number),
                    directory,
                    name,
                )
            entries.append(
                _manifest_entry(
                    path,
                    (
                        "IfDataValores(AnoMes=@AnoMes,TipoInstituicao="
                        "@TipoInstituicao,Relatorio=@Relatorio)"
                    ),
                    year_month,
                    "downloaded" if download else "reused",
                    REPORT_REQUIRED,
                )
            )
    manifest = {"AnoMes": year_month, "files": entries}
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest
