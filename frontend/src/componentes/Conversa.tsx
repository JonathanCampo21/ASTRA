import { useLayoutEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import type { Mensagem } from "../tipos";
import { MensagemAstra } from "./MensagemAstra";
import { IconeEnviar } from "../icones";

const APARELHOS: Record<string, string> = {
  celular: "📱 pelo celular", tv: "📺 pela TV", tablet: "📱 pelo tablet", computador: "💻 pelo computador",
};
const SUGESTOES = [
  "O que tem no meu acervo?",
  "Pesquise as últimas notícias de tecnologia",
  "Anote que a reunião com o cliente é sexta às 14h",
];

interface Props {
  tv: boolean;
  nome: string;
  mensagens: Mensagem[];
  ocupada: boolean;
  aoEnviar: (texto: string) => void;
  aoOuvir: (texto: string) => void;
}

function BoasVindas({ tv, nome, aoEnviar }: { tv: boolean; nome: string; aoEnviar: (t: string) => void }) {
  return (
    <div className="boas-vindas">
      <h1>Oi! Eu sou a {nome}.</h1>
      {tv ? (
        <p>Pergunte pelo celular ou pelo computador: a conversa aparece aqui, ao vivo. Ou escreva com o controle remoto aqui embaixo.</p>
      ) : (
        <>
          <p>Pergunte qualquer coisa. Eu procuro no seu acervo, no que aprendi da internet e, se precisar, pesquiso na hora.</p>
          <div className="sugestoes">
            {SUGESTOES.map((s) => <button key={s} className="sugestao" onClick={() => aoEnviar(s)}>{s}</button>)}
          </div>
        </>
      )}
    </div>
  );
}

function Entrada({ tv, ocupada, aoEnviar }: { tv: boolean; ocupada: boolean; aoEnviar: (t: string) => void }) {
  const [texto, setTexto] = useState("");
  const caixa = useRef<HTMLTextAreaElement>(null);
  // a caixa cresce conforme o texto
  useLayoutEffect(() => {
    const c = caixa.current!;
    c.style.height = "auto";
    if (texto) c.style.height = c.scrollHeight + "px";
  }, [texto]);
  function enviar(e?: FormEvent) {
    e?.preventDefault();
    if (ocupada || !texto.trim()) return;
    aoEnviar(texto);
    setTexto("");
  }
  function tecla(e: KeyboardEvent) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); enviar(); }
  }
  return (
    <>
      <form className="entrada" onSubmit={enviar}>
        <textarea ref={caixa} rows={1} value={texto} onChange={(e) => setTexto(e.target.value)} onKeyDown={tecla}
          placeholder="Escreva para a ASTRA…" title="Enter envia · Shift+Enter quebra linha" autoComplete="off" />
        <button type="submit" className="enviar" aria-label="Enviar" disabled={ocupada}><IconeEnviar /></button>
      </form>
      {!tv && (
        <p className="dica-entrada"><kbd>Enter</kbd> envia · <kbd>Shift</kbd>+<kbd>Enter</kbd> quebra linha · a ASTRA pode errar, confira o que for importante</p>
      )}
    </>
  );
}

/** Coluna da conversa: mensagens e caixa de pergunta. */
export function Conversa({ tv, nome, mensagens, ocupada, aoEnviar, aoOuvir }: Props) {
  const lista = useRef<HTMLDivElement>(null);
  const visiveis = tv ? mensagens.slice(-6) : mensagens; // a TV mostra só o fim da conversa
  useLayoutEffect(() => {
    const l = lista.current!;
    l.scrollTop = l.scrollHeight;
  }, [mensagens]);
  return (
    <section className="conversa">
      <div className="mensagens" ref={lista} role="log" aria-live="polite">
        {mensagens.length === 0 && <BoasVindas tv={tv} nome={nome} aoEnviar={aoEnviar} />}
        {visiveis.map((m) =>
          m.papel === "usuario" ? (
            <div key={m.id} className="msg usuario">
              {m.texto}
              {m.aparelho && APARELHOS[m.aparelho] && <small className="origem">{APARELHOS[m.aparelho]}</small>}
            </div>
          ) : (
            <MensagemAstra key={m.id} msg={m} tv={tv} aoOuvir={aoOuvir} />
          ),
        )}
      </div>
      <Entrada tv={tv} ocupada={ocupada} aoEnviar={aoEnviar} />
    </section>
  );
}
