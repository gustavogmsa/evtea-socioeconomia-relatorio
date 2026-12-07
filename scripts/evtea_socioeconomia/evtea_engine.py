import pandas as pd
import numpy as np
import geopandas as gpd
from typing import Union, List, Optional
import math

# =====================================================================
# Module 3: Calculation Engine & Standardization for EVTEA
# =====================================================================

def cagr(vi: float, vf: float, n: int) -> Union[float, str]:
    """
    Calculates Compound Annual Growth Rate.
    Formula: ((vf/vi)^(1/n)) - 1
    Returns 'N/D' if vi <= 0, vi or vf is NaN, or n <= 0.
    """
    if pd.isna(vi) or pd.isna(vf) or vi <= 0 or n <= 0:
        return 'N/D'
    try:
        return ((vf / vi) ** (1 / n)) - 1
    except Exception:
        return 'N/D'

def format_cagr(value: Union[float, str]) -> str:
    """
    Formats CAGR as percentage string with Brazilian locale (XX,XX%).
    """
    if value == 'N/D' or pd.isna(value) or isinstance(value, str):
        return 'N/D'
    val_pct = float(value) * 100
    formatted = f"{val_pct:,.2f}%"
    return formatted.replace(',', 'X').replace('.', ',').replace('X', '.')

def format_brl(value: float) -> str:
    """
    Formats float to Brazilian currency string format (dot thousands, comma decimals).
    """
    if pd.isna(value):
        return 'N/D'
    formatted = f"{value:,.2f}"
    return formatted.replace(',', 'X').replace('.', ',').replace('X', '.')

def format_number(value: float, decimals: int = 0) -> str:
    """
    Formats number with Brazilian locale (dot as thousands separator).
    """
    if pd.isna(value):
        return 'N/D'
    if decimals == 0:
        formatted = f"{int(round(value)):,d}"
    else:
        formatted = f"{value:,.{decimals}f}"
    return formatted.replace(',', 'X').replace('.', ',').replace('X', '.')

def _compute_cagr_column(df: pd.DataFrame, col_i: str, col_n: str, n: int) -> pd.Series:
    """Helper to compute CAGR for a DataFrame column."""
    return df.apply(lambda row: cagr(row[col_i], row[col_n], n), axis=1)

# ---------------------------------------------------------------------
# Quadro 3 - População AID
# ---------------------------------------------------------------------
def quadro_3_populacao_aid(pop_df: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    """
    Generates Quadro 3 - População da AID.
    Expected pop_df cols: ['Município', 'pop_i', 'pop_n'] (optional: 'UF')
    """
    df = pop_df.copy()
    uf_val = df['UF'].iloc[0] if 'UF' in df.columns and len(df) > 0 else 'BR'
    if 'UF' not in df.columns:
        df['UF'] = uf_val
    df = df.sort_values('Município')
    n = ano_n - ano_i
    
    # Calculate Total
    total_i = df['pop_i'].sum()
    total_n = df['pop_n'].sum()
    total_row = {'UF': uf_val, 'Município': 'Total da AID', 'pop_i': total_i, 'pop_n': total_n}
    df = pd.concat([df, pd.DataFrame([total_row])], ignore_index=True)
    
    df[f'CAGR (%) ({ano_n}/{ano_i})'] = _compute_cagr_column(df, 'pop_i', 'pop_n', n).apply(format_cagr)
    
    df[f'População {ano_i}'] = df['pop_i'].apply(lambda x: format_number(x, 0))
    df[f'População {ano_n}'] = df['pop_n'].apply(lambda x: format_number(x, 0))
    
    return df[['UF', 'Município', f'População {ano_i}', f'População {ano_n}', f'CAGR (%) ({ano_n}/{ano_i})']]

# ---------------------------------------------------------------------
# Quadro 4 - Densidade Demográfica
# ---------------------------------------------------------------------
def quadro_4_densidade_aid(dens_df: pd.DataFrame) -> pd.DataFrame:
    """
    Generates Quadro 4 - Densidade Demográfica.
    Expected dens_df cols: ['UF', 'Município', 'densidade']
    """
    df = dens_df.copy()
    df['Densidade Demográfica (hab/km²)'] = df['densidade'].apply(lambda x: format_number(x, 2))
    return df[['UF', 'Município', 'Densidade Demográfica (hab/km²)']]

# ---------------------------------------------------------------------
# Quadro 5 to 10 - Economic Variables (PIB, VABs)
# ---------------------------------------------------------------------
def _quadro_economico_base(df_in: pd.DataFrame, ano_i: int, ano_n: int, var_name: str) -> pd.DataFrame:
    df = df_in.copy()
    n = ano_n - ano_i
    uf_val = df['UF'].iloc[0] if 'UF' in df.columns and len(df) > 0 else 'BR'
    if 'UF' not in df.columns:
        df['UF'] = uf_val
    
    total_i = df['val_i'].sum()
    total_n = df['val_n'].sum()
    total_row = {'UF': uf_val, 'Município': 'Total da AID', 'val_i': total_i, 'val_n': total_n}
    df = pd.concat([df, pd.DataFrame([total_row])], ignore_index=True)
    
    df['CAGR (%)'] = _compute_cagr_column(df, 'val_i', 'val_n', n).apply(format_cagr)
    df[f'{var_name} {ano_i} (R$ 1.000)'] = df['val_i'].apply(format_brl)
    df[f'{var_name} {ano_n} (R$ 1.000)'] = df['val_n'].apply(format_brl)
    
    return df[['UF', 'Município', f'{var_name} {ano_i} (R$ 1.000)', f'{var_name} {ano_n} (R$ 1.000)', 'CAGR (%)']]

def quadro_5_pib_aid(pib_df: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    return _quadro_economico_base(pib_df, ano_i, ano_n, "PIB")

def quadro_7_vab_agropecuaria(vab_df: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    return _quadro_economico_base(vab_df, ano_i, ano_n, "VAB Agropecuária")

def quadro_8_vab_industria(vab_df: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    return _quadro_economico_base(vab_df, ano_i, ano_n, "VAB Indústria")

def quadro_9_vab_servicos(vab_df: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    return _quadro_economico_base(vab_df, ano_i, ano_n, "VAB Serviços")

def quadro_10_vab_adm_publica(vab_df: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    return _quadro_economico_base(vab_df, ano_i, ano_n, "VAB Adm Pública")

# ---------------------------------------------------------------------
# Quadros 6, 11-14 - Economic Comparatives
# ---------------------------------------------------------------------
def _quadro_comparativo_base(df_aid: pd.DataFrame, df_estado: pd.DataFrame, ano_i: int, ano_n: int, var_name: str) -> pd.DataFrame:
    aid_i = df_aid['val_i'].sum()
    aid_n = df_aid['val_n'].sum()
    
    res = []
    for _, row in df_estado.iterrows():
        res.append({
            'UF': row['UF'],
            'val_i': row['val_i'],
            'val_n': row['val_n']
        })
    res.append({'UF': 'Total da AID', 'val_i': aid_i, 'val_n': aid_n})
    
    df_res = pd.DataFrame(res)
    n = ano_n - ano_i
    df_res['CAGR (%)'] = _compute_cagr_column(df_res, 'val_i', 'val_n', n).apply(format_cagr)
    df_res[f'{var_name} {ano_i}'] = df_res['val_i'].apply(format_brl)
    df_res[f'{var_name} {ano_n}'] = df_res['val_n'].apply(format_brl)
    
    return df_res[['UF', f'{var_name} {ano_i}', f'{var_name} {ano_n}', 'CAGR (%)']]

def quadro_6_pib_comparativo(pib_aid: pd.DataFrame, pib_estado: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    return _quadro_comparativo_base(pib_aid, pib_estado, ano_i, ano_n, "PIB")

def quadro_11_vab_agro_comparativo(vab_aid: pd.DataFrame, vab_estado: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    return _quadro_comparativo_base(vab_aid, vab_estado, ano_i, ano_n, "VAB Agro")

def quadro_12_vab_ind_comparativo(vab_aid: pd.DataFrame, vab_estado: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    return _quadro_comparativo_base(vab_aid, vab_estado, ano_i, ano_n, "VAB Indústria")

def quadro_13_vab_serv_comparativo(vab_aid: pd.DataFrame, vab_estado: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    return _quadro_comparativo_base(vab_aid, vab_estado, ano_i, ano_n, "VAB Serviços")

def quadro_14_vab_adm_comparativo(vab_aid: pd.DataFrame, vab_estado: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    return _quadro_comparativo_base(vab_aid, vab_estado, ano_i, ano_n, "VAB Adm")

# ---------------------------------------------------------------------
# Quadros 15, 16 - Renda Per Capita
# ---------------------------------------------------------------------
def quadro_15_renda_pc_aid(renda_df: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    df = renda_df.copy()
    n = ano_n - ano_i
    uf_val = df['UF'].iloc[0] if 'UF' in df.columns and len(df) > 0 else 'BR'
    if 'UF' not in df.columns:
        df['UF'] = uf_val
    
    media_i = df['val_i'].mean()
    media_n = df['val_n'].mean()
    df = pd.concat([df, pd.DataFrame([{'UF': uf_val, 'Município': 'Média da AID', 'val_i': media_i, 'val_n': media_n}])], ignore_index=True)
    
    df['CAGR (%)'] = _compute_cagr_column(df, 'val_i', 'val_n', n).apply(format_cagr)
    df[f'Renda per capita {ano_i}'] = df['val_i'].apply(format_brl)
    df[f'Renda per capita {ano_n}'] = df['val_n'].apply(format_brl)
    
    return df[['UF', 'Município', f'Renda per capita {ano_i}', f'Renda per capita {ano_n}', 'CAGR (%)']]

def quadro_16_renda_pc_comparativo(renda_aid: pd.DataFrame, renda_estado: pd.DataFrame, renda_brasil: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    n = ano_n - ano_i
    aid_media_i = renda_aid['val_i'].mean()
    aid_media_n = renda_aid['val_n'].mean()
    
    est_i = renda_estado['val_i'].iloc[0]
    est_n = renda_estado['val_n'].iloc[0]
    
    br_i = renda_brasil['val_i'].iloc[0]
    br_n = renda_brasil['val_n'].iloc[0]
    
    data = [
        {'Região': 'Estado', 'val_i': est_i, 'val_n': est_n},
        {'Região': 'Brasil', 'val_i': br_i, 'val_n': br_n},
        {'Região': 'Média da AID', 'val_i': aid_media_i, 'val_n': aid_media_n}
    ]
    df = pd.DataFrame(data)
    df['CAGR (%)'] = _compute_cagr_column(df, 'val_i', 'val_n', n).apply(format_cagr)
    df[f'Renda {ano_i}'] = df['val_i'].apply(format_brl)
    df[f'Renda {ano_n}'] = df['val_n'].apply(format_brl)
    
    return df[['Região', f'Renda {ano_i}', f'Renda {ano_n}', 'CAGR (%)']]

# ---------------------------------------------------------------------
# Quadros 17, 18 - IDHM
# ---------------------------------------------------------------------
def get_idhm_class(val: float) -> str:
    if pd.isna(val): return 'N/D'
    if val < 0.500: return 'Muito Baixo'
    if val < 0.600: return 'Baixo'
    if val < 0.700: return 'Médio'
    if val < 0.800: return 'Alto'
    return 'Muito Alto'

def quadro_17_idhm_aid(idhm_df: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    df = idhm_df.copy()
    n = ano_n - ano_i
    uf_val = df['UF'].iloc[0] if 'UF' in df.columns and len(df) > 0 else 'BR'
    if 'UF' not in df.columns:
        df['UF'] = uf_val
    
    media_i = df['val_i'].mean()
    media_n = df['val_n'].mean()
    df = pd.concat([df, pd.DataFrame([{'UF': uf_val, 'Município': 'Média da AID', 'val_i': media_i, 'val_n': media_n}])], ignore_index=True)
    
    df['CAGR (%)'] = _compute_cagr_column(df, 'val_i', 'val_n', n).apply(format_cagr)
    df[f'IDHM {ano_i}'] = df['val_i'].apply(lambda x: format_number(x, 3))
    df[f'IDHM {ano_n}'] = df['val_n'].apply(lambda x: format_number(x, 3))
    
    return df[['UF', 'Município', f'IDHM {ano_i}', f'IDHM {ano_n}', 'CAGR (%)']]

def quadro_18_idhm_comparativo(idhm_aid: pd.DataFrame, idhm_estado: pd.DataFrame, idhm_brasil: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    n = ano_n - ano_i
    aid_media_i = idhm_aid['val_i'].mean()
    aid_media_n = idhm_aid['val_n'].mean()
    est_i = idhm_estado['val_i'].iloc[0]
    est_n = idhm_estado['val_n'].iloc[0]
    br_i = idhm_brasil['val_i'].iloc[0]
    br_n = idhm_brasil['val_n'].iloc[0]
    
    data = [
        {'Região': 'Estado', 'val_i': est_i, 'val_n': est_n},
        {'Região': 'Brasil', 'val_i': br_i, 'val_n': br_n},
        {'Região': 'Média da AID', 'val_i': aid_media_i, 'val_n': aid_media_n}
    ]
    df = pd.DataFrame(data)
    df['CAGR (%)'] = _compute_cagr_column(df, 'val_i', 'val_n', n).apply(format_cagr)
    df[f'IDHM {ano_i}'] = df['val_i'].apply(lambda x: format_number(x, 3))
    df[f'IDHM {ano_n}'] = df['val_n'].apply(lambda x: format_number(x, 3))
    
    # Classifications
    df[f'Classificação {ano_i}'] = df['val_i'].apply(get_idhm_class)
    df[f'Classificação {ano_n}'] = df['val_n'].apply(get_idhm_class)
    
    return df[['Região', f'IDHM {ano_i}', f'Classificação {ano_i}', f'IDHM {ano_n}', f'Classificação {ano_n}', 'CAGR (%)']]

# ---------------------------------------------------------------------
# Quadros 19-21 - Frota
# ---------------------------------------------------------------------
def quadro_19_frota_agregada_aid(frota_df: pd.DataFrame, ano_ref: int) -> pd.DataFrame:
    # Expected frota_df columns: ['Tipo', 'Quantidade']
    df = frota_df.groupby('Tipo', as_index=False)['Quantidade'].sum()
    order_dict = {'Motos': 1, 'Automóveis': 2, 'Caminhões': 3, 'Ônibus': 4}
    df['order'] = df['Tipo'].map(order_dict).fillna(99)
    df = df.sort_values('order').drop(columns=['order'])
    total = df['Quantidade'].sum()
    df['% da Frota'] = (df['Quantidade'] / total).apply(format_cagr)
    df = pd.concat([df, pd.DataFrame([{'Tipo': 'Total', 'Quantidade': total, '% da Frota': '100,00%'}])], ignore_index=True)
    df['Quantidade'] = df['Quantidade'].apply(lambda x: format_number(x, 0))
    df = df.rename(columns={'Tipo': 'Tipo de Veículo'})
    return df[['Tipo de Veículo', 'Quantidade', '% da Frota']]

def quadro_20_frota_municipal_aid(frota_df: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    df = frota_df.copy()
    uf_val = df['UF'].iloc[0] if 'UF' in df.columns and len(df) > 0 else 'BR'
    if 'UF' not in df.columns:
        df['UF'] = uf_val
    
    # Calculate Totals
    totals = {'UF': uf_val, 'Município': 'Total da AID'}
    for col in ['passeio_i', 'passeio_n', 'onibus_i', 'onibus_n', 'moto_i', 'moto_n', 'caminhao_i', 'caminhao_n']:
        if col in df.columns:
            totals[col] = df[col].sum()
    
    df = pd.concat([df, pd.DataFrame([totals])], ignore_index=True)
    
    mapping = {
        'passeio_i': f'Passeio {ano_i}', 'passeio_n': f'Passeio {ano_n}',
        'onibus_i': f'Ônibus {ano_i}', 'onibus_n': f'Ônibus {ano_n}',
        'moto_i': f'Moto {ano_i}', 'moto_n': f'Moto {ano_n}',
        'caminhao_i': f'Caminhões {ano_i}', 'caminhao_n': f'Caminhões {ano_n}'
    }
    
    for k, v in mapping.items():
        if k in df.columns:
            df[v] = df[k].apply(lambda x: format_number(x, 0))
            
    cols = ['UF', 'Município'] + [v for k, v in mapping.items() if k in df.columns]
    return df[cols]

def quadro_21_frota_crescimento_aid(frota_df: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    df = frota_df.copy()
    n = ano_n - ano_i
    uf_val = df['UF'].iloc[0] if 'UF' in df.columns and len(df) > 0 else 'BR'
    if 'UF' not in df.columns:
        df['UF'] = uf_val
    
    totals = {'UF': uf_val, 'Município': 'Média/Total da AID'}
    for col in ['passeio_i', 'passeio_n', 'onibus_i', 'onibus_n', 'moto_i', 'moto_n', 'caminhao_i', 'caminhao_n']:
        if col in df.columns:
            totals[col] = df[col].sum()
            
    df = pd.concat([df, pd.DataFrame([totals])], ignore_index=True)
    
    if 'passeio_i' in df.columns: df['CAGR Passeio'] = _compute_cagr_column(df, 'passeio_i', 'passeio_n', n).apply(format_cagr)
    if 'onibus_i' in df.columns: df['CAGR Ônibus'] = _compute_cagr_column(df, 'onibus_i', 'onibus_n', n).apply(format_cagr)
    if 'moto_i' in df.columns: df['CAGR Motocicletas'] = _compute_cagr_column(df, 'moto_i', 'moto_n', n).apply(format_cagr)
    if 'caminhao_i' in df.columns: df['CAGR Caminhões'] = _compute_cagr_column(df, 'caminhao_i', 'caminhao_n', n).apply(format_cagr)
    
    return df[['UF', 'Município', 'CAGR Passeio', 'CAGR Ônibus', 'CAGR Motocicletas', 'CAGR Caminhões']]

# ---------------------------------------------------------------------
# Quadros 22, 23 - Produção Agrícola
# ---------------------------------------------------------------------
def quadro_22_producao_agricola_aid(pam_df: pd.DataFrame, ano_i: int, ano_n: int) -> pd.DataFrame:
    df = pam_df.copy()
    n = ano_n - ano_i
    uf_val = df['UF'].iloc[0] if 'UF' in df.columns and len(df) > 0 else 'BR'
    if 'UF' not in df.columns:
        df['UF'] = uf_val
    
    total_i = df['prod_i'].sum()
    total_n = df['prod_n'].sum()
    df = pd.concat([df, pd.DataFrame([{'UF': uf_val, 'Município': 'Total da AID', 'prod_i': total_i, 'prod_n': total_n}])], ignore_index=True)
    
    df['CAGR (%)'] = _compute_cagr_column(df, 'prod_i', 'prod_n', n).apply(format_cagr)
    df[f'Produção {ano_i} (t)'] = df['prod_i'].apply(lambda x: format_number(x, 0))
    df[f'Produção {ano_n} (t)'] = df['prod_n'].apply(lambda x: format_number(x, 0))
    
    return df[['UF', 'Município', f'Produção {ano_i} (t)', f'Produção {ano_n} (t)', 'CAGR (%)']]

def quadro_23_produtos_agricolas_aid(pam_df: pd.DataFrame, ano_ref: int) -> pd.DataFrame:
    # Expected pam_df cols: ['Cultura', 'Quantidade']
    df = pam_df.groupby('Cultura', as_index=False)['Quantidade'].sum().sort_values('Quantidade', ascending=False)
    total = df['Quantidade'].sum()
    df['% do Total'] = (df['Quantidade'] / total).apply(format_cagr)
    
    df = pd.concat([df, pd.DataFrame([{'Cultura': 'Total', 'Quantidade': total, '% do Total': '100,00%'}])], ignore_index=True)
    df['Quantidade Produzida (t)'] = df['Quantidade'].apply(lambda x: format_number(x, 0))
    return df[['Cultura', 'Quantidade Produzida (t)', '% do Total']]

# ---------------------------------------------------------------------
# Quadros 24, 25 - Balança Comercial
# ---------------------------------------------------------------------
def quadro_24_balanca_comercial_aid(comex_df: pd.DataFrame, ano_ref: int) -> pd.DataFrame:
    df = comex_df.copy()
    uf_val = df['UF'].iloc[0] if 'UF' in df.columns and len(df) > 0 else 'BR'
    if 'UF' not in df.columns:
        df['UF'] = uf_val
    
    total_exp = df['exportacao'].sum()
    total_imp = df['importacao'].sum()
    df = pd.concat([df, pd.DataFrame([{'UF': uf_val, 'Município': 'Total da AID', 'exportacao': total_exp, 'importacao': total_imp}])], ignore_index=True)
    
    df['saldo'] = df['exportacao'] - df['importacao']
    
    df['Exportação (US$ FOB)'] = df['exportacao'].apply(format_brl)
    df['Importação (US$ FOB)'] = df['importacao'].apply(format_brl)
    df['Saldo Comercial'] = df['saldo'].apply(format_brl)
    
    return df[['UF', 'Município', 'Exportação (US$ FOB)', 'Importação (US$ FOB)', 'Saldo Comercial']]

def quadro_25_balanca_comercial_estadual(comex_estado_df: pd.DataFrame, ano_ref: int) -> pd.DataFrame:
    df = comex_estado_df.copy()
    df['saldo'] = df['exportacao'] - df['importacao']
    
    df['Exportação'] = df['exportacao'].apply(format_brl)
    df['Importação'] = df['importacao'].apply(format_brl)
    df['Saldo'] = df['saldo'].apply(format_brl)
    
    return df[['UF', 'Estado', 'Exportação', 'Importação', 'Saldo']]

# ---------------------------------------------------------------------
# Quadro 26 - População AII
# ---------------------------------------------------------------------
def quadro_26_populacao_aii(pop_aii_df: pd.DataFrame, ano_i: int, ano_f: int) -> pd.DataFrame:
    df = pop_aii_df.copy()
    uf_val = df['UF'].iloc[0] if 'UF' in df.columns and len(df) > 0 else 'BR'
    if 'UF' not in df.columns:
        df['UF'] = uf_val
    n = ano_f - ano_i
    
    total_i = df['pop_i'].sum()
    total_f = df['pop_f'].sum()
    df = pd.concat([df, pd.DataFrame([{'UF': uf_val, 'Município': 'Total da AII', 'pop_i': total_i, 'pop_f': total_f}])], ignore_index=True)
    
    df['CAGR (%)'] = _compute_cagr_column(df, 'pop_i', 'pop_f', n).apply(format_cagr)
    df[f'População {ano_i}'] = df['pop_i'].apply(lambda x: format_number(x, 0))
    df[f'População {ano_f}'] = df['pop_f'].apply(lambda x: format_number(x, 0))
    
    return df[['UF', 'Município', f'População {ano_i}', f'População {ano_f}', 'CAGR (%)']]

# ---------------------------------------------------------------------
# Quadro 27 - Produtos que Trafegam
# ---------------------------------------------------------------------
def quadro_27_produtos_trafegam(carga_df: pd.DataFrame) -> pd.DataFrame:
    """
    Excludes empty trucks, computes % per NCM group.
    Expected cols: ['NCM', 'caminhoes']
    """
    df = carga_df.copy()
    
    # EXCLUDE empty trucks (caminhões vazios)
    empty_keywords = ['vazio', 'vazios', 'empty', 'sem carga']
    mask = df['NCM'].str.lower().apply(lambda x: not any(k in str(x) for k in empty_keywords))
    df_filtered = df[mask].copy()
    
    total = df_filtered['caminhoes'].sum()
    df_filtered['% do Total de Caminhões'] = (df_filtered['caminhoes'] / total).apply(format_cagr)
    df_filtered = df_filtered.rename(columns={'NCM': 'Descrição da Seção (NCM)'})
    
    # Add Total row
    df_filtered = pd.concat([df_filtered, pd.DataFrame([{'Descrição da Seção (NCM)': 'Total', 'caminhoes': total, '% do Total de Caminhões': '100,00%'}])], ignore_index=True)
    
    return df_filtered[['Descrição da Seção (NCM)', '% do Total de Caminhões']]

# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------
def filter_aii_100k(pop_aii_df: pd.DataFrame, ano_ref: int) -> List[str]:
    """
    Filters AII municipalities with population > 100k in the reference year.
    Expected cols: ['cod_ibge', 'pop_ref']
    """
    filtered = pop_aii_df[pop_aii_df['pop_ref'] > 100000]
    return filtered['cod_ibge'].astype(str).tolist()

def apply_60_percent_rule(viagens_df: pd.DataFrame) -> pd.DataFrame:
    """
    Applies the 60% cumulative rule for volume_viagens.
    Input cols: [cod_ibge, nome, volume_viagens]
    """
    df = viagens_df.copy()
    df = df.sort_values(by='volume_viagens', ascending=False).reset_index(drop=True)
    
    total_viagens = df['volume_viagens'].sum()
    df['pct'] = df['volume_viagens'] / total_viagens
    df['pct_acumulado'] = df['pct'].cumsum()
    
    # Keep up to 60% (inclusive of the row that crosses 60%)
    cutoff_index = df[df['pct_acumulado'] >= 0.60].index
    if len(cutoff_index) > 0:
        idx = cutoff_index[0]
        df_filtered = df.loc[:idx].copy()
    else:
        df_filtered = df.copy()
        
    return df_filtered
