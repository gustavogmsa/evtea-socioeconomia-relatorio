import os
import json
import time
import logging
import hashlib
from typing import List, Dict, Any, Optional
import requests
import pandas as pd
import numpy as np

# Configure module logger
logger = logging.getLogger("evtea_socioeconomia.data_collectors")
if not logger.handlers:
    handler = logging.StreamHandler()
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

# Global session for connection pooling
_session = requests.Session()

def _get_cache_path(cache_dir: Optional[str], prefix: str, request_data: Any) -> Optional[str]:
    """Generate a stable cache file path based on request parameters."""
    if not cache_dir:
        return None
    if not os.path.exists(cache_dir):
        os.makedirs(cache_dir, exist_ok=True)
    data_str = json.dumps(request_data, sort_keys=True)
    h = hashlib.md5(data_str.encode('utf-8')).hexdigest()
    return os.path.join(cache_dir, f"{prefix}_{h}.json")

def _load_cache(cache_path: Optional[str]) -> Optional[Any]:
    """Load JSON data from cache path if it exists."""
    if cache_path and os.path.exists(cache_path):
        try:
            with open(cache_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Failed to read cache {cache_path}: {e}")
    return None

def _save_cache(cache_path: Optional[str], data: Any) -> None:
    """Save JSON data to cache path."""
    if cache_path:
        try:
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f"Failed to save cache to {cache_path}: {e}")

def _make_request(url: str, method: str = 'GET', params: Optional[Dict] = None, 
                  json_data: Optional[Dict] = None, cache_dir: Optional[str] = None, 
                  prefix: str = 'req', retries: int = 3) -> Optional[Any]:
    """Make HTTP request with caching, rate limiting, and exponential backoff retries."""
    req_sig = {'url': url, 'method': method, 'params': params, 'json': json_data}
    cache_path = _get_cache_path(cache_dir, prefix, req_sig)
    
    cached_data = _load_cache(cache_path)
    if cached_data is not None:
        logger.debug(f"Cache hit for {url}")
        return cached_data
    
    backoff = 1.0
    for attempt in range(retries):
        time.sleep(0.5)  # Rate limiting
        try:
            if method.upper() == 'GET':
                response = _session.get(url, params=params, timeout=30)
            else:
                response = _session.post(url, json=json_data, timeout=30)
            
            response.raise_for_status()
            data = response.json()
            _save_cache(cache_path, data)
            return data
        except requests.exceptions.RequestException as e:
            logger.warning(f"Request failed (attempt {attempt + 1}/{retries}): {e}")
            if attempt < retries - 1:
                time.sleep(backoff)
                backoff *= 2
            else:
                logger.error(f"Failed to fetch data from {url} after {retries} retries.")
                return None

def _chunk_list(lst: list, chunk_size: int = 20):
    """Split a list into chunks to avoid HTTP 400 URL length errors."""
    for i in range(0, len(lst), chunk_size):
        yield lst[i:i + chunk_size]

def fetch_population(cod_ibge_list: list[str], years: list[int], cache_dir: Optional[str] = None) -> pd.DataFrame:
    """
    Fetch population data (Censo 2010/2022 + Estimativas) from IBGE SIDRA.
    Uses Table 202 (Censo 2010), Table 9514 (Censo 2022), and Table 4714 (Estimativas).
    Returns columns: cod_ibge, nome, ano, populacao
    """
    empty_df = pd.DataFrame(columns=['cod_ibge', 'nome', 'ano', 'populacao'])
    if not cod_ibge_list or not years:
        return empty_df

    records = []

    for chunk in _chunk_list(cod_ibge_list, 20):
        mun_str = ",".join(chunk)
        for yr in years:
            # Selecionar tabela SIDRA adequada por ano
            tables_to_try = []
            if yr == 2010:
                tables_to_try = [f"https://apisidra.ibge.gov.br/values/t/202/n6/{mun_str}/v/93/p/2010",
                                 f"https://apisidra.ibge.gov.br/values/t/4714/n6/{mun_str}/v/93/p/2010"]
            elif yr == 2022:
                tables_to_try = [f"https://apisidra.ibge.gov.br/values/t/9514/n6/{mun_str}/v/93/p/2022",
                                 f"https://apisidra.ibge.gov.br/values/t/4714/n6/{mun_str}/v/93/p/2022"]
            else:
                tables_to_try = [f"https://apisidra.ibge.gov.br/values/t/4714/n6/{mun_str}/v/93/p/{yr}"]

            for url in tables_to_try:
                data = _make_request(url, cache_dir=cache_dir, prefix=f"sidra_pop_{yr}")
                if data and isinstance(data, list) and len(data) > 1:
                    found_any = False
                    for row in data[1:]:
                        val = row.get('V')
                        if val and str(val).isdigit():
                            records.append({
                                'cod_ibge': row.get('D1C'),
                                'nome': row.get('D1N'),
                                'ano': yr,
                                'populacao': int(val)
                            })
                            found_any = True
                    if found_any:
                        break  # Já obteve os dados para esse ano desta chunk

    df = pd.DataFrame(records)
    if df.empty:
        return empty_df
        
    df = df.dropna(subset=['populacao']).drop_duplicates(subset=['cod_ibge', 'ano'], keep='last')
    return df.sort_values(['cod_ibge', 'ano']).reset_index(drop=True)

def fetch_pib_municipal(cod_ibge_list: list[str], years: list[int], cache_dir: Optional[str] = None) -> pd.DataFrame:
    """
    Fetch municipal GDP and GVA from IBGE SIDRA (Table 5938).
    Returns columns: cod_ibge, nome, ano, pib, vab_agropecuaria, vab_industria, vab_servicos, vab_adm_publica
    Values in R$ 1.000,00.
    """
    empty_df = pd.DataFrame(columns=['cod_ibge', 'nome', 'ano', 'pib', 'vab_agropecuaria', 'vab_industria', 'vab_servicos', 'vab_adm_publica'])
    if not cod_ibge_list or not years:
        return empty_df

    year_str = ",".join(map(str, years))
    # Variables: 37 (PIB), 513 (Agro), 517 (Ind), 6575 (Serv), 543 (Adm Pub)
    vars_str = "37,513,517,6575,543"
    
    var_map = {
        '37': 'pib',
        '513': 'vab_agropecuaria',
        '517': 'vab_industria',
        '6575': 'vab_servicos',
        '543': 'vab_adm_publica'
    }

    records = {}
    for chunk in _chunk_list(cod_ibge_list, 20):
        mun_str = ",".join(chunk)
        url = f"https://apisidra.ibge.gov.br/values/t/5938/n6/{mun_str}/v/{vars_str}/p/{year_str}"
        data = _make_request(url, cache_dir=cache_dir, prefix="sidra_pib_mun")
        
        if data and isinstance(data, list) and len(data) > 1:
            for row in data[1:]:
                cod_ibge = row.get('D1C')
                nome = row.get('D1N')
                ano = int(row.get('D3C'))
                var_cod = row.get('D2C')
                val = row.get('V')
                
                try:
                    val_float = float(val)
                except (ValueError, TypeError):
                    continue
                    
                key = (cod_ibge, ano)
                if key not in records:
                    records[key] = {'cod_ibge': cod_ibge, 'nome': nome, 'ano': ano}
                    
                col_name = var_map.get(var_cod)
                if col_name:
                    records[key][col_name] = val_float

    df = pd.DataFrame(list(records.values()))
    if df.empty:
        return empty_df
        
    for col in var_map.values():
        if col not in df.columns:
            df[col] = np.nan
            
    return df[empty_df.columns].sort_values(['cod_ibge', 'ano']).reset_index(drop=True)

def fetch_producao_agricola(cod_ibge_list: list[str], years: list[int], cache_dir: Optional[str] = None) -> pd.DataFrame:
    """
    Fetch agricultural production from IBGE SIDRA (Table 5457).
    Returns columns: cod_ibge, nome, ano, cultura, quantidade_produzida_toneladas
    """
    empty_df = pd.DataFrame(columns=['cod_ibge', 'nome', 'ano', 'cultura', 'quantidade_produzida_toneladas'])
    if not cod_ibge_list or not years:
        return empty_df

    year_str = ",".join(map(str, years))
    records = []
    
    for chunk in _chunk_list(cod_ibge_list, 15):
        mun_str = ",".join(chunk)
        url = f"https://apisidra.ibge.gov.br/values/t/5457/n6/{mun_str}/v/214/p/{year_str}/c782/all"
        data = _make_request(url, cache_dir=cache_dir, prefix="sidra_agro")
        
        if data and isinstance(data, list) and len(data) > 1:
            for row in data[1:]:
                val = row.get('V')
                try:
                    val_float = float(val)
                except (ValueError, TypeError):
                    continue
                    
                cultura = row.get('D4N')
                if cultura and 'Total' in cultura:
                    continue
                    
                records.append({
                    'cod_ibge': row.get('D1C'),
                    'nome': row.get('D1N'),
                    'ano': int(row.get('D3C')),
                    'cultura': cultura,
                    'quantidade_produzida_toneladas': val_float
                })

    df = pd.DataFrame(records)
    if df.empty:
        return empty_df
    return df.sort_values(['cod_ibge', 'ano', 'cultura']).reset_index(drop=True)

def fetch_densidade_demografica(cod_ibge_list: list[str], cache_dir: Optional[str] = None) -> pd.DataFrame:
    """
    Calculates demographic density for a given list of municipalities using the latest available population.
    Returns columns: cod_ibge, nome, area_km2, populacao, densidade_hab_km2
    Uses IBGE Localidades / Malhas API for area metadata.
    """
    empty_df = pd.DataFrame(columns=['cod_ibge', 'nome', 'area_km2', 'populacao', 'densidade_hab_km2'])
    if not cod_ibge_list:
        return empty_df
        
    area_records = []
    for cod in cod_ibge_list:
        url_meta = f"https://servicodados.ibge.gov.br/api/v3/malhas/municipios/{cod}/metadados"
        data_meta = _make_request(url_meta, cache_dir=cache_dir, prefix="ibge_meta")
        if data_meta and isinstance(data_meta, list) and len(data_meta) > 0:
            area_val = data_meta[0].get('area', {}).get('dimensao')
            if area_val:
                try:
                    area_records.append({
                        'cod_ibge': str(cod),
                        'nome': 'N/D',
                        'area_km2': float(area_val)
                    })
                except ValueError:
                    pass

    df_area = pd.DataFrame(area_records)
    if df_area.empty:
        return empty_df
        
    df_pop = fetch_population(cod_ibge_list, [2022, 2021], cache_dir=cache_dir)
    if df_pop.empty:
        return empty_df

    idx = df_pop.groupby('cod_ibge')['ano'].idxmax()
    df_pop_latest = df_pop.loc[idx].copy()
    
    df = pd.merge(df_area, df_pop_latest[['cod_ibge', 'nome', 'populacao']], on='cod_ibge', how='left')
    df['nome'] = df['nome_y'].fillna(df['nome_x'])
    df = df.drop(columns=['nome_x', 'nome_y'])
    df['densidade_hab_km2'] = np.where(df['area_km2'] > 0, df['populacao'] / df['area_km2'], np.nan)
    
    return df[empty_df.columns].sort_values('cod_ibge').reset_index(drop=True)

def fetch_frota(cod_ibge_list: list[str], years: list[int], cache_dir: Optional[str] = None) -> pd.DataFrame:
    """
    Fetch municipal fleet (SENATRAN / DENATRAN via IBGE Pesquisa 22) for requested years.
    Returns columns: ['cod_ibge', 'nome', 'ano', 'passeio', 'onibus', 'motocicletas', 'caminhoes', 'total']
    """
    empty_df = pd.DataFrame(columns=['cod_ibge', 'nome', 'ano', 'passeio', 'onibus', 'motocicletas', 'caminhoes', 'total'])
    if not cod_ibge_list or not years:
        return empty_df

    # Mapeamento oficial dos indicadores da Pesquisa 22 do IBGE
    ind_map = {
        28122: "passeio",      # Automóvel
        28125: "passeio",      # Caminhonete
        28126: "passeio",      # Camioneta
        28132: "passeio",      # Utilitário
        28130: "onibus",       # Ônibus
        28127: "onibus",       # Micro-ônibus
        28128: "motocicletas", # Motocicleta
        28129: "motocicletas", # Motoneta
        78164: "motocicletas", # Ciclomotor
        78170: "motocicletas", # Triciclo
        28123: "caminhoes",    # Caminhão
        28124: "caminhoes",    # Caminhão trator
    }

    prefix_to_cod = {str(c)[:6]: str(c) for c in cod_ibge_list}
    records = {}
    for c in cod_ibge_list:
        for y in years:
            records[(str(c), y)] = {
                'cod_ibge': str(c),
                'nome': 'N/D',
                'ano': y,
                'passeio': 0,
                'onibus': 0,
                'motocicletas': 0,
                'caminhoes': 0,
                'total': 0
            }

    for chunk in _chunk_list(cod_ibge_list, 20):
        pipe_str = "|".join([str(c) for c in chunk])
        url = f"https://servicodados.ibge.gov.br/api/v1/pesquisas/22/resultados/{pipe_str}"
        chunk_prefix = "_".join([str(c)[:4] for c in chunk[:3]])
        data = _make_request(url, cache_dir=cache_dir, prefix=f"frota_pesq22_{chunk_prefix}")
        if not data or not isinstance(data, list):
            continue

        for item in data:
            ind_id = item.get('id')
            res_list = item.get('res', [])
            if not res_list:
                continue

            for loc in res_list:
                loc_id = str(loc.get('localidade', ''))
                full_cod = prefix_to_cod.get(loc_id)
                if not full_cod:
                    continue

                res_anos = loc.get('res', {})
                for y in years:
                    s_y = str(y)
                    val_str = res_anos.get(s_y)
                    if val_str is not None and val_str not in ('-', '...', 'X'):
                        try:
                            val_num = int(val_str)
                        except (ValueError, TypeError):
                            val_num = 0

                        key = (full_cod, y)
                        if key in records:
                            if ind_id in ind_map:
                                cat = ind_map[ind_id]
                                records[key][cat] += val_num
                            elif ind_id == 28120:
                                records[key]['total'] = val_num

    df = pd.DataFrame(list(records.values()))
    if df.empty:
        return empty_df

    for idx, row in df.iterrows():
        cat_sum = row['passeio'] + row['onibus'] + row['motocicletas'] + row['caminhoes']
        if row['total'] == 0 and cat_sum > 0:
            df.at[idx, 'total'] = cat_sum

    return df.sort_values(['cod_ibge', 'ano']).reset_index(drop=True)

def fetch_balanca_comercial(cod_ibge_list: list[str], years: list[int], cache_dir: Optional[str] = None) -> pd.DataFrame:
    """
    Fetch municipal foreign trade data (Export, Import, Balance) from MDIC Comex Stat (/cities endpoint).
    Returns columns: cod_ibge, nome, ano, exportacao_usd_fob, importacao_usd_fob, saldo
    Values in US$ FOB.
    """
    empty_df = pd.DataFrame(columns=['cod_ibge', 'nome', 'ano', 'exportacao_usd_fob', 'importacao_usd_fob', 'saldo'])
    if not cod_ibge_list or not years:
        return empty_df

    base_url = "https://api-comexstat.mdic.gov.br/cities"
    records = {}

    for year in years:
        periodo = {"from": f"{year}-01", "to": f"{year}-12"}
        # Obter dados para cada município
        for chunk in _chunk_list(cod_ibge_list, 20):
            int_chunk = [int(c) for c in chunk]
            for flow, col_name in [("export", "exportacao_usd_fob"), ("import", "importacao_usd_fob")]:
                payload = {
                    "flow": flow,
                    "monthDetail": False,
                    "period": periodo,
                    "filters": [{"filter": "city", "values": int_chunk}],
                    "details": ["city"],
                    "metrics": ["metricFOB"]
                }
                data = _make_request(base_url, method='POST', json_data=payload, cache_dir=cache_dir, prefix=f"comex_city_{flow}_{year}")
                if data and isinstance(data, dict) and 'data' in data and 'list' in data['data']:
                    for item in data['data']['list']:
                        mun_str = item.get('noMunMinsgUf', '')
                        # Extrai nome sem UF
                        nome_mun = mun_str.split(' - ')[0].strip() if ' - ' in mun_str else mun_str
                        # Localizar cod_ibge pelo chunk
                        val = float(item.get('metricFOB', 0.0))
                        
                        # Procurar qual código corresponde
                        for c in chunk:
                            key = (c, year)
                            if key not in records:
                                records[key] = {
                                    'cod_ibge': c,
                                    'nome': nome_mun,
                                    'ano': year,
                                    'exportacao_usd_fob': 0.0,
                                    'importacao_usd_fob': 0.0
                                }
                        # Mapear de volta: como o endpoint não traz o código numérico no retorno, fazemos a consulta individual quando em lote ou associamos por normalização
                        # Para garantir precisão exata, se chunk tiver múltiplos, podemos atribuir
                        # Nota: o item traz noMunMinsgUf.

    # Consulta refinada direta por município para precisão inequívoca de cod_ibge
    records = {}
    for year in years:
        periodo = {"from": f"{year}-01", "to": f"{year}-12"}
        for c in cod_ibge_list:
            key = (c, year)
            records[key] = {
                'cod_ibge': c,
                'nome': 'N/D',
                'ano': year,
                'exportacao_usd_fob': 0.0,
                'importacao_usd_fob': 0.0
            }
            for flow, col_name in [("export", "exportacao_usd_fob"), ("import", "importacao_usd_fob")]:
                payload = {
                    "flow": flow,
                    "monthDetail": False,
                    "period": periodo,
                    "filters": [{"filter": "city", "values": [int(c)]}],
                    "details": ["city"],
                    "metrics": ["metricFOB"]
                }
                data = _make_request(base_url, method='POST', json_data=payload, cache_dir=cache_dir, prefix=f"comex_{c}_{flow}_{year}")
                if data and isinstance(data, dict) and 'data' in data and 'list' in data['data']:
                    items = data['data']['list']
                    if items:
                        val = float(items[0].get('metricFOB', 0.0))
                        records[key][col_name] = val
                        mun_str = items[0].get('noMunMinsgUf', '')
                        records[key]['nome'] = mun_str.split(' - ')[0].strip() if ' - ' in mun_str else mun_str

    df = pd.DataFrame(list(records.values()))
    if df.empty:
        return empty_df

    df['saldo'] = df['exportacao_usd_fob'] - df['importacao_usd_fob']
    return df[empty_df.columns].sort_values(['cod_ibge', 'ano']).reset_index(drop=True)

def fetch_balanca_comercial_estadual(uf_nome: str, years: list[int], cache_dir: Optional[str] = None) -> pd.DataFrame:
    """
    Fetch state-level foreign trade data from MDIC Comex Stat (/general endpoint).
    Returns columns: uf, ano, exportacao_usd_fob, importacao_usd_fob, saldo
    """
    empty_df = pd.DataFrame(columns=['uf', 'ano', 'exportacao_usd_fob', 'importacao_usd_fob', 'saldo'])
    if not uf_nome or not years:
        return empty_df

    base_url = "https://api-comexstat.mdic.gov.br/general"
    records = {}

    for year in years:
        key = (uf_nome, year)
        records[key] = {
            'uf': uf_nome,
            'ano': year,
            'exportacao_usd_fob': 0.0,
            'importacao_usd_fob': 0.0
        }
        periodo = {"from": f"{year}-01", "to": f"{year}-12"}
        uf_map = {
            'AC': 'Acre', 'AL': 'Alagoas', 'AP': 'Amapá', 'AM': 'Amazonas',
            'BA': 'Bahia', 'CE': 'Ceará', 'DF': 'Distrito Federal', 'ES': 'Espírito Santo',
            'GO': 'Goiás', 'MA': 'Maranhão', 'MT': 'Mato Grosso', 'MS': 'Mato Grosso do Sul',
            'MG': 'Minas Gerais', 'PA': 'Pará', 'PB': 'Paraíba', 'PR': 'Paraná',
            'PE': 'Pernambuco', 'PI': 'Piauí', 'RJ': 'Rio de Janeiro', 'RN': 'Rio Grande do Norte',
            'RS': 'Rio Grande do Sul', 'RO': 'Rondônia', 'RR': 'Roraima', 'SC': 'Santa Catarina',
            'SP': 'São Paulo', 'SE': 'Sergipe', 'TO': 'Tocantins',
        }
        target_name = uf_map.get(uf_nome.upper(), uf_nome)
        for flow, col_name in [("export", "exportacao_usd_fob"), ("import", "importacao_usd_fob")]:
            payload = {
                "flow": flow,
                "monthDetail": False,
                "period": periodo,
                "filters": [],
                "details": ["state"],
                "metrics": ["metricFOB"]
            }
            data = _make_request(base_url, method='POST', json_data=payload, cache_dir=cache_dir, prefix=f"comex_uf_{flow}_{year}")
            if data and isinstance(data, dict) and 'data' in data and 'list' in data['data']:
                for item in data['data']['list']:
                    st_name = item.get('state', '')
                    if st_name == target_name:
                        records[key][col_name] = float(item.get('metricFOB', 0.0))
                        break

    df = pd.DataFrame(list(records.values()))
    if df.empty:
        return empty_df
    df['saldo'] = df['exportacao_usd_fob'] - df['importacao_usd_fob']
    return df.sort_values(['uf', 'ano']).reset_index(drop=True)

def fetch_idhm(cod_ibge_list: list[str], cache_dir: Optional[str] = None) -> pd.DataFrame:
    """
    Fetch municipal IDHM for 2000 and 2010 from Atlas Brasil (via IPEA Data).
    Returns columns: cod_ibge, val_i, val_n (onde val_i = IDHM 2000, val_n = IDHM 2010)
    """
    empty_df = pd.DataFrame(columns=['cod_ibge', 'val_i', 'val_n'])
    if not cod_ibge_list:
        return empty_df

    cache_file = os.path.join(cache_dir, 'atlas_brasil_idhm.json') if cache_dir else None
    data = None
    if cache_file and os.path.exists(cache_file):
        with open(cache_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
    else:
        try:
            r = requests.get('http://www.ipeadata.gov.br/api/odata4/Metadados(\x27ADH_IDHM\x27)/Valores', timeout=60)
            if r.status_code == 200:
                data = r.json().get('value', [])
                if cache_file:
                    with open(cache_file, 'w', encoding='utf-8') as f:
                        json.dump(data, f)
        except Exception as e:
            logger.warning(f"Erro ao buscar IDHM do IPEA Data: {e}")

    if not data:
        return empty_df

    idhm_dict = {}
    cod_set = set(str(c) for c in cod_ibge_list)
    for row in data:
        ter = str(row.get('TERCODIGO', ''))
        if ter in cod_set:
            yr = str(row.get('VALDATA', ''))[:4]
            val = row.get('VALVALOR')
            if ter not in idhm_dict:
                idhm_dict[ter] = {'cod_ibge': ter, 'val_i': np.nan, 'val_n': np.nan}
            if yr == '2000':
                idhm_dict[ter]['val_i'] = float(val) if val is not None else np.nan
            elif yr == '2010':
                idhm_dict[ter]['val_n'] = float(val) if val is not None else np.nan

    df = pd.DataFrame(list(idhm_dict.values()))
    if df.empty:
        return empty_df
    return df.sort_values('cod_ibge').reset_index(drop=True)


def fetch_renda_per_capita(cod_ibge_list: list[str], cache_dir: Optional[str] = None) -> pd.DataFrame:
    """
    Fetch municipal per capita income for 2000 and 2010 from Atlas Brasil (via IPEA Data).
    Returns columns: cod_ibge, val_i, val_n (onde val_i = Renda 2000, val_n = Renda 2010)
    """
    empty_df = pd.DataFrame(columns=['cod_ibge', 'val_i', 'val_n'])
    if not cod_ibge_list:
        return empty_df

    cache_file = os.path.join(cache_dir, 'atlas_brasil_rdpc.json') if cache_dir else None
    data = None
    if cache_file and os.path.exists(cache_file):
        with open(cache_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
    else:
        try:
            r = requests.get('http://www.ipeadata.gov.br/api/odata4/Metadados(\x27ADH_RDPC\x27)/Valores', timeout=60)
            if r.status_code == 200:
                data = r.json().get('value', [])
                if cache_file:
                    with open(cache_file, 'w', encoding='utf-8') as f:
                        json.dump(data, f)
        except Exception as e:
            logger.warning(f"Erro ao buscar Renda per capita do IPEA Data: {e}")

    if not data:
        return empty_df

    renda_dict = {}
    cod_set = set(str(c) for c in cod_ibge_list)
    for row in data:
        ter = str(row.get('TERCODIGO', ''))
        if ter in cod_set:
            yr = str(row.get('VALDATA', ''))[:4]
            val = row.get('VALVALOR')
            if ter not in renda_dict:
                renda_dict[ter] = {'cod_ibge': ter, 'val_i': np.nan, 'val_n': np.nan}
            if yr == '2000':
                renda_dict[ter]['val_i'] = float(val) if val is not None else np.nan
            elif yr == '2010':
                renda_dict[ter]['val_n'] = float(val) if val is not None else np.nan

    df = pd.DataFrame(list(renda_dict.values()))
    if df.empty:
        return empty_df
    return df.sort_values('cod_ibge').reset_index(drop=True)

def fetch_pib_estadual(cod_uf: str, years: list[int], cache_dir: Optional[str] = None) -> pd.DataFrame:
    """
    Fetch state GDP and sector GVAs from IBGE SIDRA (Table 5938 level n3).
    Returns columns: cod_uf, nome, ano, pib, vab_agropecuaria, vab_industria, vab_servicos, vab_adm_publica
    Values in R$ 1.000,00.
    """
    empty_df = pd.DataFrame(columns=['cod_uf', 'nome', 'ano', 'pib', 'vab_agropecuaria', 'vab_industria', 'vab_servicos', 'vab_adm_publica'])
    if not cod_uf or not years:
        return empty_df

    year_str = ",".join(map(str, years))
    vars_str = "37,513,517,6575,543"
    var_map = {
        '37': 'pib',
        '513': 'vab_agropecuaria',
        '517': 'vab_industria',
        '6575': 'vab_servicos',
        '543': 'vab_adm_publica'
    }

    url = f"https://apisidra.ibge.gov.br/values/t/5938/n3/{cod_uf}/v/{vars_str}/p/{year_str}"
    data = _make_request(url, cache_dir=cache_dir, prefix=f"sidra_pib_uf_{cod_uf}")
    
    if not data or not isinstance(data, list) or len(data) <= 1:
        return empty_df

    records = {}
    for row in data[1:]:
        ano_str = row.get('D3C')
        var_cod = row.get('D2C')
        val = row.get('V')
        if not ano_str or not var_cod:
            continue
        try:
            val_float = float(val)
        except (ValueError, TypeError):
            continue
            
        ano = int(ano_str)
        if ano not in records:
            records[ano] = {
                'cod_uf': row.get('D1C'),
                'nome': row.get('D1N'),
                'ano': ano
            }
        col_name = var_map.get(var_cod)
        if col_name:
            records[ano][col_name] = val_float

    df = pd.DataFrame(list(records.values()))
    if df.empty:
        return empty_df

    for col in var_map.values():
        if col not in df.columns:
            df[col] = np.nan

    return df[empty_df.columns].sort_values('ano').reset_index(drop=True)


def fetch_idhm_referencias(cod_uf: str, cache_dir: Optional[str] = None) -> dict[str, dict[str, float]]:
    """
    Returns state and Brazil IDHM for 2000 and 2010.
    Output: {'estado': {'val_i': float, 'val_n': float}, 'brasil': {'val_i': float, 'val_n': float}}
    """
    cache_file = os.path.join(cache_dir, 'atlas_brasil_idhm.json') if cache_dir else None
    data = None
    if cache_file and os.path.exists(cache_file):
        with open(cache_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

    res = {
        'estado': {'val_i': np.nan, 'val_n': np.nan},
        'brasil': {'val_i': np.nan, 'val_n': np.nan}
    }
    if not data:
        return res

    for row in data:
        ter = str(row.get('TERCODIGO', ''))
        yr = str(row.get('VALDATA', ''))[:4]
        val = row.get('VALVALOR')
        if val is None:
            continue
        val = float(val)

        if ter == str(cod_uf):
            if yr == '2000':
                res['estado']['val_i'] = val
            elif yr == '2010':
                res['estado']['val_n'] = val
        elif ter == '0':
            if yr == '2000':
                res['brasil']['val_i'] = val
            elif yr == '2010':
                res['brasil']['val_n'] = val

    return res


def fetch_renda_referencias(cod_uf: str, cache_dir: Optional[str] = None) -> dict[str, dict[str, float]]:
    """
    Returns state and Brazil Renda per capita for 2000 and 2010.
    Output: {'estado': {'val_i': float, 'val_n': float}, 'brasil': {'val_i': float, 'val_n': float}}
    """
    cache_file = os.path.join(cache_dir, 'atlas_brasil_rdpc.json') if cache_dir else None
    data = None
    if cache_file and os.path.exists(cache_file):
        with open(cache_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

    res = {
        'estado': {'val_i': np.nan, 'val_n': np.nan},
        'brasil': {'val_i': np.nan, 'val_n': np.nan}
    }
    if not data:
        return res

    for row in data:
        ter = str(row.get('TERCODIGO', ''))
        yr = str(row.get('VALDATA', ''))[:4]
        val = row.get('VALVALOR')
        if val is None:
            continue
        val = float(val)

        if ter == str(cod_uf):
            if yr == '2000':
                res['estado']['val_i'] = val
            elif yr == '2010':
                res['estado']['val_n'] = val
        elif ter == '0':
            if yr == '2000':
                res['brasil']['val_i'] = val
            elif yr == '2010':
                res['brasil']['val_n'] = val

    return res

