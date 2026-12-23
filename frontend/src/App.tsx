// ASTRA — interface (computador, celular e TV). Conversa com o servidor em Python (FastAPI).
import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import type { Aviso, Estado, EstadoVisual, Evento, Mensagem, Modo, MsgSalva } from "./tipos";
import type { Holograma } from "./visual/holograma";
import { CLIENTE, api, definirSenha, json, lerLinhas, quandoPrecisarDeSenha, senhaAtual } from "./api";
import { conversa, FERRAMENTAS, novaMensagem } from "./conversa";
import { calar, falar, liberarAudio } from "./voz";
import { ERROS_MICROFONE, notificar, ouvir, pedirNotificacoes, temMicrofone } from "./ouvir";
import { Estrelas } from "./componentes/Estrelas";
import { Topo } from "./componentes/Topo";
import { Presenca } from "./componentes/Presenca";
import { Conversa, type Rascunho } from "./componentes/Conversa";
import { PainelNas } from "./componentes/PainelNas";
import { PainelConversas } from "./componentes/PainelConversas";
import { DialogoAparelhos, DialogoSenha } from "./componentes/Dialogos";
import { Avisos } from "./componentes/Avisos";
import { MenuVoz } from "./componentes/MenuVoz";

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
  const [painel, setPainel] = useState<"" | "acervo" | "conversas">("");
  const acervoAberto = painel === "acervo";
  const setAcervoAberto = (v: boolean | ((a: boolean) => boolean)) =>
    setPainel((p) => ((typeof v === "function" ? v(p === "acervo") : v) ? "acervo" : p === "acervo" ? "" : p));
  const chaveConversa = tv ? "astra-conversa-tv" : "astra-conversa";
  const [conversaAtual, setConversaAtualEstado] = useState<string | null>(() => localStorage.getItem(chaveConversa));
  const conversaRef = useRef(conversaAtual);
  const [versaoConversas, setVersaoConversas] = useState(0);
  const definirConversa = useCallback((id: string | null) => {
    conversaRef.current = id;
    setConversaAtualEstado(id);
    if (id) localStorage.setItem(chaveConversa, id); else localStorage.removeItem(chaveConversa);
  }, [chaveConversa]);
  const [rascunho, setRascunho] = useState<Rascunho | null>(null);
  const [aparelhosAberto, setAparelhosAberto] = useState(false);
  const [senhaAberta, setSenhaAberta] = useState(false);
  const [versaoSenha, setVersaoSenha] = useState(0);
  const [menuVoz, setMenuVoz] = useState(false);
  const [ouvindo, setOuvindo] = useState(false);
  const [ditado, setDitado] = useState("");
  const [avisos, setAvisos] = useState<Aviso[]>([]);

  const rede = useRef<Holograma | null>(null);
  const vozRef = useRef(voz);
  vozRef.current = voz;
  const liberarSenha = useRef<() => void>(() => {});
  const pararDeOuvir = useRef<(() => void) | null>(null);
  const conversaPorVoz = useRef(false); // falou pelo microfone: ela responde falando e volta a ouvir

  // ---------------- avisos (lembretes e problemas)
  const avisar = useCallback((titulo: string, texto: string, tipo?: Aviso["tipo"]) => {
    const id = Date.now() + Math.random();
    setAvisos((a) => [...a.slice(-3), { id, titulo, texto, tipo }]);
    if (tipo !== "lembrete") setTimeout(() => setAvisos((a) => a.filter((x) => x.id !== id)), 9000);
  }, []);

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
  useEffect(() => { document.body.classList.toggle("com-painel", !!painel); }, [painel]);
  // no iPhone o teclado cobre a página em vez de encolher: a altura acompanha o que está visível
  useEffect(() => {
    const v = window.visualViewport;
    if (!v) return;
    const medir = () => {
      if (v.scale > 1.01) return; // zoom com os dedos não muda o layout
      document.documentElement.style.setProperty("--altura", `${Math.round(v.height)}px`);
      if (v.offsetTop) scrollTo(0, 0);
    };
    medir();
    v.addEventListener("resize", medir);
    return () => v.removeEventListener("resize", medir);
  }, []);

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
      fim: () => { pronta(); if (conversaPorVoz.current) setTimeout(() => comecarAOuvirRef.current(), 250); },
    });
  }, [definirEstado, pronta]);
  function alternarVoz(nova = !voz) {
    setVoz(nova);
    localStorage.setItem(tv ? "astra-voz-tv" : "astra-voz", nova ? "1" : "0");
    if (nova) liberarAudio(); else calar();
  }
  // ---------------- microfone
  const comecarAOuvirRef = useRef<() => void>(() => {});
  function comecarAOuvir() {
    if (pararDeOuvir.current) return;
    calar();
    setOuvindo(true); setDitado("");
    definirEstado("ouvindo", "Ouvindo… pode falar");
    let ouviuAlgo = false;
    pararDeOuvir.current = ouvir({
      parcial: (t) => { setDitado(t); pulsar(0.04); },
      final: (t) => { ouviuAlgo = true; conversaPorVoz.current = true; enviarRef.current(t); },
      erro: (codigo) => {
        conversaPorVoz.current = false;
        avisar("Microfone", ERROS_MICROFONE[codigo] || `O reconhecimento de voz falhou (${codigo}).`, "erro");
      },
      fim: () => {
        pararDeOuvir.current = null;
        setOuvindo(false); setDitado("");
        if (!ouviuAlgo) { conversaPorVoz.current = false; pronta(); } // silêncio encerra o modo conversa
      },
    });
  }
  comecarAOuvirRef.current = comecarAOuvir;
  function pararMicrofone() {
    conversaPorVoz.current = false;
    pararDeOuvir.current?.();
    pararDeOuvir.current = null;
    setOuvindo(false); setDitado("");
    calar();
    pronta();
  }
  function alternarMicrofone() {
    liberarAudio();
    pedirNotificacoes();
    if (ouvindo || conversaPorVoz.current) pararMicrofone(); else comecarAOuvir();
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
        case "conversa": if (ev.conversa) definirConversa(ev.conversa); break;
        case "leitura": setHumor(ev.humor || "neutro"); break;
        case "pensamento": pulsar(0.02); break;
        case "corrigir": texto = ev.texto || ""; break;
        case "ferramenta":
          if (ev.nome === "criar_lembrete") pedirNotificacoes();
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
  }, [definirEstado, pronta, definirConversa]);

  // ---------------- conversa desta aba
  const enviarRef = useRef<(t: string) => void>(() => {});
  async function enviar(texto: string, digitado = false, imagens: string[] = [], claude = false) {
    if (ocupada || (!texto.trim() && !imagens.length)) return;
    if (digitado) conversaPorVoz.current = false; // escreveu: sai do modo conversa
    setOcupada(true);
    calar();
    const pergunta = novaMensagem("usuario", texto, imagens.length ? { imagens } : {});
    const resposta = novaMensagem("astra", "", { digitando: true });
    despachar({ tipo: "adicionar", mensagens: [pergunta, resposta] });
    const tratar = criarTratador(resposta.id);
    let final: Fim = null;
    try {
      const r = await api("/api/conversa", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mensagem: texto, conversa: conversaRef.current, imagens, claude }),
      });
      await lerLinhas(r, (ev) => { final = tratar(ev as Evento) || final; });
      const porVoz = conversaPorVoz.current;
      if (final) terminou(final, vozRef.current || porVoz); else pronta();
      if ((!final || (final as { erro?: boolean }).erro) && porVoz) conversaPorVoz.current = false;
    } catch (e) {
      terminou(tratar({ tipo: "erro", erro: (e as Error).message }), false);
    } finally {
      setOcupada(false);
      setVersaoConversas((v) => v + 1);
      atualizarStatus();
    }
  }

  enviarRef.current = enviar;

  const historicoParaMensagens = (lista: MsgSalva[]) =>
    lista.filter((m) => m.role === "user" || m.role === "assistant")
      .map((m) => novaMensagem(m.role === "user" ? "usuario" : "astra", m.content, { imagens: m.imagens, autor: m.autor }));

  function novaConversa() {
    if (ocupada) return;
    calar();
    remota.current = null;
    definirConversa(null); // a conversa antiga continua guardada; a nova nasce na primeira pergunta
    despachar({ tipo: "trocar", mensagens: [] });
    setPainel("");
    pronta();
  }

  async function abrirConversa(id: string) {
    if (ocupada) return;
    calar();
    try {
      const c = await json<{ id: string; mensagens: MsgSalva[] }>(`/api/conversas/${id}`);
      remota.current = null;
      definirConversa(c.id);
      despachar({ tipo: "trocar", mensagens: historicoParaMensagens(c.mensagens) });
      if (matchMedia("(max-width: 820px)").matches) setPainel("");
      pronta();
    } catch (e) {
      avisar("Conversas", `Não consegui abrir: ${(e as Error).message}`, "erro");
    }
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
      const id = conversaRef.current;
      if (id) {
        try {
          const c = await json<{ mensagens: MsgSalva[] }>(`/api/conversas/${id}`);
          despachar({ tipo: "trocar", mensagens: historicoParaMensagens(c.mensagens) });
        } catch { definirConversa(null); /* apagada em outro aparelho: começa uma nova */ }
      }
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
      if (ev.tipo === "lembrete") {
        avisar("Lembrete", ev.texto, "lembrete");
        notificar("ASTRA · Lembrete", ev.texto);
        if (vozRef.current) falar(`Lembrete: ${ev.texto}`);
        return;
      }
      if (ev.tipo === "usuario") {
        const mesma = ev.conversa === conversaRef.current;
        if (!mesma && !tv) return; // conversa de outro aparelho: cada um tem a sua
        calar();
        const resposta = novaMensagem("astra", "", { digitando: true });
        const novas = [novaMensagem("usuario", ev.texto, { aparelho: ev.aparelho, imagens: ev.imagens }), resposta];
        if (mesma) despachar({ tipo: "adicionar", mensagens: novas });
        else if (ev.conversa) { // a TV acompanha a conversa de quem estiver perguntando
          const id = ev.conversa;
          definirConversa(id);
          despachar({ tipo: "trocar", mensagens: novas });
          json<{ mensagens: MsgSalva[] }>(`/api/conversas/${id}`)
            .then((c) => { if (conversaRef.current === id) despachar({ tipo: "prefixar", mensagens: historicoParaMensagens(c.mensagens) }); })
            .catch(() => {});
        }
        remota.current = criarTratador(resposta.id);
      } else if (remota.current && ev.conversa === conversaRef.current) {
        const r = remota.current(ev);
        if (r?.fim) {
          remota.current = null;
          terminou(r, vozRef.current && tv); // na TV, a voz lê também o que foi perguntado em outros aparelhos
          setVersaoConversas((v) => v + 1);
          atualizarStatus();
        }
      }
    };
    return () => fonte.close();
  }, [versaoSenha, atualizarStatus, criarTratador]); // eslint-disable-line react-hooks/exhaustive-deps

  const fecharMenuVoz = useCallback(() => setMenuVoz(false), []);
  const pararMicrofoneRef = useRef(pararMicrofone);
  pararMicrofoneRef.current = pararMicrofone;

  // Esc fecha o acervo e para de ouvir
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setPainel("");
      setMenuVoz(false);
      if (pararDeOuvir.current || conversaPorVoz.current) pararMicrofoneRef.current();
    };
    addEventListener("keydown", tecla);
    return () => removeEventListener("keydown", tecla);
  }, []);

  return (
    <>
      <Estrelas leve={tv} />
      <Topo tv={tv} status={status} semConexao={semConexao} voz={voz} acervoAberto={acervoAberto}
        conversasAberto={painel === "conversas"} aoConversas={() => setPainel((p) => (p === "conversas" ? "" : "conversas"))}
        aoVoz={() => { liberarAudio(); setMenuVoz((m) => !m); }} menuVozAberto={menuVoz}
        menuVoz={menuVoz && <MenuVoz ligada={voz} aoLigar={alternarVoz} aoFechar={fecharMenuVoz} />}
        aoNova={novaConversa} aoAcervo={() => setAcervoAberto((a) => !a)} aoAparelhos={() => setAparelhosAberto(true)} />
      <main className="palco">
        <Presenca rede={rede} leve={tv} texto={visual.texto} />
        <Conversa tv={tv} nome={status?.nome || "ASTRA"} mensagens={mensagens} ocupada={ocupada}
          claude={!tv && !!status && status.claude !== "desligado"} rascunho={rascunho}
          aoEnviar={(t, imgs, claude) => enviar(t, true, imgs, claude)} aoOuvir={(t) => { calar(); falarResposta(t); }}
          microfone={temMicrofone && !tv} ouvindo={ouvindo} ditado={ditado} aoMicrofone={alternarMicrofone} />
      </main>
      {painel === "conversas" && <PainelConversas atual={conversaAtual} versao={versaoConversas} aoAbrir={abrirConversa}
        aoNova={novaConversa} aoFechar={() => setPainel("")}
        aoApagou={(id) => { if (id === conversaRef.current) novaConversa(); }} />}
      {acervoAberto && <PainelNas status={status} aoFechar={() => setAcervoAberto(false)} atualizarStatus={atualizarStatus}
        aoPerguntar={(nome) => { if (matchMedia("(max-width: 1179px)").matches) setPainel(""); setRascunho({ texto: `Sobre o arquivo ${nome}: ` }); }} />}
      {!tv && <DialogoAparelhos aberto={aparelhosAberto} aoFechar={() => setAparelhosAberto(false)} />}
      <DialogoSenha aberto={senhaAberta} tv={tv} aoEntrar={entrarComSenha} />
      <Avisos avisos={avisos} aoFechar={(id) => setAvisos((a) => a.filter((x) => x.id !== id))} />
    </>
  );
}
