"""Testa o laço do agente com um LLM falso (sem Ollama)."""
from astra.agente import Astra
from astra.config import Config
from astra.llm import Resposta
from tests.test_basico import fake_embed


class LLMFalso:
    modelo = "falso"

    def __init__(self):
        self.chamadas = 0
        self.ultimas_msgs = None

    def embeddings(self, textos):
        return fake_embed(textos)

    def json(self, instrucao, texto, esquema=None, temperatura=0.1):
        if "humor" in instrucao:
            return {"humor": "curioso", "intensidade": 0.6, "intencao": "pergunta_factual",
                    "complexidade": "simples", "precisa_informacao_atual": False}
        return {"fatos_novos": ["Gosta de astronomia"], "preferencias_estilo": []}

    def conversar(self, msgs, ferramentas=None, pensar=False, ao_escrever=None, ao_pensar=None, ao_corrigir=None):
        self.chamadas += 1
        self.ultimas_msgs = msgs
        if self.chamadas == 1:
            return Resposta(chamadas=[{"nome": "calcular", "argumentos": {"expressao": "6*7"}}])
        return Resposta(texto="A resposta é 42.")


def test_laco_com_ferramenta(tmp_path, monkeypatch):
    (tmp_path / "config.yaml").write_text("perfil: cpu\nconversa:\n  refletir_a_cada: 1\n  resposta_rapida: false\n", encoding="utf-8")
    cfg = Config.carregar(tmp_path / "config.yaml")
    a = Astra(cfg, log=lambda s: None)
    a.llm = LLMFalso()
    a.memoria.embedder = a.llm.embeddings
    r = a.responder("quanto é 6 vezes 7?")
    assert r.texto == "A resposta é 42."
    assert r.ferramentas_usadas == ["calcular"]
    assert r.leitura.humor == "curioso"
    tool_msg = [m for m in a.llm.ultimas_msgs if m["role"] == "tool"][0]
    assert tool_msg["content"] == "42"
    assert "curiosa" in a.llm.ultimas_msgs[0]["content"]  # tom adaptado ao humor
    assert any("astronomia" in f for f in a.persona.dados["usuario"]["fatos"])  # reflexão
    assert (tmp_path / "data" / "conversas").exists()


def test_resposta_rapida_so_pula_a_leitura_quando_e_seguro():
    from astra.humor import rapida
    assert rapida("bom dia").intencao == "conversa"
    assert rapida("procura o contrato do galpão").intencao == "pergunta_factual"  # não descarta o acervo
    assert rapida("estou muito triste hoje") is None       # emoção: o modelo lê com cuidado
    assert rapida("compare as duas propostas") is None     # assunto complexo: decide se precisa raciocinar
    assert rapida("a" * 300) is None
