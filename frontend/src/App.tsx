// ASTRA — interface (computador, celular e TV). Conversa com o servidor em Python (FastAPI).
import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import type { Estado, EstadoVisual, Evento, Mensagem, Modo } from "./tipos";
import type { RedeNeural } from "./visual/rede-neural";
import { CLIENTE, api, definirSenha, json, lerLinhas, quandoPrecisarDeSenha, senhaAtual } from "./api";
import { conversa, FERRAMENTAS, novaMensagem } from "./conversa";
import { calar, falar, liberarAudio } from "./voz";
import { Estrelas } from "./componentes/Estrelas";
import { Topo } from "./componentes/Topo";
import { Presenca } from "./componentes/Presenca";
import { Conversa } from "./componentes/Conversa";
import { PainelAcervo } from "./componentes/PainelAcervo";
import { DialogoAparelhos, DialogoSenha } from "./componentes/Dialogos";

type Fim = { fim: true; texto?: string; erro?: boolean } | null;

export function App({ modo }: { modo: Modo }) {
  const tv = modo === "tv";
  const textoPronta = tv ? "Pergunte pelo celular, pelo PC ou aqui mesmo" : "Pronta para conversar";

  const [mensagens, despachar] = useReducer(conversa, [] as Mensagem[]);
  const [visual, setVisual] = useState<{ nome: EstadoVisual; texto: string }>({ nome: "parada", texto: textoPronta });
  const [humor, setHumor] = useState("neutro");
  const [status, setStatus] = useState<Estado | null>(null);
  const [semConexao, setSemConexao] = useState("");
  const [voz, setVoz] = useState(() => localStorage.getItem(tv ? "astra-voz-tv" : "astra-voz") === "1");
  const [ocupada, setOcupada] = useState(false);
  const [acervoAberto, setAcervoAberto] = useState(false);
  const [aparelhosAberto, setAparelhosAberto] = useState(false);
  const [senhaAberta, setSenhaAberta] = useState(false);
  const [versaoSenha, setVersaoSenha] = useState(0);

  const rede = useRef<RedeNeural | null>(null);
  const vozRef = useRef(voz);
  vozRef.current = voz;
  const liberarSenha = useRef<() => void>(() => {});

  // ---------------- estado visual (a rede neural e as cores seguem o <body>)
  const definirEstado = useCallback((nome: EstadoVisual, texto: string) => setVisual({ nome, texto }), []);
  const pronta = useCallback(() => definirEstado("parada", textoPronta), [definirEstado, textoPronta]);
  const pulsar = (forca: number) => rede.current?.pulso(forca);
  useEffect(() => {
    document.body.dataset.estado = visual.nome;
    rede.current?.estado(visual.nome);
  }, [visual.nome]);
  useEffect(() => { document.body.dataset.humor = humor; }, [humor]);
  useEffect(() => { document.body.classList.toggle("conversando", mensagens.length > 0); }, [mensagens.length]);
  useEffect(() => { document.body.classList.add("com-rede"); }, []);

  // ---------------- senha: a API pede, esta tela mostra a caixa
  useEffect(() => {
    quandoPrecisarDeSenha(() => new Promise<void>((ok) => { liberarSenha.current = ok; setSenhaAberta(true); }));
  }, []);
  function entrarComSenha(senha: string) {
    definirSenha(senha);
    setSenhaAberta(false);
    setVersaoSenha((v) => v + 1); // reconecta os eventos ao vivo
    liberarSenha.current();
  }

  // ---------------- status
  const atualizarStatus = useCallback(async () => {
    try {
      const s = await json<Estado>("/api/estado");
      setStatus(s); setSemConexao("");
      document.title = tv ? `${s.nome} · TV` : s.nome;
      return s;
    } catch (e) {
      setSemConexao((e as Error).message);
      return null;
    }
  }, [tv]);

  // ---------------- voz
  const falarResposta = useCallback((texto: string) => {
    falar(texto, {
      inicio: () => definirEstado("falando", "Falando…"),
      palavra: () => pulsar(0.07),
      fim: pronta,
    });
  }, [definirEstado, pronta]);
  function alternarVoz() {
    const nova = !voz;
    setVoz(nova);
    localStorage.setItem(tv ? "astra-voz-tv" : "astra-voz", nova ? "1" : "0");
    if (nova) liberarAudio(); else calar();
  }
  function terminou(r: Fim, falarAgora: boolean) {
    if (!r || r.erro) return;
    if (falarAgora && r.texto) falarResposta(r.texto);
    else pronta();
  }

  // ---------------- respostas: cada evento muda a mensagem e o visual
  const criarTratador = useCallback((id: number) => {
    let texto = "";
    let estadoAtual: EstadoVisual = "pensando";
    definirEstado("pensando", "Pensando…");
    return (ev: Evento): Fim => {
      despachar({ tipo: "evento", id, ev });
      switch (ev.tipo) {
        case "leitura": setHumor(ev.humor || "neutro"); break;
        case "pensamento": pulsar(0.02); break;
        case "corrigir": texto = ev.texto || ""; break;
        case "ferramenta":
          estadoAtual = "ferramenta";
          definirEstado("ferramenta", (FERRAMENTAS[ev.nome] || `usando ${ev.nome}`) + "…");
          break;
        case "texto":
          if (estadoAtual !== "falando") { estadoAtual = "falando"; definirEstado("falando", "Respondendo…"); }
          texto += ev.texto;
          pulsar(0.015 * Math.min(ev.texto.length, 6));
          break;
        case "fim":
          return { fim: true, texto: ev.texto || texto };
        case "erro":
          definirEstado("erro", "Algo deu errado");
          setTimeout(pronta, 4000);
          return { fim: true, erro: true };
      }
      return null;
    };
  }, [definirEstado, pronta]);

  // ---------------- conversa desta aba
  async function enviar(texto: string) {
    if (ocupada || !texto.trim()) return;
    setOcupada(true);
    calar();
    const pergunta = novaMensagem("usuario", texto);
    const resposta = novaMensagem("astra", "", { digitando: true });
    despachar({ tipo: "adicionar", mensagens: [pergunta, resposta] });
    const tratar = criarTratador(resposta.id);
    let final: Fim = null;
    try {
      const r = await api("/api/conversa", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mensagem: texto }),
      });
      await lerLinhas(r, (ev) => { final = tratar(ev as Evento) || final; });
      if (final) terminou(final, vozRef.current); else pronta();
    } catch (e) {
      terminou(tratar({ tipo: "erro", erro: (e as Error).message }), false);
    } finally {
      setOcupada(false);
      atualizarStatus();
    }
  }

  async function novaConversa() {
    await api("/api/nova", { method: "POST" });
    calar();
    location.reload();
  }

  // ---------------- início: senha, status e histórico
  const iniciou = useRef(false);
  useEffect(() => {
    if (iniciou.current) return; // o StrictMode roda efeitos duas vezes em desenvolvimento
    iniciou.current = true;
    (async () => {
      try {
        const info = await (await fetch("/api/info")).json();
        if (info.precisa_senha && !senhaAtual()) await new Promise<void>((ok) => { liberarSenha.current = ok; setSenhaAberta(true); });
      } catch { /* sem servidor: o status avisa */ }
      const s = await atualizarStatus();
      try {
        const historico = await json<{ role: string; content: string }[]>("/api/historico");
        despachar({ tipo: "adicionar", mensagens: historico.map((m) => novaMensagem(m.role === "user" ? "usuario" : "astra", m.content)) });
      } catch { /* sem histórico */ }
      if (s?.sincronizando) {
        const t = setInterval(async () => { const e = await atualizarStatus(); if (!e?.sincronizando) clearInterval(t); }, 2500);
      }
    })();
  }, [atualizarStatus]);

  // ---------------- conversas de outros aparelhos, ao vivo
  const remota = useRef<((ev: Evento) => Fim) | null>(null);
  useEffect(() => {
    const fonte = new EventSource(`/api/eventos?senha=${encodeURIComponent(senhaAtual())}`);
    fonte.onopen = () => atualizarStatus();
    fonte.onmessage = (m) => {
      const ev = JSON.parse(m.data) as Evento;
      if (ev.origem === CLIENTE) return; // esta aba já mostrou
      if (ev.tipo === "usuario") {
        calar();
        const resposta = novaMensagem("astra", "", { digitando: true });
        despachar({ tipo: "adicionar", mensagens: [novaMensagem("usuario", ev.texto, { aparelho: ev.aparelho }), resposta] });
        remota.current = criarTratador(resposta.id);
      } else if (ev.tipo === "nova") {
        location.reload();
      } else if (remota.current) {
        const r = remota.current(ev);
        if (r?.fim) {
          remota.current = null;
          terminou(r, vozRef.current && tv); // na TV, a voz lê também o que foi perguntado em outros aparelhos
          atualizarStatus();
        }
      }
    };
    return () => fonte.close();
  }, [versaoSenha, atualizarStatus, criarTratador]); // eslint-disable-line react-hooks/exhaustive-deps

  // Esc fecha o acervo
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => { if (e.key === "Escape") setAcervoAberto(false); };
    addEventListener("keydown", tecla);
    return () => removeEventListener("keydown", tecla);
  }, []);

  return (
    <>
      <Estrelas leve={tv} />
      <Topo tv={tv} status={status} semConexao={semConexao} voz={voz} acervoAberto={acervoAberto}
        aoVoz={alternarVoz} aoNova={novaConversa} aoAcervo={() => setAcervoAberto((a) => !a)} aoAparelhos={() => setAparelhosAberto(true)} />
      <main className="palco">
        <Presenca rede={rede} leve={tv} texto={visual.texto} />
        <Conversa tv={tv} nome={status?.nome || "ASTRA"} mensagens={mensagens} ocupada={ocupada}
          aoEnviar={enviar} aoOuvir={(t) => { calar(); falarResposta(t); }} />
      </main>
      {acervoAberto && <PainelAcervo status={status} aoFechar={() => setAcervoAberto(false)} atualizarStatus={atualizarStatus} />}
      {!tv && <DialogoAparelhos aberto={aparelhosAberto} aoFechar={() => setAparelhosAberto(false)} />}
      <DialogoSenha aberto={senhaAberta} tv={tv} aoEntrar={entrarComSenha} />
    </>
  );
}
