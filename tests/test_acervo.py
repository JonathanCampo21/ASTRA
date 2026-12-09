"""Acervo: leitura de vários formatos, sincronização incremental e segurança de caminhos."""
import os
import time

import pytest

from astra import ferramentas as F
from astra.acervo import Acervo, extrair_texto, nome_seguro
from tests.test_basico import fake_embed


def pdf_simples(texto: str) -> bytes:
    """Monta um PDF mínimo e válido com uma linha de texto (sem bibliotecas extras)."""
    conteudo = f"BT /F1 12 Tf 72 720 Td ({texto}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(conteudo) + conteudo + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    saida, posicoes = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        posicoes.append(len(saida))
        saida += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(saida)
    saida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    saida += b"".join(b"%010d 00000 n \n" % p for p in posicoes)
    saida += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return saida


@pytest.fixture
def acervo(tmp_path):
    return Acervo(tmp_path / "acervo", tmp_path / "indice", fake_embed, 300, 50)


def test_formatos(tmp_path):
    (tmp_path / "a.pdf").write_bytes(pdf_simples("Contrato de aluguel do galpao"))
    assert "galpao" in extrair_texto(tmp_path / "a.pdf")
    import docx
    d = docx.Document()
    d.add_paragraph("Ata da reunião de diretoria")
    t = d.add_table(rows=1, cols=2)
    t.rows[0].cells[0].text, t.rows[0].cells[1].text = "Cliente", "Ztec"
    d.save(tmp_path / "b.docx")
    texto = extrair_texto(tmp_path / "b.docx")
    assert "Ata da reunião" in texto and "Cliente | Ztec" in texto
    (tmp_path / "c.csv").write_text("produto;preço\ncadeira;300\n", encoding="utf-8")
    assert "cadeira" in extrair_texto(tmp_path / "c.csv")
    assert extrair_texto(tmp_path / "d.exe") == ""


def test_sincronizacao_incremental(acervo):
    nota = acervo.pasta / "projetos" / "orcamento.md"
    nota.parent.mkdir()
    nota.write_text("O orçamento do projeto Lumos é de 50 mil reais. " * 10, encoding="utf-8")
    (acervo.pasta / "contrato.pdf").write_bytes(pdf_simples("Contrato assinado em marco"))
    (acervo.pasta / ".oculto.txt").write_text("não indexar", encoding="utf-8")
    (acervo.pasta / "programa.exe").write_bytes(b"MZ")

    r = acervo.sincronizar(log=lambda s: None)
    assert (r.novos, r.atualizados, r.removidos) == (2, 0, 0)
    assert acervo.buscar("orçamento projeto Lumos", k=1)[0].url == "acervo://projetos/orcamento.md"

    r = acervo.sincronizar(log=lambda s: None)  # nada mudou
    assert (r.novos, r.atualizados, r.removidos) == (0, 0, 0)

    time.sleep(0.01)
    nota.write_text("Novo valor do orçamento: 80 mil.", encoding="utf-8")
    os.utime(nota, (time.time() + 5, time.time() + 5))
    r = acervo.sincronizar(log=lambda s: None)
    assert r.atualizados == 1
    textos = [t.texto for t in acervo.buscar("orçamento", k=10)]
    assert any("80 mil" in t for t in textos) and not any("50 mil" in t for t in textos)  # trechos velhos saíram

    nota.unlink()
    r = acervo.sincronizar(log=lambda s: None)
    assert r.removidos == 1
    assert all(t.url != "acervo://projetos/orcamento.md" for t in acervo.buscar("orçamento", k=10))
    assert [i["caminho"] for i in acervo.listar()] == ["contrato.pdf"]


def test_guardar_e_apagar(acervo):
    p1 = acervo.guardar("../../relatório final.md", "Relatório de vendas de dezembro".encode())
    p2 = acervo.guardar("relatório final.md", b"Outra versao do relatorio")
    assert p1.parent == acervo.pasta and p1.name == "relatório final.md"
    assert p2.name == "relatório final (2).md"
    assert acervo.listar()[0]["indexado"]
    with pytest.raises(ValueError):
        acervo.guardar("virus.exe", b"MZ")
    with pytest.raises(PermissionError):
        acervo.apagar("../fora.txt")
    with pytest.raises(PermissionError):
        acervo.caminho_seguro("../../etc/passwd")
    acervo.apagar("relatório final.md")
    assert len(acervo.listar()) == 1


def test_nome_seguro():
    assert nome_seguro("C:\\Users\\x\\doc.pdf") == "doc.pdf"
    assert nome_seguro("../../.bashrc") == "bashrc"
    assert nome_seguro("a<b>:c.txt") == "a_b__c.txt"


def test_ferramentas_do_acervo(acervo):
    class Ctx:
        pass
    Ctx.acervo = acervo
    assert F.listar_acervo(Ctx) == "O acervo está vazio."
    r = F.guardar_no_acervo(Ctx, "Reunião com cliente", "Sexta às 14h, levar o orçamento.")
    assert r == "Guardado no acervo: notas/Reunião com cliente.md"
    assert "Sexta às 14h" in F.buscar_acervo(Ctx, "reunião cliente sexta")
    assert "notas/Reunião com cliente.md" in F.listar_acervo(Ctx)
