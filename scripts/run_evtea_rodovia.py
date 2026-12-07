# -*- coding: utf-8 -*-
"""
CLI Universal — EVTEA Socioeconomia (Item 3.1 do Manual DNIT 13024169)
Gera os Quadros 3 a 27 (Excel, CSV, Markdown e Auditoria de Completude) e
aplica automaticamente a Regra dos 100 mil habitantes na AII.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import unicodedata
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

# Garantir importação do pacote empacotado junto ao script
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from evtea_socioeconomia.spatial_input import get_aid_municipalities, get_aii_municipalities
from evtea_socioeconomia.data_collectors import (
    fetch_population,
    fetch_pib_municipal,
    fetch_producao_agricola,
    fetch_densidade_demografica,
    fetch_frota,
    fetch_balanca_comercial,
    fetch_balanca_comercial_estadual,
    fetch_idhm,
    fetch_idhm_referencias,
    fetch_renda_per_capita,
    fetch_renda_referencias,
    fetch_pib_estadual,
)
from evtea_socioeconomia.evtea_engine import (
    filter_aii_100k,
    format_cagr,
    format_brl,
    format_number,
    quadro_3_populacao_aid,
    quadro_4_densidade_aid,
    quadro_5_pib_aid,
    quadro_6_pib_comparativo,
    quadro_7_vab_agropecuaria,
    quadro_8_vab_industria,
    quadro_9_vab_servicos,
    quadro_10_vab_adm_publica,
    quadro_11_vab_agro_comparativo,
    quadro_12_vab_ind_comparativo,
    quadro_13_vab_serv_comparativo,
    quadro_14_vab_adm_comparativo,
    quadro_15_renda_pc_aid,
    quadro_16_renda_pc_comparativo,
    quadro_17_idhm_aid,
    quadro_18_idhm_comparativo,
    quadro_19_frota_agregada_aid,
    quadro_20_frota_municipal_aid,
    quadro_21_frota_crescimento_aid,
    quadro_22_producao_agricola_aid,
    quadro_23_produtos_agricolas_aid,
    quadro_24_balanca_comercial_aid,
    quadro_25_balanca_comercial_estadual,
    quadro_26_populacao_aii,
    quadro_27_produtos_trafegam,
)
from evtea_socioeconomia.report_exporter import (
    export_all_quadros_to_excel,
    export_quadros_to_csv,
    export_quadros_to_markdown,
    gerar_relatorio_completude,
)

UF_INFO = {
    "AC": ("12", "Acre"), "AL": ("27", "Alagoas"), "AP": ("16", "Amapá"), "AM": ("13", "Amazonas"),
    "BA": ("29", "Bahia"), "CE": ("23", "Ceará"), "DF": ("53", "Distrito Federal"), "ES": ("32", "Espírito Santo"),
    "GO": ("52", "Goiás"), "MA": ("21", "Maranhão"), "MT": ("51", "Mato Grosso"), "MS": ("50", "Mato Grosso do Sul"),
    "MG": ("31", "Minas Gerais"), "PA": ("15", "Pará"), "PB": ("25", "Paraíba"), "PR": ("41", "Paraná"),
    "PE": ("26", "Pernambuco"), "PI": ("22", "Piauí"), "RJ": ("33", "Rio de Janeiro"), "RN": ("24", "Rio Grande do Norte"),
    "RS": ("43", "Rio Grande do Sul"), "RO": ("11", "Rondônia"), "RR": ("14", "Roraima"), "SC": ("42", "Santa Catarina"),
    "SP": ("35", "São Paulo"), "SE": ("28", "Sergipe"), "TO": ("17", "Tocantins"),
}

ANO_POP_I, ANO_POP_N = 2010, 2022
ANO_PIB_I, ANO_PIB_N = 2010, 2021
ANO_PAM_I, ANO_PAM_N = 2010, 2024
ANO_ATLAS_I, ANO_ATLAS_N = 2000, 2010
ANO_FROTA_I, ANO_FROTA_N = 2010, 2021

logger = logging.getLogger("evtea_cli")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode("ascii")
    return " ".join(s.lower().strip().split())


def _fetch_uf_localities(cod_uf: str) -> dict[str, str]:
    url = f"https://servicodados.ibge.gov.br/api/v1/localidades/estados/{cod_uf}/municipios"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return {str(item["id"]): item["nome"] for item in data}


def _resolve_aid_from_codes_or_names(cod_uf: str, uf: str, cods: list[str] | None, names: list[str] | None) -> pd.DataFrame:
    loc_map = _fetch_uf_localities(cod_uf)
    rows = []
    if cods:
        for c in cods:
            c_str = str(c).strip()
            rows.append({"cod_ibge": c_str, "nome_municipio": loc_map.get(c_str, c_str), "uf": uf})
    elif names:
        norm_to_id = {_norm(v): (k, v) for k, v in loc_map.items()}
        for nm in names:
            key = _norm(nm)
            if key not in norm_to_id:
                raise ValueError(f"Município '{nm}' não encontrado na UF {uf}.")
            cid, cname = norm_to_id[key]
            rows.append({"cod_ibge": cid, "nome_municipio": cname, "uf": uf})
    return pd.DataFrame(rows).sort_values("nome_municipio").reset_index(drop=True)


def _compute_aii_contiguity(cod_uf: str, uf: str, aid_cods: set[str], cache_dir: Path) -> pd.DataFrame:
    import geopandas as gpd

    cache_dir.mkdir(parents=True, exist_ok=True)
    mesh_file = cache_dir / f"malha_{uf}_municipios.geojson"
    if not mesh_file.exists():
        url = f"https://servicodados.ibge.gov.br/api/v3/malhas/estados/{cod_uf}?intrarregiao=municipio&formato=application/vnd.geo+json"
        logger.info("Baixando malha municipal IBGE da UF %s...", uf)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            mesh_file.write_bytes(resp.read())

    gdf = gpd.read_file(mesh_file)
    gdf["cod_ibge"] = gdf["codarea"].astype(str)
    aid_gdf = gdf[gdf["cod_ibge"].isin(aid_cods)]
    aid_union = aid_gdf.geometry.union_all()

    other = gdf[~gdf["cod_ibge"].isin(aid_cods)].copy()
    touches_mask = other.geometry.touches(aid_union) | other.geometry.intersects(aid_union)
    aii_gdf = other[touches_mask].copy()

    loc_map = _fetch_uf_localities(cod_uf)
    aii_gdf["nome_municipio"] = aii_gdf["cod_ibge"].map(loc_map).fillna(aii_gdf["cod_ibge"])
    aii_gdf["uf"] = uf
    return aii_gdf[["cod_ibge", "nome_municipio", "uf"]].sort_values("nome_municipio").reset_index(drop=True)


def _pivot_pop(raw_df: pd.DataFrame, munis: pd.DataFrame, uf: str, ano_i: int, ano_n: int) -> pd.DataFrame:
    if raw_df.empty:
        return pd.DataFrame(columns=["UF", "Município", "pop_i", "pop_n"])
    pop_i = raw_df[raw_df["ano"] == ano_i].set_index("cod_ibge")["populacao"]
    pop_n = raw_df[raw_df["ano"] == ano_n].set_index("cod_ibge")["populacao"]
    res = munis.copy()
    res["pop_i"] = res["cod_ibge"].map(pop_i)
    res["pop_n"] = res["cod_ibge"].map(pop_n)
    res["UF"] = uf
    res = res.rename(columns={"nome_municipio": "Município"})
    return res[["UF", "Município", "pop_i", "pop_n"]].dropna(subset=["pop_i", "pop_n"])


def _pivot_econ(raw_df: pd.DataFrame, munis: pd.DataFrame, uf: str, ano_i: int, ano_n: int, col: str) -> pd.DataFrame:
    if raw_df.empty:
        return pd.DataFrame(columns=["UF", "Município", "val_i", "val_n"])
    df_i = raw_df[raw_df["ano"] == ano_i].set_index("cod_ibge")[col]
    df_n = raw_df[raw_df["ano"] == ano_n].set_index("cod_ibge")[col]
    res = munis.copy()
    res["val_i"] = res["cod_ibge"].map(df_i)
    res["val_n"] = res["cod_ibge"].map(df_n)
    res["UF"] = uf
    res = res.rename(columns={"nome_municipio": "Município"})
    return res[["UF", "Município", "val_i", "val_n"]].dropna(subset=["val_i", "val_n"])


def _pivot_atlas(raw_df: pd.DataFrame, munis: pd.DataFrame, uf: str) -> pd.DataFrame:
    if raw_df.empty:
        return pd.DataFrame(columns=["UF", "Município", "val_i", "val_n"])
    res = munis.copy()
    res["val_i"] = res["cod_ibge"].map(raw_df.set_index("cod_ibge")["val_i"])
    res["val_n"] = res["cod_ibge"].map(raw_df.set_index("cod_ibge")["val_n"])
    res["UF"] = uf
    res = res.rename(columns={"nome_municipio": "Município"})
    return res[["UF", "Município", "val_i", "val_n"]].dropna(subset=["val_i", "val_n"])


def _pivot_frota(raw_df: pd.DataFrame, munis: pd.DataFrame, uf: str, ano_i: int, ano_n: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    if raw_df.empty:
        return pd.DataFrame(), pd.DataFrame()
    df_i = raw_df[raw_df["ano"] == ano_i].set_index("cod_ibge")
    df_n = raw_df[raw_df["ano"] == ano_n].set_index("cod_ibge")
    res = munis.copy()
    res["UF"] = uf
    res = res.rename(columns={"nome_municipio": "Município"})
    res["passeio_i"] = res["cod_ibge"].map(df_i["passeio"]).fillna(0)
    res["passeio_n"] = res["cod_ibge"].map(df_n["passeio"]).fillna(0)
    res["onibus_i"] = res["cod_ibge"].map(df_i["onibus"]).fillna(0)
    res["onibus_n"] = res["cod_ibge"].map(df_n["onibus"]).fillna(0)
    res["moto_i"] = res["cod_ibge"].map(df_i["motocicletas"]).fillna(0)
    res["moto_n"] = res["cod_ibge"].map(df_n["motocicletas"]).fillna(0)
    res["caminhao_i"] = res["cod_ibge"].map(df_i["caminhoes"]).fillna(0)
    res["caminhao_n"] = res["cod_ibge"].map(df_n["caminhoes"]).fillna(0)
    cols_muni = ["UF", "Município", "passeio_i", "passeio_n", "onibus_i", "onibus_n", "moto_i", "moto_n", "caminhao_i", "caminhao_n"]
    muni_df = res[cols_muni]
    agg_df = pd.DataFrame([
        {"Tipo": "Motos", "Quantidade": muni_df["moto_n"].sum()},
        {"Tipo": "Automóveis", "Quantidade": muni_df["passeio_n"].sum()},
        {"Tipo": "Caminhões", "Quantidade": muni_df["caminhao_n"].sum()},
        {"Tipo": "Ônibus", "Quantidade": muni_df["onibus_n"].sum()},
    ])
    return muni_df, agg_df


def _pivot_pam(raw_df: pd.DataFrame, munis: pd.DataFrame, uf: str, ano_i: int, ano_n: int) -> pd.DataFrame:
    if raw_df.empty:
        return pd.DataFrame(columns=["UF", "Município", "prod_i", "prod_n"])
    grouped = raw_df.groupby(["cod_ibge", "ano"])["quantidade_produzida_toneladas"].sum().reset_index()
    prod_i = grouped[grouped["ano"] == ano_i].set_index("cod_ibge")["quantidade_produzida_toneladas"]
    prod_n = grouped[grouped["ano"] == ano_n].set_index("cod_ibge")["quantidade_produzida_toneladas"]
    res = munis.copy()
    res["prod_i"] = res["cod_ibge"].map(prod_i).fillna(0)
    res["prod_n"] = res["cod_ibge"].map(prod_n).fillna(0)
    res["UF"] = uf
    res = res.rename(columns={"nome_municipio": "Município"})
    return res[["UF", "Município", "prod_i", "prod_n"]]


def _pivot_pam_produtos(raw_df: pd.DataFrame, ano_ref: int) -> pd.DataFrame:
    if raw_df.empty:
        return pd.DataFrame(columns=["Cultura", "Quantidade"])
    df_ref = raw_df[raw_df["ano"] == ano_ref]
    grouped = df_ref.groupby("cultura")["quantidade_produzida_toneladas"].sum().reset_index()
    grouped.columns = ["Cultura", "Quantidade"]
    return grouped.sort_values("Quantidade", ascending=False)


def _pivot_dens(raw_df: pd.DataFrame, munis: pd.DataFrame, uf: str) -> pd.DataFrame:
    if raw_df.empty:
        return pd.DataFrame(columns=["UF", "Município", "densidade"])
    dens = raw_df.set_index("cod_ibge")["densidade_hab_km2"]
    res = munis.copy()
    res["densidade"] = res["cod_ibge"].map(dens)
    res["UF"] = uf
    res = res.rename(columns={"nome_municipio": "Município"})
    return res[["UF", "Município", "densidade"]].dropna()


def _compilar_aii_100k(mun_100k_cods: list[str], munis_aii: pd.DataFrame, cache_dir: str, uf: str) -> pd.DataFrame:
    logger.info("Compilando indicadores completos para AII > 100k (%d municípios)...", len(mun_100k_cods))
    pop_raw = fetch_population(mun_100k_cods, [ANO_POP_I, ANO_POP_N], cache_dir=cache_dir)
    dens_raw = fetch_densidade_demografica(mun_100k_cods, cache_dir=cache_dir)
    pib_raw = fetch_pib_municipal(mun_100k_cods, [ANO_PIB_I, ANO_PIB_N], cache_dir=cache_dir)
    idhm_raw = fetch_idhm(mun_100k_cods, cache_dir=cache_dir)
    renda_raw = fetch_renda_per_capita(mun_100k_cods, cache_dir=cache_dir)
    frota_raw = fetch_frota(mun_100k_cods, [ANO_FROTA_I, ANO_FROTA_N], cache_dir=cache_dir)
    pam_raw = fetch_producao_agricola(mun_100k_cods, [ANO_PAM_I, ANO_PAM_N], cache_dir=cache_dir)
    comex_raw = fetch_balanca_comercial(mun_100k_cods, [ANO_PIB_N], cache_dir=cache_dir)

    rows = []
    for cod in mun_100k_cods:
        nome_mun = munis_aii.set_index("cod_ibge")["nome_municipio"].get(cod, cod)
        p_i = pop_raw[(pop_raw["cod_ibge"] == cod) & (pop_raw["ano"] == ANO_POP_I)]["populacao"].values
        p_n = pop_raw[(pop_raw["cod_ibge"] == cod) & (pop_raw["ano"] == ANO_POP_N)]["populacao"].values
        val_pi = p_i[0] if len(p_i) > 0 else np.nan
        val_pn = p_n[0] if len(p_n) > 0 else np.nan
        cagr_pop = ((val_pn / val_pi) ** (1 / (ANO_POP_N - ANO_POP_I)) - 1) if val_pi > 0 else np.nan

        d = dens_raw[dens_raw["cod_ibge"] == cod]["densidade_hab_km2"].values
        val_dens = d[0] if len(d) > 0 else np.nan

        pib_i = pib_raw[(pib_raw["cod_ibge"] == cod) & (pib_raw["ano"] == ANO_PIB_I)]
        pib_n = pib_raw[(pib_raw["cod_ibge"] == cod) & (pib_raw["ano"] == ANO_PIB_N)]
        val_pib_i = pib_i["pib"].values[0] if not pib_i.empty else np.nan
        val_pib_n = pib_n["pib"].values[0] if not pib_n.empty else np.nan
        cagr_pib = ((val_pib_n / val_pib_i) ** (1 / (ANO_PIB_N - ANO_PIB_I)) - 1) if val_pib_i > 0 else np.nan

        val_agro_n = pib_n["vab_agropecuaria"].values[0] if not pib_n.empty else np.nan
        val_ind_n = pib_n["vab_industria"].values[0] if not pib_n.empty else np.nan
        val_serv_n = pib_n["vab_servicos"].values[0] if not pib_n.empty else np.nan
        val_adm_n = pib_n["vab_adm_publica"].values[0] if not pib_n.empty else np.nan

        r_row = renda_raw[renda_raw["cod_ibge"] == cod]
        val_renda_i = r_row["val_i"].values[0] if not r_row.empty else np.nan
        val_renda_n = r_row["val_n"].values[0] if not r_row.empty else np.nan
        cagr_renda = ((val_renda_n / val_renda_i) ** (1 / (ANO_ATLAS_N - ANO_ATLAS_I)) - 1) if val_renda_i > 0 else np.nan

        idhm_row = idhm_raw[idhm_raw["cod_ibge"] == cod]
        val_idhm_i = idhm_row["val_i"].values[0] if not idhm_row.empty else np.nan
        val_idhm_n = idhm_row["val_n"].values[0] if not idhm_row.empty else np.nan
        cagr_idhm = ((val_idhm_n / val_idhm_i) ** (1 / (ANO_ATLAS_N - ANO_ATLAS_I)) - 1) if val_idhm_i > 0 else np.nan

        f_n = frota_raw[(frota_raw["cod_ibge"] == cod) & (frota_raw["ano"] == ANO_FROTA_N)]
        val_frota_total_n = f_n["total"].values[0] if not f_n.empty else np.nan
        val_passeio_n = f_n["passeio"].values[0] if not f_n.empty else np.nan
        val_moto_n = f_n["motocicletas"].values[0] if not f_n.empty else np.nan
        val_caminhao_n = f_n["caminhoes"].values[0] if not f_n.empty else np.nan
        val_onibus_n = f_n["onibus"].values[0] if not f_n.empty else np.nan

        pam_mun = pam_raw[pam_raw["cod_ibge"] == cod]
        prod_i = pam_mun[pam_mun["ano"] == ANO_PAM_I]["quantidade_produzida_toneladas"].sum()
        prod_n = pam_mun[pam_mun["ano"] == ANO_PAM_N]["quantidade_produzida_toneladas"].sum()
        cagr_pam = ((prod_n / prod_i) ** (1 / (ANO_PAM_N - ANO_PAM_I)) - 1) if prod_i > 0 else np.nan

        cmx = comex_raw[comex_raw["cod_ibge"] == cod]
        val_exp = cmx["exportacao_usd_fob"].values[0] if not cmx.empty else 0.0
        val_imp = cmx["importacao_usd_fob"].values[0] if not cmx.empty else 0.0

        rows.append({
            "UF": uf,
            "Município": nome_mun,
            f"População {ANO_POP_I}": format_number(val_pi, 0),
            f"População {ANO_POP_N}": format_number(val_pn, 0),
            "CAGR População": format_cagr(cagr_pop),
            "Densidade Demográfica (hab/km²)": format_number(val_dens, 2),
            f"PIB {ANO_PIB_I} (R$ 1.000)": format_number(val_pib_i, 2),
            f"PIB {ANO_PIB_N} (R$ 1.000)": format_number(val_pib_n, 2),
            "CAGR PIB": format_cagr(cagr_pib),
            f"VAB Agro {ANO_PIB_N} (R$ 1.000)": format_number(val_agro_n, 2),
            f"VAB Indústria {ANO_PIB_N} (R$ 1.000)": format_number(val_ind_n, 2),
            f"VAB Serviços {ANO_PIB_N} (R$ 1.000)": format_number(val_serv_n, 2),
            f"VAB Adm Pública {ANO_PIB_N} (R$ 1.000)": format_number(val_adm_n, 2),
            f"Renda per capita {ANO_ATLAS_I} (R$)": format_brl(val_renda_i),
            f"Renda per capita {ANO_ATLAS_N} (R$)": format_brl(val_renda_n),
            "CAGR Renda": format_cagr(cagr_renda),
            f"IDHM {ANO_ATLAS_I}": format_number(val_idhm_i, 3),
            f"IDHM {ANO_ATLAS_N}": format_number(val_idhm_n, 3),
            "CAGR IDHM": format_cagr(cagr_idhm),
            f"Frota Total {ANO_FROTA_N}": format_number(val_frota_total_n, 0),
            f"Frota Passeio {ANO_FROTA_N}": format_number(val_passeio_n, 0),
            f"Frota Motos {ANO_FROTA_N}": format_number(val_moto_n, 0),
            f"Frota Caminhões {ANO_FROTA_N}": format_number(val_caminhao_n, 0),
            f"Frota Ônibus {ANO_FROTA_N}": format_number(val_onibus_n, 0),
            f"Produção Agrícola {ANO_PAM_I} (t)": format_number(prod_i, 0),
            f"Produção Agrícola {ANO_PAM_N} (t)": format_number(prod_n, 0),
            "CAGR Produção Agrícola": format_cagr(cagr_pam),
            f"Exportação {ANO_PIB_N} (US$ FOB)": format_brl(val_exp),
            f"Importação {ANO_PIB_N} (US$ FOB)": format_brl(val_imp),
            f"Saldo Comercial {ANO_PIB_N} (US$ FOB)": format_brl(val_exp - val_imp),
        })
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description="Gerador EVTEA Socioeconomia (Quadros 3 a 27 — DNIT)")
    parser.add_argument("--rodovia", required=True, help="Identificação do corredor (ex: 'BR-222/PA — SNV 222BPA0712-0810')")
    parser.add_argument("--uf", required=True, help="Sigla da UF (ex: PA, MG, GO, BA)")
    parser.add_argument("--aid-gpkg", help="Caminho para arquivo GPKG/SHP da AID")
    parser.add_argument("--aid-cods", help="Códigos IBGE (7 dígitos) da AID separados por vírgula")
    parser.add_argument("--aid-nomes", help="Nomes dos municípios da AID separados por vírgula")
    parser.add_argument("--aii-gpkg", help="Caminho opcional para GPKG/SHP da AII (se omitido, usa contiguidade de 1ª ordem)")
    parser.add_argument("--pnt-carga-csv", help="CSV opcional com colunas NCM,caminhoes para Quadro 27")
    parser.add_argument("--output-dir", default="output_evtea", help="Diretório de saída")
    parser.add_argument("--cache-dir", default="cache_api", help="Diretório de cache de APIs")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s")
    uf = args.uf.upper().strip()
    if uf not in UF_INFO:
        raise ValueError(f"UF inválida: {uf}")
    cod_uf, uf_nome = UF_INFO[uf]

    output_dir = Path(args.output_dir)
    cache_dir = Path(args.cache_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    # 1. AID
    if args.aid_gpkg:
        munis_aid = get_aid_municipalities(args.aid_gpkg, uf_default=uf)
    elif args.aid_cods:
        munis_aid = _resolve_aid_from_codes_or_names(cod_uf, uf, args.aid_cods.split(","), None)
    elif args.aid_nomes:
        munis_aid = _resolve_aid_from_codes_or_names(cod_uf, uf, None, args.aid_nomes.split(","))
    else:
        raise ValueError("Informe --aid-gpkg, --aid-cods ou --aid-nomes.")

    cod_aid = munis_aid["cod_ibge"].astype(str).tolist()
    logger.info("AID (%d mun): %s", len(cod_aid), ", ".join(munis_aid["nome_municipio"]))

    # 2. AII (contiguidade espacial de 1ª ordem automática se não fornecida)
    if args.aii_gpkg:
        munis_aii = get_aii_municipalities(args.aii_gpkg, uf_default=uf)
    else:
        munis_aii = _compute_aii_contiguity(cod_uf, uf, set(cod_aid), cache_dir)
    cod_aii = munis_aii["cod_ibge"].astype(str).tolist()
    logger.info("AII (%d mun vizinhos por contiguidade)", len(cod_aii))

    # 3. Coletas oficiais
    pop_aid_raw = fetch_population(cod_aid, [ANO_POP_I, ANO_POP_N], cache_dir=str(cache_dir))
    pop_aii_raw = fetch_population(cod_aii, [ANO_POP_I, ANO_POP_N], cache_dir=str(cache_dir))
    dens_aid_raw = fetch_densidade_demografica(cod_aid, cache_dir=str(cache_dir))
    pib_aid_raw = fetch_pib_municipal(cod_aid, [ANO_PIB_I, ANO_PIB_N], cache_dir=str(cache_dir))
    pib_estado_raw = fetch_pib_estadual(cod_uf, [ANO_PIB_I, ANO_PIB_N], cache_dir=str(cache_dir))
    renda_aid_raw = fetch_renda_per_capita(cod_aid, cache_dir=str(cache_dir))
    idhm_aid_raw = fetch_idhm(cod_aid, cache_dir=str(cache_dir))
    renda_ref = fetch_renda_referencias(cod_uf, cache_dir=str(cache_dir))
    idhm_ref = fetch_idhm_referencias(cod_uf, cache_dir=str(cache_dir))
    frota_aid_raw = fetch_frota(cod_aid, [ANO_FROTA_I, ANO_FROTA_N], cache_dir=str(cache_dir))
    pam_aid_raw = fetch_producao_agricola(cod_aid, [ANO_PAM_I, ANO_PAM_N], cache_dir=str(cache_dir))
    comex_aid_raw = fetch_balanca_comercial(cod_aid, [ANO_PIB_N], cache_dir=str(cache_dir))
    comex_uf_raw = fetch_balanca_comercial_estadual(uf, [ANO_PIB_N], cache_dir=str(cache_dir))

    # 4. Construção dos Quadros 3 a 27
    quadros = {}
    pop_aid = _pivot_pop(pop_aid_raw, munis_aid, uf, ANO_POP_I, ANO_POP_N)
    if not pop_aid.empty:
        quadros[3] = quadro_3_populacao_aid(pop_aid, ANO_POP_I, ANO_POP_N)

    dens_aid = _pivot_dens(dens_aid_raw, munis_aid, uf)
    if not dens_aid.empty:
        quadros[4] = quadro_4_densidade_aid(dens_aid)

    pib_aid = _pivot_econ(pib_aid_raw, munis_aid, uf, ANO_PIB_I, ANO_PIB_N, "pib")
    if not pib_aid.empty:
        quadros[5] = quadro_5_pib_aid(pib_aid, ANO_PIB_I, ANO_PIB_N)

    if not pib_aid.empty and not pib_estado_raw.empty:
        pib_est_pivot = pd.DataFrame([{
            "UF": uf,
            "val_i": pib_estado_raw[pib_estado_raw["ano"] == ANO_PIB_I]["pib"].sum(),
            "val_n": pib_estado_raw[pib_estado_raw["ano"] == ANO_PIB_N]["pib"].sum(),
        }])
        quadros[6] = quadro_6_pib_comparativo(pib_aid, pib_est_pivot, ANO_PIB_I, ANO_PIB_N)

    for q_num, (col, func) in {
        7: ("vab_agropecuaria", quadro_7_vab_agropecuaria),
        8: ("vab_industria", quadro_8_vab_industria),
        9: ("vab_servicos", quadro_9_vab_servicos),
        10: ("vab_adm_publica", quadro_10_vab_adm_publica),
    }.items():
        vab_df = _pivot_econ(pib_aid_raw, munis_aid, uf, ANO_PIB_I, ANO_PIB_N, col)
        if not vab_df.empty:
            quadros[q_num] = func(vab_df, ANO_PIB_I, ANO_PIB_N)

    for q_num, (col, func) in {
        11: ("vab_agropecuaria", quadro_11_vab_agro_comparativo),
        12: ("vab_industria", quadro_12_vab_ind_comparativo),
        13: ("vab_servicos", quadro_13_vab_serv_comparativo),
        14: ("vab_adm_publica", quadro_14_vab_adm_comparativo),
    }.items():
        vab_df = _pivot_econ(pib_aid_raw, munis_aid, uf, ANO_PIB_I, ANO_PIB_N, col)
        if not vab_df.empty and not pib_estado_raw.empty and col in pib_estado_raw.columns:
            vab_est_pivot = pd.DataFrame([{
                "UF": uf,
                "val_i": pib_estado_raw[pib_estado_raw["ano"] == ANO_PIB_I][col].sum(),
                "val_n": pib_estado_raw[pib_estado_raw["ano"] == ANO_PIB_N][col].sum(),
            }])
            quadros[q_num] = func(vab_df, vab_est_pivot, ANO_PIB_I, ANO_PIB_N)

    renda_aid = _pivot_atlas(renda_aid_raw, munis_aid, uf)
    if not renda_aid.empty:
        quadros[15] = quadro_15_renda_pc_aid(renda_aid, ANO_ATLAS_I, ANO_ATLAS_N)
        if not np.isnan(renda_ref["estado"]["val_i"]):
            quadros[16] = quadro_16_renda_pc_comparativo(
                renda_aid, pd.DataFrame([renda_ref["estado"]]), pd.DataFrame([renda_ref["brasil"]]), ANO_ATLAS_I, ANO_ATLAS_N
            )

    idhm_aid = _pivot_atlas(idhm_aid_raw, munis_aid, uf)
    if not idhm_aid.empty:
        quadros[17] = quadro_17_idhm_aid(idhm_aid, ANO_ATLAS_I, ANO_ATLAS_N)
        if not np.isnan(idhm_ref["estado"]["val_i"]):
            quadros[18] = quadro_18_idhm_comparativo(
                idhm_aid, pd.DataFrame([idhm_ref["estado"]]), pd.DataFrame([idhm_ref["brasil"]]), ANO_ATLAS_I, ANO_ATLAS_N
            )

    frota_muni, frota_agg = _pivot_frota(frota_aid_raw, munis_aid, uf, ANO_FROTA_I, ANO_FROTA_N)
    if not frota_agg.empty:
        quadros[19] = quadro_19_frota_agregada_aid(frota_agg, ANO_FROTA_N)
    if not frota_muni.empty:
        quadros[20] = quadro_20_frota_municipal_aid(frota_muni, ANO_FROTA_I, ANO_FROTA_N)
        quadros[21] = quadro_21_frota_crescimento_aid(frota_muni, ANO_FROTA_I, ANO_FROTA_N)

    pam_aid = _pivot_pam(pam_aid_raw, munis_aid, uf, ANO_PAM_I, ANO_PAM_N)
    if not pam_aid.empty:
        quadros[22] = quadro_22_producao_agricola_aid(pam_aid, ANO_PAM_I, ANO_PAM_N)

    pam_prod = _pivot_pam_produtos(pam_aid_raw, ANO_PAM_N)
    if not pam_prod.empty:
        quadros[23] = quadro_23_produtos_agricolas_aid(pam_prod, ANO_PAM_N)

    if not comex_aid_raw.empty:
        comex_aid = munis_aid.copy()
        comex_aid["exportacao"] = comex_aid["cod_ibge"].map(comex_aid_raw.set_index("cod_ibge")["exportacao_usd_fob"]).fillna(0)
        comex_aid["importacao"] = comex_aid["cod_ibge"].map(comex_aid_raw.set_index("cod_ibge")["importacao_usd_fob"]).fillna(0)
        comex_aid["UF"] = uf
        comex_aid = comex_aid.rename(columns={"nome_municipio": "Município"})
        quadros[24] = quadro_24_balanca_comercial_aid(comex_aid, ANO_PIB_N)

    if not comex_uf_raw.empty:
        comex_uf = pd.DataFrame([{
            "UF": uf,
            "Estado": uf_nome,
            "exportacao": comex_uf_raw["exportacao_usd_fob"].iloc[0],
            "importacao": comex_uf_raw["importacao_usd_fob"].iloc[0],
        }])
        quadros[25] = quadro_25_balanca_comercial_estadual(comex_uf, ANO_PIB_N)

    df_aii_100k_resumo = None
    if not pop_aii_raw.empty:
        pop_aii = munis_aii.copy()
        pop_aii["pop_i"] = pop_aii["cod_ibge"].map(pop_aii_raw[pop_aii_raw["ano"] == ANO_POP_I].set_index("cod_ibge")["populacao"])
        pop_aii["pop_f"] = pop_aii["cod_ibge"].map(pop_aii_raw[pop_aii_raw["ano"] == ANO_POP_N].set_index("cod_ibge")["populacao"])
        pop_aii["UF"] = uf
        pop_aii = pop_aii.rename(columns={"nome_municipio": "Município"}).dropna(subset=["pop_i", "pop_f"])
        if not pop_aii.empty:
            quadros[26] = quadro_26_populacao_aii(pop_aii, ANO_POP_I, ANO_POP_N)
            check_100k = pop_aii.copy()
            check_100k["pop_ref"] = check_100k["pop_f"]
            mun_100k = filter_aii_100k(check_100k, ANO_POP_N)
            if mun_100k:
                df_aii_100k_resumo = _compilar_aii_100k(mun_100k, munis_aii, str(cache_dir), uf)

    if args.pnt_carga_csv and Path(args.pnt_carga_csv).exists():
        carga_df = pd.read_csv(args.pnt_carga_csv, sep=";" if ";" in Path(args.pnt_carga_csv).read_text(encoding="utf-8")[:200] else ",")
        quadros[27] = quadro_27_produtos_trafegam(carga_df)

    # 5. Exportações
    safe_tag = "".join(ch if ch.isalnum() else "_" for ch in args.rodovia).strip("_")[:40]
    extra_sheets = {}
    csv_dir = output_dir / "csv"
    csv_dir.mkdir(parents=True, exist_ok=True)
    if df_aii_100k_resumo is not None and not df_aii_100k_resumo.empty:
        extra_sheets["AII_Acima_100k"] = df_aii_100k_resumo
        df_aii_100k_resumo.to_csv(csv_dir / "AII_100k_indicadores_completos.csv", index=False, sep=";", encoding="utf-8-sig")

    if quadros:
        export_all_quadros_to_excel(quadros, output_dir / f"EVTEA_Socioeconomia_{safe_tag}.xlsx", rodovia=args.rodovia, extra_sheets=extra_sheets)
        export_quadros_to_csv(quadros, csv_dir)
        export_quadros_to_markdown(quadros, output_dir / f"EVTEA_Socioeconomia_{safe_tag}.md", rodovia=args.rodovia)
        comp = gerar_relatorio_completude(quadros)
        comp.to_csv(output_dir / "relatorio_completude.csv", index=False, encoding="utf-8-sig")

    logger.info("=== PIPELINE CONCLUÍDO! Saída em: %s ===", output_dir)


if __name__ == "__main__":
    main()
