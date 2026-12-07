# -*- coding: utf-8 -*-
"""
evtea_socioeconomia — Pacote de Levantamento Socioeconômico para EVTEA
======================================================================

Pipeline modular para elaboração do Item 3.1 (Levantamento de Dados
Socioeconômicos) de EVTEAs rodoviários, conforme metodologia DNIT.

Módulos:
    spatial_input       — Ingestão espacial e textual de municípios
    data_collectors     — Conectores para APIs oficiais (IBGE, MDIC, etc.)
    evtea_engine        — Motor de cálculo (CAGR, regra 60%, filtro 100k)
    literature_prospector — Mineração bibliográfica e prospecção econômica
    report_exporter     — Exportação para Excel, CSV e Markdown
"""

from .spatial_input import (
    load_aid,
    load_aii,
    load_highway_axis,
    load_states,
    normalize_name,
    match_municipalities_by_name,
    get_aid_municipalities,
    get_aii_municipalities,
    get_all_study_municipalities,
)

from .evtea_engine import (
    cagr,
    format_cagr,
    format_brl,
    format_number,
    filter_aii_100k,
    apply_60_percent_rule,
)

__version__ = "1.0.0"

__all__ = [
    # spatial_input
    "load_aid",
    "load_aii",
    "load_highway_axis",
    "load_states",
    "normalize_name",
    "match_municipalities_by_name",
    "get_aid_municipalities",
    "get_aii_municipalities",
    "get_all_study_municipalities",
    # evtea_engine
    "cagr",
    "format_cagr",
    "format_brl",
    "format_number",
    "filter_aii_100k",
    "apply_60_percent_rule",
]
