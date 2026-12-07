# -*- coding: utf-8 -*-
"""
Módulo 4 — Mineração Bibliográfica e Prospecção Econômica
=========================================================

Responsável por mapear documentos em repositórios abertos e portais
governamentais (IPEA, EPL / Infra S.A., ANTT, DNIT, Secretarias Estaduais)
que contenham projeções de carga, polos geradores de viagens (PGV),
terminais intermodais e investimentos futuros capazes de impactar o
tráfego da rodovia em estudo.

Referência: Item 3.1.1.2.2 do Anexo Metodológico DNIT — Análise Logística
e Outros Modais.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus

import pandas as pd
import requests

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

PORTAIS_GOVERNAMENTAIS: dict[str, str] = {
    "IPEA - Repositório do Conhecimento": (
        "https://repositorio.ipea.gov.br/discover?query={query}"
    ),
    "EPL / Infra S.A. - Publicações": (
        "https://www.epl.gov.br/?s={query}"
    ),
    "ANTT - Estudos e Pesquisas": (
        "https://www.gov.br/antt/pt-br?SearchableText={query}"
    ),
    "DNIT - Publicações": (
        "https://www.gov.br/dnit/pt-br?SearchableText={query}"
    ),
    "MTPA / Ministério dos Transportes": (
        "https://www.gov.br/transportes/pt-br?SearchableText={query}"
    ),
    "SEPLAG RS": (
        "https://planejamento.rs.gov.br/?s={query}"
    ),
    "SEPLAN RS / Atlas Socioeconômico": (
        "https://atlassocioeconomico.rs.gov.br/?s={query}"
    ),
}

QUERY_TEMPLATES: list[str] = [
    '"{rodovia}" AND ("projeção de carga" OR "volume transportado")',
    '"{regiao}" AND ("polo gerador" OR "complexo industrial" OR "safra")',
    '"{rodovia}" AND ("terminal intermodal" OR "centro logístico" OR "CIL")',
    '"{regiao}" AND ("ferrovia" OR "hidrovia" OR "porto" OR "aeroporto")',
    '"{rodovia}" AND ("investimento" OR "concessão" OR "PPP")',
    '"{regiao}" AND ("fluxo de carga" OR "balança comercial" OR "exportação")',
]

# Classificação SNV de vias
SNV_STATUS = {
    "PLA": "Planejada",
    "IMP": "Implantada",
    "PAV": "Pavimentada",
}

SNV_JURISDICAO = {
    "FED": "Federal",
    "ES": "Estadual",
}


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class DocumentoReferencia:
    """Registro de um documento/estudo prospectado."""
    titulo: str
    fonte: str
    url: str
    tipo: str  # relatório, plano, estudo, nota técnica
    ano: Optional[int] = None
    resumo: Optional[str] = None
    relevancia: str = "média"  # alta, média, baixa
    tags: list[str] = field(default_factory=list)


@dataclass
class InfraestruturaLogistica:
    """Registro de infraestrutura logística mapeada."""
    nome: str
    tipo: str  # ferrovia, hidrovia, dutovia, porto, aeroporto, terminal
    localizacao: str
    status: str  # PLA, IMP, PAV
    jurisdicao: str  # FED, ES
    operador: Optional[str] = None
    capacidade: Optional[str] = None
    observacoes: Optional[str] = None


@dataclass
class PoloGeradorViagens:
    """Polo Gerador de Viagens (PGV) identificado."""
    nome: str
    municipio: str
    cod_ibge: str
    setor: str  # agropecuária, indústria, comércio, serviços
    descricao: str
    impacto_estimado: str = "não quantificado"


# ---------------------------------------------------------------------------
# Funções de busca
# ---------------------------------------------------------------------------

def _build_search_queries(
    rodovia: str = "BR-158 BR-290",
    regiao: str = "Fronteira Oeste RS Campanha Gaúcha",
    custom_queries: Optional[list[str]] = None,
) -> list[str]:
    """Gera lista de queries de busca a partir dos templates."""
    queries = []
    for template in QUERY_TEMPLATES:
        q = template.format(rodovia=rodovia, regiao=regiao)
        queries.append(q)

    if custom_queries:
        queries.extend(custom_queries)

    return queries


def search_portal(
    portal_name: str,
    url_template: str,
    query: str,
    session: Optional[requests.Session] = None,
    timeout: int = 15,
) -> Optional[str]:
    """
    Realiza busca em um portal governamental.

    Retorna o conteúdo HTML da página de resultados ou None em caso de falha.
    Não faz scraping profundo — apenas verifica se a busca retorna resultados.
    """
    sess = session or requests.Session()
    url = url_template.format(query=quote_plus(query))

    try:
        resp = sess.get(url, timeout=timeout, headers={
            "User-Agent": "EVTEA-Socioeconomia/1.0 (DNIT; estudo acadêmico)"
        })
        resp.raise_for_status()
        return resp.text
    except requests.RequestException as e:
        logger.warning("Falha ao buscar em %s: %s", portal_name, e)
        return None


def prospectar_documentos(
    rodovia: str = "BR-158 BR-290",
    regiao: str = "Fronteira Oeste RS Campanha Gaúcha",
    custom_queries: Optional[list[str]] = None,
    rate_limit: float = 1.0,
) -> pd.DataFrame:
    """
    Executa buscas automatizadas em portais governamentais.

    Retorna DataFrame com as URLs de busca geradas e status de acesso.
    O analista deve revisar manualmente os resultados para identificar
    documentos relevantes.

    Parameters
    ----------
    rodovia : str
        Nome/código da rodovia para as queries.
    regiao : str
        Nome da região geográfica para as queries.
    custom_queries : list[str], optional
        Queries adicionais customizadas.
    rate_limit : float
        Segundos entre requisições (respeito a rate limiting).

    Returns
    -------
    pd.DataFrame
        Colunas: portal, query, url, status (acessível/erro), timestamp
    """
    queries = _build_search_queries(rodovia, regiao, custom_queries)
    session = requests.Session()
    resultados = []

    for portal_name, url_template in PORTAIS_GOVERNAMENTAIS.items():
        for query in queries:
            url = url_template.format(query=quote_plus(query))
            status = "não verificado"

            try:
                resp = session.head(url, timeout=10, headers={
                    "User-Agent": "EVTEA-Socioeconomia/1.0"
                })
                status = "acessível" if resp.status_code == 200 else f"HTTP {resp.status_code}"
            except requests.RequestException as e:
                status = f"erro: {str(e)[:80]}"

            resultados.append({
                "portal": portal_name,
                "query": query,
                "url": url,
                "status": status,
                "timestamp": pd.Timestamp.now().isoformat(),
            })

            logger.info("[%s] Query: %s → %s", portal_name, query[:60], status)
            time.sleep(rate_limit)

    return pd.DataFrame(resultados)


# ---------------------------------------------------------------------------
# Registro de infraestrutura e PGVs
# ---------------------------------------------------------------------------

def registrar_infraestrutura_logistica(lote: str = "RS") -> pd.DataFrame:
    """
    Retorna DataFrame pré-carregado com a infraestrutura logística
    conhecida na área de influência conforme o lote de estudo (Item 3.1.1.2.2).
    """
    if lote.upper() in ["PA", "BR-222/PA", "BR222"]:
        infra = [
            InfraestruturaLogistica(
                nome="Estrada de Ferro Carajás (EFC)",
                tipo="ferrovia",
                localizacao="Cruza a BR-222 em Marabá/PA até Porto do Itaqui (São Luís/MA)",
                status="IMP",
                jurisdicao="FED",
                operador="Vale S.A. / ANTT",
                capacidade="Minério de ferro, grãos e passageiros (> 120 Mt/ano)",
                observacoes="Principal corredor ferroviário de escoamento mineral e agrícola do leste amazônico"
            ),
            InfraestruturaLogistica(
                nome="Hidrovia Tocantins-Araguaia / Porto de Marabá",
                tipo="hidrovia",
                localizacao="Rio Tocantins / Rio Itacaiúnas, Marabá/PA",
                status="IMP",
                jurisdicao="FED",
                operador="Governo Federal / Portos do Pará",
                capacidade="Navegação de comboios de barcaças para grãos",
                observacoes="Intermodalidade rodo-hidroviária na confluência dos rios Tocantins e Itacaiúnas"
            ),
            InfraestruturaLogistica(
                nome="Terminal Intermodal e Porto Seco de Marabá (CIL)",
                tipo="terminal",
                localizacao="Marabá, PA",
                status="PLA",
                jurisdicao="FED",
                operador="Concessão / Consórcio Logístico",
                capacidade="Pátio de transbordo rodo-ferroviário e conteinerizado",
                observacoes="Centro de Integração Logística planejado no entroncamento BR-222 / BR-155 / EFC"
            ),
            InfraestruturaLogistica(
                nome="Aeroporto de Marabá - João Correa da Rocha (MAB/SBMA)",
                tipo="aeroporto",
                localizacao="Marabá, PA",
                status="PAV",
                jurisdicao="FED",
                operador="Aena Brasil",
                capacidade="Pista 2.000m, voos comerciais regulares a jato",
                observacoes="Polo de ligação regional para o Sudeste Paraense"
            ),
            InfraestruturaLogistica(
                nome="Complexo Portuário de Vila do Conde / Barcarena",
                tipo="porto",
                localizacao="Barcarena, PA (destinatário de cargas da BR-222)",
                status="IMP",
                jurisdicao="FED",
                operador="CDP - Companhia Docas do Pará",
                capacidade="Granéis sólidos agrícolas, fertilizantes e minerais",
                observacoes="Polo exportador de saída do Arco Norte"
            ),
        ]
    elif lote.upper() in ["MG", "BR-259/367/MG", "BR259_367"]:
        infra = [
            InfraestruturaLogistica(
                nome="Ferrovia de Integração Oeste-Leste (FIOL) / Corredores FFI",
                tipo="ferrovia",
                localizacao="Interconexão planejada no centro-norte mineiro",
                status="PLA",
                jurisdicao="FED",
                operador="Infra S.A. / ANTT",
                capacidade="Cargas gerais e granéis minerais/agrícolas",
                observacoes="Corredor estratégico de transporte de carga transcontinental"
            ),
            InfraestruturaLogistica(
                nome="Terminal Rodoferroviário e Polo Logístico de Curvelo",
                tipo="terminal",
                localizacao="Curvelo, MG (Entroncamento BR-259 / BR-135 / Linha Centro FCA)",
                status="IMP",
                jurisdicao="FED",
                operador="VLI Multimodal S.A.",
                capacidade="Transbordo de grãos, calcário e produtos siderúrgicos",
                observacoes="Hub logístico central de integração rodoviária e ferroviária em Minas Gerais"
            ),
            InfraestruturaLogistica(
                nome="Aeroporto Regional de Diamantina - Juscelino Kubitschek (DTI/SNDT)",
                tipo="aeroporto",
                localizacao="Diamantina, MG",
                status="PAV",
                jurisdicao="ES",
                operador="Município de Diamantina / Estado de MG",
                capacidade="Pista 1.450m, aviação executiva e regional",
                observacoes="Atendimento ao turismo histórico e suporte logístico do Vale do Jequitinhonha"
            ),
            InfraestruturaLogistica(
                nome="Pátio Logístico e Aduaneiro do Vale do Lítio (CIL Araçuaí)",
                tipo="terminal",
                localizacao="Araçuaí / Itinga, MG",
                status="IMP",
                jurisdicao="ES",
                operador="Iniciativa privada / Mineradoras",
                capacidade="Escoamento de concentrado de lítio espodumênio (Greentech)",
                observacoes="Estrutura de consolidação rodoviária com destino a portos exportadores (Vitória/ES e Santos/SP)"
            ),
        ]
    else:
        infra = [
            InfraestruturaLogistica(
                nome="Ferrovia Sul - Tramo Cacequi–Uruguaiana",
                tipo="ferrovia",
                localizacao="Cacequi a Uruguaiana, RS",
                status="IMP",
                jurisdicao="FED",
                operador="Rumo Logística S.A.",
                capacidade="Carga geral, grãos, celulose",
                observacoes="Linha férrea paralela à BR-290"
            ),
            InfraestruturaLogistica(
                nome="Porto Seco de Uruguaiana",
                tipo="terminal",
                localizacao="Uruguaiana, RS",
                status="IMP",
                jurisdicao="FED",
                operador="Multilog S.A. / Receita Federal",
                capacidade="Terminal aduaneiro de fronteira",
                observacoes="Principal ponto de fronteira com Argentina (Paso de los Libres)"
            ),
        ]

    records = []
    for i in infra:
        records.append({
            "nome": i.nome,
            "tipo": i.tipo,
            "localizacao": i.localizacao,
            "status_snv": i.status,
            "status_descricao": SNV_STATUS.get(i.status, i.status),
            "jurisdicao": i.jurisdicao,
            "jurisdicao_descricao": SNV_JURISDICAO.get(i.jurisdicao, i.jurisdicao),
            "operador": i.operador,
            "capacidade": i.capacidade,
            "observacoes": i.observacoes,
        })

    return pd.DataFrame(records)


def registrar_pgv_conhecidos(lote: str = "RS") -> pd.DataFrame:
    """
    Retorna DataFrame com os Polos Geradores de Viagens (PGV) conhecidos
    conforme o lote de estudo.
    """
    if lote.upper() in ["PA", "BR-222/PA", "BR222"]:
        pgvs = [
            PoloGeradorViagens(
                nome="Polo Industrial Metal-Mecânico e Siderúrgico de Marabá",
                municipio="Marabá",
                cod_ibge="1504208",
                setor="indústria",
                descricao="Siderúrgicas de ferro-gusa (SINOBRAS), fundição e beneficiamento mineral. "
                          "Geração maciça de tráfego de carretas tritrem e caminhões pesados de carvão vegetal, sucata e aço.",
                impacto_estimado="alto fluxo diário de caminhões pesados",
            ),
            PoloGeradorViagens(
                nome="Polo Pecuário e Agroindustrial de Bom Jesus do Tocantins e Rondon do Pará",
                municipio="Rondon do Pará",
                cod_ibge="1506187",
                setor="agropecuária",
                descricao="Bovinocultura de corte extensiva e confinamento, abate e frigoríficos regionais. "
                          "Cargas vivas, carne frigorificada e subprodutos de couro/sebo.",
                impacto_estimado="tráfego contínuo de caminhões boiadeiros e carretas frigoríficas",
            ),
            PoloGeradorViagens(
                nome="Polo de Soja e Grãos de Dom Eliseu (Eixo Belém-Brasília / BR-222)",
                municipio="Dom Eliseu",
                cod_ibge="1502939",
                setor="agropecuária",
                descricao="Entroncamento estratégico entre a BR-010 e a BR-222. Armazenagem e escoamento "
                          "de grãos (soja e milho) em direção aos portos de Barcarena e Itaqui.",
                impacto_estimado="pico acentuado de caminhões graneleiros na safra (fev-jun)",
            ),
            PoloGeradorViagens(
                nome="Polo Comercial e Atacadista Regional de Marabá",
                municipio="Marabá",
                cod_ibge="1504208",
                setor="comércio",
                descricao="Principal centro de distribuição e atacado de alimentos, insumos e bens de consumo "
                          "para mais de 15 municípios do sudeste paraense e norte de Tocantins.",
                impacto_estimado="geração de tráfego de distribuição de veículos leves e semipesados",
            ),
        ]
    elif lote.upper() in ["MG", "BR-259/367/MG", "BR259_367"]:
        pgvs = [
            PoloGeradorViagens(
                nome="Projeto Grota do Cirilo - Vale do Lítio (Sigma Lithium)",
                municipio="Araçuaí",
                cod_ibge="3103405",
                setor="indústria/mineração",
                descricao="Maior mina e usina de lítio grau bateria verde da América Latina. "
                          "Escoamento contínuo de concentrado de espodumênio por carretas rodoviárias em direção a portos do Sudeste.",
                impacto_estimado="tráfego pesado intensivo de caminhões bi-trem na BR-367",
            ),
            PoloGeradorViagens(
                nome="Polo de Silvicultura e Carvão Vegetal do Jequitinhonha (Aperam / Gerdau)",
                municipio="Turmalina",
                cod_ibge="3169703",
                setor="agropecuária/indústria",
                descricao="Grandes maciços de eucalipto florestal plantado para produção de carvão vegetal renovável "
                          "destinado às usinas siderúrgicas de Minas Gerais (Vale do Aço e RMBH).",
                impacto_estimado="grande circulação de caminhões bitrem florestais (toras e carvão)",
            ),
            PoloGeradorViagens(
                nome="Polo Universitário, Histórico e Turístico de Diamantina",
                municipio="Diamantina",
                cod_ibge="3121605",
                setor="serviços",
                descricao="Patrimônio Mundial da UNESCO, campus central da UFVJM e centro de serviços "
                          "do Alto Jequitinhonha. Geração contínua de viagens de passageiros, ônibus e turismo.",
                impacto_estimado="geração de tráfego de veículos de passeio e ônibus rodoviários",
            ),
            PoloGeradorViagens(
                nome="Hub Rodoviário e Comercial Central de Curvelo",
                municipio="Curvelo",
                cod_ibge="3120904",
                setor="comércio/serviços",
                descricao="Ponto focal de conexão entre a BR-259, BR-135 e BR-040, com postos de abastecimento, "
                          "concessionárias de caminhões, pátios de triagem e serviços para transportadores.",
                impacto_estimado="elevado tráfego de passagem e parada técnica de carga rodoviária",
            ),
        ]
    else:
        pgvs = [
            PoloGeradorViagens(
                nome="Complexo Agroindustrial de Uruguaiana",
                municipio="Uruguaiana",
                cod_ibge="4322400",
                setor="agropecuária",
                descricao="Produção extensiva de arroz irrigado e pecuária bovina.",
            )
        ]

    records = []
    for p in pgvs:
        records.append({
            "nome": p.nome,
            "municipio": p.municipio,
            "cod_ibge": p.cod_ibge,
            "setor": p.setor,
            "descricao": p.descricao,
            "impacto_estimado": p.impacto_estimado,
        })

    return pd.DataFrame(records)


# ---------------------------------------------------------------------------
# Classificação de vias pelo SNV
# ---------------------------------------------------------------------------

def classificar_vias_snv(
    vias: list[dict],
) -> pd.DataFrame:
    """
    Classifica uma lista de vias conforme o Sistema Nacional de Viação (SNV).

    Parameters
    ----------
    vias : list[dict]
        Lista de dicionários com chaves: nome, tipo (rodoviária, ferroviária,
        hidroviária), status (PLA/IMP/PAV), jurisdicao (FED/ES), extensao_km

    Returns
    -------
    pd.DataFrame
        DataFrame formatado com classificação SNV.
    """
    df = pd.DataFrame(vias)

    if "status" in df.columns:
        df["status_descricao"] = df["status"].map(SNV_STATUS).fillna("Desconhecido")
    if "jurisdicao" in df.columns:
        df["jurisdicao_descricao"] = df["jurisdicao"].map(SNV_JURISDICAO).fillna("Desconhecida")

    return df


# ---------------------------------------------------------------------------
# Síntese de investimentos futuros
# ---------------------------------------------------------------------------

def gerar_sintese_investimentos(
    documentos: list[DocumentoReferencia],
    infra_df: Optional[pd.DataFrame] = None,
    pgv_df: Optional[pd.DataFrame] = None,
) -> str:
    """
    Gera texto de síntese sobre investimentos futuros, terminais planejados
    e novos polos de carga capazes de provocar desvio ou geração de tráfego.

    Parameters
    ----------
    documentos : list[DocumentoReferencia]
        Documentos prospectados com relevância alta.
    infra_df : pd.DataFrame, optional
        Infraestrutura logística mapeada.
    pgv_df : pd.DataFrame, optional
        Polos geradores de viagens identificados.

    Returns
    -------
    str
        Texto descritivo para inclusão no relatório EVTEA.
    """
    partes = []

    partes.append("## Síntese de Investimentos e Projeções Logísticas\n")

    # Documentos de alta relevância
    docs_alta = [d for d in documentos if d.relevancia == "alta"]
    if docs_alta:
        partes.append("### Documentos de Referência Identificados\n")
        for doc in docs_alta:
            partes.append(
                f"- **{doc.titulo}** ({doc.fonte}, {doc.ano or 'S/D'}): "
                f"{doc.resumo or 'Sem resumo disponível.'}"
            )
        partes.append("")

    # Infraestrutura
    if infra_df is not None and not infra_df.empty:
        planejadas = infra_df[infra_df["status_snv"] == "PLA"]
        if not planejadas.empty:
            partes.append("### Infraestruturas Planejadas\n")
            for _, row in planejadas.iterrows():
                partes.append(
                    f"- **{row['nome']}** ({row['tipo']}): "
                    f"{row.get('observacoes', 'sem detalhes')}"
                )
            partes.append("")

    # PGVs
    if pgv_df is not None and not pgv_df.empty:
        partes.append("### Polos Geradores de Viagens (PGV)\n")
        for _, row in pgv_df.iterrows():
            partes.append(
                f"- **{row['nome']}** ({row['municipio']}): "
                f"{row['descricao']} "
                f"Impacto: {row.get('impacto_estimado', 'não quantificado')}."
            )
        partes.append("")

    return "\n".join(partes)


# ---------------------------------------------------------------------------
# Função principal do módulo
# ---------------------------------------------------------------------------

def executar_prospeccao(
    rodovia: str = "BR-158 BR-290",
    regiao: str = "Fronteira Oeste RS Campanha Gaúcha",
    output_dir: Optional[Path] = None,
    buscar_online: bool = False,
    lote: str = "RS",
) -> dict[str, pd.DataFrame | str]:
    """
    Executa o pipeline completo de prospecção econômica e logística.

    Parameters
    ----------
    rodovia : str
        Identificação da rodovia.
    regiao : str
        Identificação da região geográfica.
    output_dir : Path, optional
        Diretório para salvar resultados em CSV/Excel.
    buscar_online : bool
        Se True, executa buscas automatizadas nos portais (requer internet).

    Returns
    -------
    dict
        Dicionário com:
        - 'infraestrutura': DataFrame de infraestrutura logística
        - 'pgv': DataFrame de polos geradores de viagens
        - 'buscas': DataFrame de resultados de buscas (se buscar_online=True)
        - 'sintese': Texto de síntese para o relatório
    """
    logger.info("Iniciando prospecção econômica e logística para %s", rodovia)

    # Infraestrutura logística mapeada
    infra_df = registrar_infraestrutura_logistica(lote=lote)
    logger.info("Infraestrutura logística: %d registros", len(infra_df))

    # PGVs
    pgv_df = registrar_pgv_conhecidos(lote=lote)
    logger.info("PGVs identificados: %d registros", len(pgv_df))

    # Buscas online (opcional)
    buscas_df = pd.DataFrame()
    if buscar_online:
        buscas_df = prospectar_documentos(
            rodovia=rodovia,
            regiao=regiao,
        )
        logger.info("Buscas realizadas: %d URLs verificadas", len(buscas_df))

    # Síntese textual
    sintese = gerar_sintese_investimentos(
        documentos=[],  # Preencher manualmente após revisão
        infra_df=infra_df,
        pgv_df=pgv_df,
    )

    # Exportar se diretório fornecido
    if output_dir:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        infra_df.to_csv(output_dir / "infraestrutura_logistica.csv", index=False, encoding="utf-8-sig")
        pgv_df.to_csv(output_dir / "pgv_polos_geradores.csv", index=False, encoding="utf-8-sig")

        if not buscas_df.empty:
            buscas_df.to_csv(output_dir / "prospeccao_buscas.csv", index=False, encoding="utf-8-sig")

        (output_dir / "sintese_investimentos.md").write_text(sintese, encoding="utf-8")

        logger.info("Resultados exportados para %s", output_dir)

    return {
        "infraestrutura": infra_df,
        "pgv": pgv_df,
        "buscas": buscas_df,
        "sintese": sintese,
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    resultado = executar_prospeccao(buscar_online=False)
    print(resultado["sintese"])
    print("\n--- Infraestrutura Logística ---")
    print(resultado["infraestrutura"][["nome", "tipo", "status_snv", "jurisdicao"]].to_string(index=False))
    print("\n--- Polos Geradores de Viagens ---")
    print(resultado["pgv"][["nome", "municipio", "setor"]].to_string(index=False))
