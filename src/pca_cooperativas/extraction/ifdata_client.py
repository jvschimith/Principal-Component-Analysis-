"""HTTP client for the Banco Central do Brasil IFData OData API."""

from __future__ import annotations

import logging
from io import StringIO

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

LOGGER = logging.getLogger(__name__)

BASE_URL = "https://olinda.bcb.gov.br/olinda/servico/IFDATA/versao/v1/odata"
REGISTRY_COLUMNS = (
    "CodInst,Data,NomeInstituicao,DataInicioAtividade,Tcb,Td,Tc,SegmentoTb,"
    "Atividade,Uf,Municipio,Sr,CodConglomeradoFinanceiro,"
    "CodConglomeradoPrudencial,CnpjInstituicaoLider,Situacao"
)
REPORT_COLUMNS = (
    "TipoInstituicao,CodInst,AnoMes,NomeRelatorio,NumeroRelatorio,Grupo,Conta,"
    "NomeColuna,DescricaoColuna,Saldo"
)
VALID_INSTITUTION_TYPES = {1, 2, 3, 4}


class IFDataClient:
    """Read raw CSV resources from IFData with retries and HTTP validation."""

    def __init__(
        self,
        base_url: str = BASE_URL,
        timeout: float = 30.0,
        session: requests.Session | None = None,
        retries: int = 4,
        backoff_factor: float = 0.5,
    ) -> None:
        """Create a client, optionally using an injected session for tests."""
        if timeout <= 0:
            raise ValueError("timeout must be greater than zero")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = session or requests.Session()
        if session is None:
            retry = Retry(
                total=retries,
                read=retries,
                connect=retries,
                status=retries,
                backoff_factor=backoff_factor,
                status_forcelist=(429, 500, 502, 503, 504),
                allowed_methods=frozenset({"GET"}),
                respect_retry_after_header=True,
            )
            self.session.mount("https://", HTTPAdapter(max_retries=retry))
            self.session.mount("http://", HTTPAdapter(max_retries=retry))

    def list_reports(self) -> pd.DataFrame:
        """Return the official list of IFData reports."""
        return self._get_csv("ListaDeRelatorio()", {"$format": "text/csv"})

    def get_registry(self, year_month: int) -> pd.DataFrame:
        """Return the institution registry for a valid YYYYMM reference."""
        self._validate_year_month(year_month)
        return self._get_csv(
            "IfDataCadastro(AnoMes=@AnoMes)",
            {
                "@AnoMes": year_month,
                "$select": REGISTRY_COLUMNS,
                "$format": "text/csv",
            },
        )

    def get_report(
        self,
        year_month: int,
        institution_type: int,
        report_number: int,
    ) -> pd.DataFrame:
        """Return an IFData report without coercing its raw balance values."""
        self._validate_year_month(year_month)
        if (
            isinstance(institution_type, bool)
            or not isinstance(institution_type, int)
            or institution_type not in VALID_INSTITUTION_TYPES
        ):
            raise ValueError("institution_type must be one of 1, 2, 3 or 4")
        if isinstance(report_number, bool) or not isinstance(report_number, int):
            raise ValueError("report_number must be a positive integer")
        if report_number <= 0:
            raise ValueError("report_number must be a positive integer")
        return self._get_csv(
            (
                "IfDataValores(AnoMes=@AnoMes,TipoInstituicao="
                "@TipoInstituicao,Relatorio=@Relatorio)"
            ),
            {
                "@AnoMes": year_month,
                "@TipoInstituicao": institution_type,
                # OData metadata defines Relatorio as Edm.String.
                "@Relatorio": f"'{report_number}'",
                "$select": REPORT_COLUMNS,
                "$format": "text/csv",
            },
        )

    def _get_csv(self, resource: str, params: dict[str, object]) -> pd.DataFrame:
        url = f"{self.base_url}/{resource}"
        LOGGER.info("Requesting IFData resource %s", resource)
        response = self.session.get(
            url,
            params=params,
            headers={"Accept": "text/csv"},
            timeout=self.timeout,
        )
        response.raise_for_status()
        if not response.content or not response.text.strip():
            LOGGER.warning("IFData returned an empty response for %s", resource)
            return pd.DataFrame()
        return pd.read_csv(
            StringIO(response.content.decode("utf-8-sig")),
            dtype=str,
            keep_default_na=False,
        )

    @staticmethod
    def _validate_year_month(year_month: int) -> None:
        if isinstance(year_month, bool) or not isinstance(year_month, int):
            raise ValueError("year_month must be an integer in YYYYMM format")
        year, month = divmod(year_month, 100)
        if year < 1900 or month not in range(1, 13):
            raise ValueError("year_month must be a valid YYYYMM value")
