# -*- coding: utf-8 -*-
"""
Módulo 5 — Exportação e Geração de Relatórios
==============================================

Exportação automatizada para Excel (.xlsx) e CSV dos Quadros 3 ao 27,
espelhando fielmente os cabeçalhos, títulos e fontes previstos no manual
de metodologia EVTEA do DNIT.

Referência: Quadros 3 a 27 do Anexo Relatório de Metodologia —
Concepção do Estudo (DNIT, 13024169).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import pandas as pd

try:
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Metadados dos Quadros (títulos e fontes oficiais)
# ---------------------------------------------------------------------------

QUADROS_METADATA: dict[int, dict[str, str]] = {
    3: {
        "titulo": "Quadro 3 — População da AID e taxa composta de crescimento anual",
        "fonte": "Fonte: IBGE — Censos Demográficos e Estimativas Populacionais.",
    },
    4: {
        "titulo": "Quadro 4 — Levantamento da densidade demográfica dos municípios da AID",
        "fonte": "Fonte: IBGE — Censos Demográficos.",
    },
    5: {
        "titulo": "Quadro 5 — PIB da AID e a taxa de crescimento",
        "fonte": "Fonte: IBGE — Produto Interno Bruto dos Municípios.",
    },
    6: {
        "titulo": "Quadro 6 — Comparativo Produto Interno Bruto entre a AID e os estados",
        "fonte": "Fonte: IBGE — Produto Interno Bruto dos Municípios e Contas Regionais.",
    },
    7: {
        "titulo": "Quadro 7 — Valor Adicionado Bruto da Agropecuária dos municípios da AID",
        "fonte": "Fonte: IBGE — Produto Interno Bruto dos Municípios.",
    },
    8: {
        "titulo": "Quadro 8 — Valor Adicionado Bruto da Indústria dos municípios da AID",
        "fonte": "Fonte: IBGE — Produto Interno Bruto dos Municípios.",
    },
    9: {
        "titulo": "Quadro 9 — Valor Adicionado Bruto dos Serviços dos municípios da AID",
        "fonte": "Fonte: IBGE — Produto Interno Bruto dos Municípios.",
    },
    10: {
        "titulo": "Quadro 10 — Valor Adicionado Bruto da Administração Pública dos municípios da AID",
        "fonte": "Fonte: IBGE — Produto Interno Bruto dos Municípios.",
    },
    11: {
        "titulo": "Quadro 11 — Comparativo VAB Agropecuária entre a AID e o estado",
        "fonte": "Fonte: IBGE — Produto Interno Bruto dos Municípios e Contas Regionais.",
    },
    12: {
        "titulo": "Quadro 12 — Comparativo VAB Indústria entre a AID e o estado",
        "fonte": "Fonte: IBGE — Produto Interno Bruto dos Municípios e Contas Regionais.",
    },
    13: {
        "titulo": "Quadro 13 — Comparativo VAB Serviços entre a AID e o estado",
        "fonte": "Fonte: IBGE — Produto Interno Bruto dos Municípios e Contas Regionais.",
    },
    14: {
        "titulo": "Quadro 14 — Comparativo VAB Administração Pública entre a AID e o estado",
        "fonte": "Fonte: IBGE — Produto Interno Bruto dos Municípios e Contas Regionais.",
    },
    15: {
        "titulo": "Quadro 15 — Renda per capita da AID",
        "fonte": "Fonte: PNUD / Atlas Brasil.",
    },
    16: {
        "titulo": "Quadro 16 — Comparativo da renda per capita entre o estado, o Brasil e a AID",
        "fonte": "Fonte: PNUD / Atlas Brasil.",
    },
    17: {
        "titulo": "Quadro 17 — Índice de Desenvolvimento Humano Municipal da AID",
        "fonte": "Fonte: PNUD / Atlas Brasil.",
    },
    18: {
        "titulo": "Quadro 18 — IDHM do estado, do Brasil e da AID",
        "fonte": "Fonte: PNUD / Atlas Brasil.",
    },
    19: {
        "titulo": "Quadro 19 — Frota agregada da AID",
        "fonte": "Fonte: SENATRAN / Ministério dos Transportes.",
    },
    20: {
        "titulo": "Quadro 20 — Frota em nível municipal da AID",
        "fonte": "Fonte: SENATRAN / Ministério dos Transportes.",
    },
    21: {
        "titulo": "Quadro 21 — Taxas de crescimento da Frota da AID",
        "fonte": "Fonte: SENATRAN / Ministério dos Transportes.",
    },
    22: {
        "titulo": "Quadro 22 — Produção Agrícola da AID",
        "fonte": "Fonte: IBGE — Pesquisa Agrícola Municipal (PAM).",
    },
    23: {
        "titulo": "Quadro 23 — Produtos Agrícolas da AID",
        "fonte": "Fonte: IBGE — Pesquisa Agrícola Municipal (PAM).",
    },
    24: {
        "titulo": "Quadro 24 — Balança comercial da AID (jan. a dez.)",
        "fonte": "Fonte: MDIC / Comex Stat.",
    },
    25: {
        "titulo": "Quadro 25 — Balança comercial Estadual",
        "fonte": "Fonte: MDIC / Comex Stat.",
    },
    26: {
        "titulo": "Quadro 26 — População de todos os municípios da AII",
        "fonte": "Fonte: IBGE — Censos Demográficos e Estimativas Populacionais.",
    },
    27: {
        "titulo": "Quadro 27 — Produtos que trafegam na Área de Estudo",
        "fonte": "Fonte: PNT / DNIT. Nota: Caminhões vazios foram expurgados da análise.",
    },
}


# ---------------------------------------------------------------------------
# Formatação Excel
# ---------------------------------------------------------------------------

# Estilos EVTEA padrão
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="2F5496", end_color="2F5496", fill_type="solid") if HAS_OPENPYXL else None
TITLE_FONT = Font(name="Calibri", size=12, bold=True, color="2F5496") if HAS_OPENPYXL else None
SOURCE_FONT = Font(name="Calibri", size=9, italic=True, color="666666") if HAS_OPENPYXL else None
DATA_FONT = Font(name="Calibri", size=10) if HAS_OPENPYXL else None
TOTAL_FONT = Font(name="Calibri", size=10, bold=True) if HAS_OPENPYXL else None
TOTAL_FILL = PatternFill(start_color="D6E4F0", end_color="D6E4F0", fill_type="solid") if HAS_OPENPYXL else None
THIN_BORDER = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
) if HAS_OPENPYXL else None


def _apply_excel_formatting(ws, df: pd.DataFrame, title_row: int = 1) -> None:
    """Aplica formatação EVTEA padrão a uma worksheet do openpyxl."""
    if not HAS_OPENPYXL:
        return

    n_cols = len(df.columns)
    n_rows = len(df) + title_row + 2  # título + cabeçalho + dados + fonte

    # Largura das colunas (auto-ajuste)
    for col_idx in range(1, n_cols + 1):
        col_letter = get_column_letter(col_idx)
        max_len = max(
            len(str(ws.cell(row=r, column=col_idx).value or ""))
            for r in range(title_row, min(n_rows + 1, ws.max_row + 1))
        )
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 35)

    # Formatação do cabeçalho (linha após o título)
    header_row = title_row + 1
    for col_idx in range(1, n_cols + 1):
        cell = ws.cell(row=header_row, column=col_idx)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER

    # Formatação dos dados
    for row_idx in range(header_row + 1, ws.max_row + 1):
        cell_val = str(ws.cell(row=row_idx, column=1).value or "")
        is_total = cell_val.lower().startswith(("total", "média", "media"))

        for col_idx in range(1, n_cols + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.border = THIN_BORDER

            if is_total:
                cell.font = TOTAL_FONT
                cell.fill = TOTAL_FILL
            else:
                cell.font = DATA_FONT

            # Alinhamento numérico à direita
            if col_idx > 2:
                cell.alignment = Alignment(horizontal="right")
            else:
                cell.alignment = Alignment(horizontal="left")


def export_quadro_to_sheet(
    writer: pd.ExcelWriter,
    quadro_num: int,
    df: pd.DataFrame,
    sheet_name: Optional[str] = None,
) -> None:
    """
    Exporta um Quadro (DataFrame) para uma aba do Excel com formatação
    padronizada EVTEA.

    Parameters
    ----------
    writer : pd.ExcelWriter
        Writer do Excel (com engine openpyxl).
    quadro_num : int
        Número do quadro (3 a 27).
    df : pd.DataFrame
        DataFrame já formatado pelo evtea_engine.
    sheet_name : str, optional
        Nome da aba. Padrão: 'Quadro {quadro_num}'.
    """
    meta = QUADROS_METADATA.get(quadro_num, {
        "titulo": f"Quadro {quadro_num}",
        "fonte": "",
    })

    sname = sheet_name or f"Quadro {quadro_num}"
    # Limitar a 31 chars (limite Excel)
    sname = sname[:31]

    # Escrever título na linha 1
    df.to_excel(writer, sheet_name=sname, startrow=2, index=False)

    if HAS_OPENPYXL:
        ws = writer.sheets[sname]

        # Título mesclado
        n_cols = len(df.columns)
        ws.merge_cells(
            start_row=1, start_column=1,
            end_row=1, end_column=n_cols,
        )
        title_cell = ws.cell(row=1, column=1)
        title_cell.value = meta["titulo"]
        title_cell.font = TITLE_FONT
        title_cell.alignment = Alignment(horizontal="center")

        # Fonte na última linha
        fonte_row = len(df) + 4  # título + cabeçalho + dados + 1
        ws.merge_cells(
            start_row=fonte_row, start_column=1,
            end_row=fonte_row, end_column=n_cols,
        )
        fonte_cell = ws.cell(row=fonte_row, column=1)
        fonte_cell.value = meta["fonte"]
        fonte_cell.font = SOURCE_FONT

        _apply_excel_formatting(ws, df, title_row=1)


# ---------------------------------------------------------------------------
# Exportação em lote
# ---------------------------------------------------------------------------

def export_all_quadros_to_excel(
    quadros: dict[int, pd.DataFrame],
    output_path: str | Path,
    rodovia: str = "BR-158/290/RS — Lote 36",
    extra_sheets: Optional[dict[str, pd.DataFrame]] = None,
) -> Path:
    """
    Exporta todos os Quadros disponíveis para um único arquivo Excel,
    com uma aba por quadro, formatação EVTEA padronizada e uma aba
    de resumo/sumário.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    engine = "openpyxl" if HAS_OPENPYXL else "xlsxwriter"

    with pd.ExcelWriter(output_path, engine=engine) as writer:
        # Aba de sumário
        sumario_data = []
        for q_num in sorted(quadros.keys()):
            meta = QUADROS_METADATA.get(q_num, {"titulo": f"Quadro {q_num}", "fonte": ""})
            sumario_data.append({
                "Quadro": q_num,
                "Título": meta["titulo"],
                "Fonte": meta["fonte"],
                "Registros": len(quadros[q_num]),
                "Aba": f"Quadro {q_num}"[:31],
            })

        df_sumario = pd.DataFrame(sumario_data)
        df_sumario.to_excel(writer, sheet_name="Sumário", index=False, startrow=2)

        if HAS_OPENPYXL:
            ws_sum = writer.sheets["Sumário"]
            ws_sum.merge_cells("A1:E1")
            ws_sum.cell(row=1, column=1).value = (
                f"EVTEA — Levantamento Socioeconômico — {rodovia}"
            )
            ws_sum.cell(row=1, column=1).font = Font(
                name="Calibri", size=14, bold=True, color="2F5496"
            )

        # Abas dos quadros
        for q_num in sorted(quadros.keys()):
            try:
                export_quadro_to_sheet(writer, q_num, quadros[q_num])
                logger.info("Quadro %d exportado (%d linhas)", q_num, len(quadros[q_num]))
            except Exception as e:
                logger.error("Erro ao exportar Quadro %d: %s", q_num, e)

        # Abas extras (ex: AII > 100k)
        if extra_sheets:
            for sname, extra_df in extra_sheets.items():
                sheet_title = sname[:31]
                extra_df.to_excel(writer, sheet_name=sheet_title, index=False)
                logger.info("Aba extra '%s' exportada (%d linhas)", sheet_title, len(extra_df))

    logger.info("Arquivo Excel salvo: %s", output_path)
    return output_path


def export_quadros_to_csv(
    quadros: dict[int, pd.DataFrame],
    output_dir: str | Path,
) -> list[Path]:
    """
    Exporta cada Quadro como um arquivo CSV individual.

    Parameters
    ----------
    quadros : dict[int, pd.DataFrame]
        Dicionário {número_quadro: DataFrame_formatado}.
    output_dir : str | Path
        Diretório de saída.

    Returns
    -------
    list[Path]
        Lista de arquivos CSV gerados.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    csv_files = []
    for q_num in sorted(quadros.keys()):
        fname = output_dir / f"quadro_{q_num:02d}.csv"
        quadros[q_num].to_csv(fname, index=False, encoding="utf-8-sig", sep=";")
        csv_files.append(fname)
        logger.info("CSV salvo: %s", fname)

    return csv_files


# ---------------------------------------------------------------------------
# Geração de relatório Markdown (para inclusão no documento EVTEA)
# ---------------------------------------------------------------------------

def export_quadros_to_markdown(
    quadros: dict[int, pd.DataFrame],
    output_path: str | Path,
    rodovia: str = "BR-158/290/RS — Lote 36",
) -> Path:
    """
    Gera um documento Markdown com todos os Quadros formatados como tabelas.

    Parameters
    ----------
    quadros : dict[int, pd.DataFrame]
        Dicionário {número_quadro: DataFrame_formatado}.
    output_path : str | Path
        Caminho do arquivo .md de saída.
    rodovia : str
        Identificação da rodovia.

    Returns
    -------
    Path
        Caminho do arquivo gerado.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        f"# EVTEA — Levantamento Socioeconômico",
        f"## {rodovia}",
        "",
        "---",
        "",
    ]

    for q_num in sorted(quadros.keys()):
        meta = QUADROS_METADATA.get(q_num, {"titulo": f"Quadro {q_num}", "fonte": ""})
        df = quadros[q_num]

        lines.append(f"### {meta['titulo']}")
        lines.append("")
        try:
            lines.append(df.to_markdown(index=False))
        except Exception:
            # Fallback formatting if tabulate is not installed
            headers = "| " + " | ".join(df.columns) + " |"
            sep = "| " + " | ".join(["---"] * len(df.columns)) + " |"
            rows = ["| " + " | ".join(map(str, row)) + " |" for row in df.values]
            lines.extend([headers, sep] + rows)
        lines.append("")
        lines.append(f"*{meta['fonte']}*")
        lines.append("")
        lines.append("---")
        lines.append("")

    output_path.write_text("\n".join(lines), encoding="utf-8")
    logger.info("Relatório Markdown salvo: %s", output_path)
    return output_path


# ---------------------------------------------------------------------------
# Relatório de completude
# ---------------------------------------------------------------------------

def gerar_relatorio_completude(
    quadros: dict[int, pd.DataFrame],
) -> pd.DataFrame:
    """
    Gera um relatório de completude verificando quais Quadros foram
    produzidos e a qualidade dos dados (presença de 'N/D').

    Returns
    -------
    pd.DataFrame
        Relatório com status de cada quadro.
    """
    expected = list(range(3, 28))
    rows = []

    for q_num in expected:
        if q_num in quadros:
            df = quadros[q_num]
            n_rows = len(df)
            n_nd = df.astype(str).apply(lambda col: col.str.contains("N/D", na=False).sum()).sum()
            status = "✅ Completo" if n_nd == 0 else f"⚠️ {n_nd} valores N/D"
        else:
            n_rows = 0
            n_nd = 0
            status = "❌ Ausente"

        meta = QUADROS_METADATA.get(q_num, {"titulo": f"Quadro {q_num}"})
        rows.append({
            "Quadro": q_num,
            "Título": meta["titulo"],
            "Registros": n_rows,
            "Valores N/D": n_nd,
            "Status": status,
        })

    return pd.DataFrame(rows)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    print("Módulo report_exporter carregado com sucesso.")
    print(f"openpyxl disponível: {HAS_OPENPYXL}")
    print(f"Quadros definidos: {sorted(QUADROS_METADATA.keys())}")
