import { useLayoutEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import type { Mensagem } from "../tipos";
import { MensagemAstra } from "./MensagemAstra";
import { IconeEnviar, IconeMicrofone } from "../icones";

const APARELHOS: Record<string, string> = {
  celular: "pelo celular", tv: "pela TV", tablet: "pelo tablet", computador: "pelo computador",
};
const SUGESTOES = [
  "Me dá o resumo do dia",
  "Me lembra de beber água em 30 minutos",
  "Quais as notícias de tecnologia de hoje?",
  "O que tem no meu acervo?",
];

interface Props {
  tv: boolean;
  nome: string;
  mensagens: Mensagem[];
  ocupada: boolean;
  aoEnviar: (texto: string) => void;
  aoOuvir: (texto: string) => void;
  microfone: boolean;
  ouvindo: boolean;
  ditado: string;
  aoMicrofone: () => void;
}
type PropsEntrada = Pick<Props, "tv" | "ocupada" | "aoEnviar" | "microfone" | "ouvindo" | "ditado" | "aoMicrofone">;

function BoasVindas({ tv, nome, aoEnviar }: { tv: boolean; nome: string; aoEnviar: (t: string) => void }) {
  return (
    <div className="boas-vindas">
      <h1>Oi! Eu sou a {nome}.</h1>
      {tv ? (
        <p>Pergunte pelo celular ou pelo computador: a conversa aparece aqui, ao vivo. Ou escreva com o controle remoto aqui embaixo.</p>
      ) : (
        <>
          <p>Pergunte qualquer coisa, por texto ou por voz. Eu procuro no seu acervo e nas suas notas, pesquiso na internet, crio lembretes e controlo o PC.</p>
          <div className="sugestoes">
            {SUGESTOES.map((s) => <button key={s} className="sugestao" onClick={() => aoEnviar(s)}>{s}</button>)}
          </div>
        </>
      )}
    </div>
  );
}

function Entrada({ tv, ocupada, aoEnviar, microfone, ouvindo, ditado, aoMicrofone }: PropsEntrada) {
  const [texto, setTexto] = useState("");
  const mostrado = ouvindo ? ditado : texto;
  const caixa = useRef<HTMLTextAreaElement>(null);
  // a caixa cresce conforme o texto
  useLayoutEffect(() => {
    const c = caixa.current!;
    c.style.height = "auto";
    if (mostrado) c.style.height = c.scrollHeight + "px";
  }, [mostrado]);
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
      <form className={`entrada${ouvindo ? " ouvindo" : ""}`} onSubmit={enviar} onClick={() => caixa.current?.focus()}>
        <textarea ref={caixa} rows={1} value={mostrado} onChange={(e) => setTexto(e.target.value)} onKeyDown={tecla} readOnly={ouvindo}
          placeholder={ouvindo ? "Ouvindo… pode falar" : "Como posso ajudar?"} title="Enter envia · Shift+Enter quebra linha" autoComplete="off" />
        <div className="entrada-barra">
          {ouvindo && <span className="ouvindo-rotulo"><i />Ouvindo</span>}
          <span className="espaco" />
          {microfone && (
            <button type="button" className={`microfone${ouvindo ? " ativo" : ""}`} onClick={(e) => { e.stopPropagation(); aoMicrofone(); }}
              aria-label={ouvindo ? "Parar de ouvir" : "Falar com a ASTRA"} aria-pressed={ouvindo}
              title={ouvindo ? "Parar de ouvir (Esc)" : "Conversar por voz"}><IconeMicrofone /></button>
          )}
          <button type="submit" className="enviar" aria-label="Enviar" disabled={ocupada || !mostrado.trim()}><IconeEnviar /></button>
        </div>
      </form>
      {!tv && <p className="dica-entrada">A ASTRA pode errar. Confira o que for importante.</p>}
    </>
  );
}

/** Coluna da conversa: mensagens e caixa de pergunta. */
export function Conversa({ tv, nome, mensagens, ocupada, aoEnviar, aoOuvir, ...voz }: Props) {
  const lista = useRef<HTMLDivElement>(null);
  const visiveis = tv ? mensagens.slice(-6) : mensagens; // a TV mostra só o fim da conversa
  useLayoutEffect(() => {
    const l = lista.current!;
    l.scrollTop = mensagens.length ? l.scrollHeight : 0; // boas-vindas começam do topo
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
      <Entrada tv={tv} ocupada={ocupada} aoEnviar={aoEnviar} {...voz} />
    </section>
  );
}
