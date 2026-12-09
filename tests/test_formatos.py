"""Formatos do acervo: cada tipo de arquivo vira texto que a ASTRA consegue consultar."""
import json
import zipfile

import pytest

from astra.acervo import Acervo, extrair_texto
from tests.test_basico import fake_embed


def _xlsx(p):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Vendas"
    ws.append(["Cliente", "Valor"])
    ws.append(["Ztec", 1500])
    wb.save(p)


def _pptx(p):
    from pptx import Presentation
    pr = Presentation()
    s = pr.slides.add_slide(pr.slide_layouts[1])
    s.shapes.title.text = "Plano do projeto Lumos"
    s.placeholders[1].text = "Entrega em março"
    s.notes_slide.notes_text_frame.text = "Falar do orçamento"
    pr.save(p)


def _docx(p):
    import docx
    d = docx.Document()
    d.add_paragraph("Contrato de aluguel do galpão")
    t = d.add_table(rows=1, cols=2)
    t.rows[0].cells[0].text, t.rows[0].cells[1].text = "Valor", "5 mil"
    d.save(p)


def _odt(p):
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("content.xml", '<office:document-content><office:body><office:text>'
                   '<text:h>Ata da reunião</text:h><text:p>Decidimos contratar &amp; treinar.</text:p>'
                   '</office:text></office:body></office:document-content>')


def _epub(p):
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("OEBPS/cap1.xhtml", "<html><body><h1>Capítulo 1</h1><p>Era uma vez uma IA.</p></body></html>")


def _eml(p):
    p.write_bytes("Subject: Proposta comercial\nFrom: ana@empresa.com\nTo: voce@empresa.com\n"
                  "Content-Type: text/plain; charset=utf-8\n\nSegue a proposta de 12 mil reais.".encode())


def _ipynb(p):
    p.write_text(json.dumps({"cells": [{"cell_type": "markdown", "source": ["# Análise de vendas"]},
                                       {"cell_type": "code", "source": ["total = 42"]}]}))


CASOS = [
    ("planilha.xlsx", _xlsx, ["[planilha Vendas]", "Ztec | 1500"]),
    ("slides.pptx", _pptx, ["[slide 1]", "Plano do projeto Lumos", "Anotações: Falar do orçamento"]),
    ("contrato.docx", _docx, ["Contrato de aluguel", "Valor | 5 mil"]),
    ("ata.odt", _odt, ["Ata da reunião", "Decidimos contratar & treinar."]),
    ("livro.epub", _epub, ["Capítulo 1", "Era uma vez uma IA."]),
    ("proposta.eml", _eml, ["Assunto: Proposta comercial", "De: ana@empresa.com", "12 mil reais"]),
    ("analise.ipynb", _ipynb, ["# Análise de vendas", "total = 42"]),
    ("carta.rtf", lambda p: p.write_text(r"{\rtf1\ansi Prezado cliente,\par obrigado.}"), ["Prezado cliente", "obrigado."]),
    ("antigo.txt", lambda p: p.write_bytes("Relatório de produção".encode("cp1252")), ["Relatório de produção"]),
    ("anotacoes.abc", lambda p: p.write_text("Formato desconhecido, mas é texto.", encoding="utf-8"), ["mas é texto"]),
]


@pytest.mark.parametrize("nome, criar, esperados", CASOS, ids=[c[0] for c in CASOS])
def test_le_o_formato(tmp_path, nome, criar, esperados):
    arq = tmp_path / nome
    criar(arq)
    texto = extrair_texto(arq)
    for e in esperados:
        assert e in texto


def test_upload_aceita_formatos_novos_e_recusa_binarios(tmp_path):
    ac = Acervo(tmp_path / "acervo", tmp_path / "indice", fake_embed)
    _xlsx(tmp_path / "v.xlsx")
    ac.guardar("vendas.xlsx", (tmp_path / "v.xlsx").read_bytes())
    ac.guardar("roteiro.fountain", "INT. ESCRITÓRIO - DIA\nA ASTRA acorda.".encode())  # extensão desconhecida, texto
    assert [a["caminho"] for a in ac.listar()] == ["roteiro.fountain", "vendas.xlsx"]
    with pytest.raises(ValueError, match="ainda não é lido"):
        ac.guardar("foto.png", b"\x89PNG\r\n\x1a\n\x00\x00")
    with pytest.raises(ValueError):
        ac.guardar("dados.xyz", b"\x00\x01\x02binario")


def test_obsidian_continua_so_com_markdown(tmp_path):
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "nota.md").write_text("ok")
    (vault / "outro.txt").write_text("texto")
    ac = Acervo(vault, tmp_path / "i", fake_embed, extensoes={".md"})
    assert [p.name for p in ac.arquivos()] == ["nota.md"]
