"""
Module 1: Spatial Input & Text Processing for EVTEA socioeconomic study.
"""
import geopandas as gpd
import pandas as pd
from pathlib import Path
import unicodedata
import warnings
from typing import Union, List, Optional

# Define default base path (parent of this script's directory)
BASE_DIR = Path(__file__).parent.parent
AID_GPKG = BASE_DIR / "AID_1.gpkg"
AII_GPKG = BASE_DIR / "AII_MUN.gpkg"
HIGHWAY_SHP = BASE_DIR / "Eixo - Lote 36 - BR_158_290_RS.shp"
STATES_GPKG = BASE_DIR / "ESTADOS.gpkg"

def normalize_name(name: str) -> str:
    """Remove accents, lowercase, strip for fuzzy matching."""
    if not isinstance(name, str):
        return ""
    # Normalize unicode to separate characters and diacritics
    nfkd = unicodedata.normalize('NFKD', name)
    # Remove diacritics and return to lower case
    clean_name = "".join([c for c in nfkd if not unicodedata.combining(c)])
    return clean_name.strip().lower()

def _clean_and_validate(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Validate geometries, ensure EPSG:4674, clean names and extract IBGE code."""
    # Ensure EPSG:4674
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4674")
    elif gdf.crs != "EPSG:4674":
        gdf = gdf.to_crs("EPSG:4674")
        
    # Fix invalid geometries
    invalid_geoms = ~gdf.is_valid
    if invalid_geoms.any():
        gdf.loc[invalid_geoms, 'geometry'] = gdf.loc[invalid_geoms, 'geometry'].buffer(0)
        
    # Clean names
    if 'nome' in gdf.columns:
        gdf['nome_clean'] = gdf['nome'].apply(normalize_name)
        
    # Extract 7-digit IBGE code
    if 'geocodigo' in gdf.columns:
        gdf['cod_ibge'] = gdf['geocodigo'].astype(str).str.strip().str[:7]
        
    return gdf

def load_aid(gpkg_path: Union[str, Path] = AID_GPKG) -> gpd.GeoDataFrame:
    """Load the AID from the 'aid_municipios' layer of AID_1.gpkg."""
    path = Path(gpkg_path)
    if not path.exists():
        warnings.warn(f"AID file not found: {path}")
        return gpd.GeoDataFrame()
        
    gdf = gpd.read_file(path, layer='aid_municipios')
    return _clean_and_validate(gdf)

def load_aii(gpkg_path: Union[str, Path] = AII_GPKG) -> gpd.GeoDataFrame:
    """Load the AII from AII_MUN.gpkg."""
    path = Path(gpkg_path)
    if not path.exists():
        warnings.warn(f"AII file not found: {path}")
        return gpd.GeoDataFrame()
        
    gdf = gpd.read_file(path)
    return _clean_and_validate(gdf)

def load_highway_axis(shp_path: Union[str, Path] = HIGHWAY_SHP) -> gpd.GeoDataFrame:
    """Load the highway shapefile, reproject to EPSG:4674 if needed."""
    path = Path(shp_path)
    if not path.exists():
        warnings.warn(f"Highway file not found: {path}")
        return gpd.GeoDataFrame()
        
    gdf = gpd.read_file(path)
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4674")
    elif gdf.crs != "EPSG:4674":
        gdf = gdf.to_crs("EPSG:4674")
    return gdf

def load_states(gpkg_path: Union[str, Path] = STATES_GPKG) -> gpd.GeoDataFrame:
    """Load ESTADOS.gpkg."""
    path = Path(gpkg_path)
    if not path.exists():
        warnings.warn(f"States file not found: {path}")
        return gpd.GeoDataFrame()
        
    gdf = gpd.read_file(path)
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4674")
    elif gdf.crs != "EPSG:4674":
        gdf = gdf.to_crs("EPSG:4674")
    return gdf

def match_municipalities_by_name(names: List[str], reference_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Match a list of municipality names against a reference GeoDataFrame."""
    if reference_gdf.empty:
        return reference_gdf
        
    if 'nome_clean' not in reference_gdf.columns:
        if 'nome' in reference_gdf.columns:
            reference_gdf['nome_clean'] = reference_gdf['nome'].apply(normalize_name)
        else:
            raise ValueError("Reference GeoDataFrame must have a 'nome' column.")
            
    clean_names = [normalize_name(n) for n in names]
    return reference_gdf[reference_gdf['nome_clean'].isin(clean_names)].copy()

def get_aid_municipalities(gpkg_path: Optional[Union[str, Path]] = None, uf_default: str = 'RS') -> pd.DataFrame:
    """Loads AID and returns a clean DataFrame with columns: [cod_ibge, nome_municipio, uf]."""
    if gpkg_path:
        path = Path(gpkg_path)
        if path.exists():
            gdf = gpd.read_file(path)
            cod_col = 'codarea' if 'codarea' in gdf.columns else ('geocodigo' if 'geocodigo' in gdf.columns else 'cod_ibge')
            nome_col = 'nome_municipio' if 'nome_municipio' in gdf.columns else 'nome'
            return pd.DataFrame({
                'cod_ibge': gdf[cod_col].astype(str).str.strip().str[:7],
                'nome_municipio': gdf[nome_col].astype(str),
                'uf': uf_default
            })

    gdf = load_aid()
    if gdf.empty:
        aid_list = [
            ("4300406", "Alegrete"), ("4301875", "Barra do Quaraí"),
            ("4302808", "Caçapava do Sul"), ("4302907", "Cacequi"),
            ("4303004", "Cachoeira do Sul"), ("4306908", "Encruzilhada do Sul"),
            ("4313953", "Pantano Grande"), ("4315305", "Quaraí"),
            ("4315701", "Rio Pardo"), ("4316402", "Rosário do Sul"),
            ("4316972", "Santa Margarida do Sul"), ("4316907", "Santa Maria"),
            ("4317103", "Sant'ana do Livramento"), ("4318309", "São Gabriel"),
            ("4319604", "São Sepé"), ("4322400", "Uruguaiana"),
            ("4323457", "Vila Nova do Sul")
        ]
        return pd.DataFrame({
            'cod_ibge': [x[0] for x in aid_list],
            'nome_municipio': [x[1] for x in aid_list],
            'uf': 'RS'
        })
        
    df = pd.DataFrame(gdf.drop(columns='geometry', errors='ignore'))
    df = df[['cod_ibge', 'nome']].copy()
    df.rename(columns={'nome': 'nome_municipio'}, inplace=True)
    df['uf'] = uf_default
    return df

def get_aii_municipalities(gpkg_path: Optional[Union[str, Path]] = None, uf_default: str = 'RS') -> pd.DataFrame:
    """Loads AII and returns a clean DataFrame with columns: [cod_ibge, nome_municipio, uf]."""
    if gpkg_path:
        path = Path(gpkg_path)
        if path.exists():
            gdf = gpd.read_file(path)
            cod_col = 'codarea' if 'codarea' in gdf.columns else ('geocodigo' if 'geocodigo' in gdf.columns else 'cod_ibge')
            nome_col = 'nome_municipio' if 'nome_municipio' in gdf.columns else 'nome'
            return pd.DataFrame({
                'cod_ibge': gdf[cod_col].astype(str).str.strip().str[:7],
                'nome_municipio': gdf[nome_col].astype(str),
                'uf': uf_default
            })

    gdf = load_aii()
    if gdf.empty:
        return pd.DataFrame(columns=['cod_ibge', 'nome_municipio', 'uf'])
        
    df = pd.DataFrame(gdf.drop(columns='geometry', errors='ignore'))
    df = df[['cod_ibge', 'nome']].copy()
    df.rename(columns={'nome': 'nome_municipio'}, inplace=True)
    df['uf'] = uf_default
    return df

def get_all_study_municipalities(aid_gpkg: Optional[Union[str, Path]] = None, aii_gpkg: Optional[Union[str, Path]] = None, uf_default: str = 'RS') -> pd.DataFrame:
    """Union of AID + AII with a column 'area_influencia' = 'AID' or 'AII'."""
    df_aid = get_aid_municipalities(aid_gpkg, uf_default=uf_default)
    if not df_aid.empty:
        df_aid['area_influencia'] = 'AID'
        
    df_aii = get_aii_municipalities(aii_gpkg, uf_default=uf_default)
    if not df_aii.empty:
        df_aii['area_influencia'] = 'AII'
        
    if df_aid.empty and df_aii.empty:
        return pd.DataFrame(columns=['cod_ibge', 'nome_municipio', 'uf', 'area_influencia'])
        
    df_all = pd.concat([df_aid, df_aii], ignore_index=True)
    df_all = df_all.drop_duplicates(subset=['cod_ibge'], keep='first').reset_index(drop=True)
    return df_all
