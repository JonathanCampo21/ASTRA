import { useEffect, useMemo, useRef, useState, type MouseEvent } from "react";
import type { Fonte, Mensagem } from "../tipos";
import { markdown } from "../markdown";
import { linkArquivo } from "../api";
import { copiarTexto } from "../voz";
import { IconeCopiar, IconeOuvir } from "../icones";

const hrefDaFonte = (f: Fonte) => (f.acervo && f.caminho ? linkArquivo(f.caminho) : f.url || "#");

interface Props {
  msg: Mensagem;
  tv: boolean;
  aoOuvir: (texto: string) => void;
}

/** Uma resposta da ASTRA: texto formatado, raciocínio (se houver), fontes e ações. */
export function MensagemAstra({ msg, tv, aoOuvir }: Props) {
  const corpo = useRef<HTMLDivElement>(null);
  const html = useMemo(() => markdown(msg.texto), [msg.texto]);
  const [copiado, setCopiado] = useState(false);

  // as citações [1] mostram o título da fonte ao passar o mouse
  useEffect(() => {
    corpo.current?.querySelectorAll<HTMLAnchorElement>(".cita").forEach((a) => {
      const f = msg.fontes[+a.dataset.n! - 1];
      if (f) a.title = f.titulo || f.url || "";
    });
  }, [html, msg.fontes]);

  function clicarCitacao(e: MouseEvent) {
    const cita = (e.target as HTMLElement).closest<HTMLAnchorElement>(".cita");
    if (!cita) return;
    e.preventDefault();
    const f = msg.fontes[+cita.dataset.n! - 1];
    if (f) window.open(hrefDaFonte(f), "_blank", "noopener");
  }

  async function copiar() {
    await copiarTexto(msg.texto);
    setCopiado(true);
    setTimeout(() => setCopiado(false), 1600);
  }

  const classes = ["msg", "astra", msg.digitando && "digitando", msg.erro && "erro"].filter(Boolean).join(" ");
  return (
    <div className={classes}>
      {msg.etiquetas.length > 0 && (
        <div className="etiquetas">
          {msg.etiquetas.map((e, i) => <span key={i} className={`etiqueta ${e.ferramenta ? "ferramenta" : ""}`}>{e.texto}</span>)}
        </div>
      )}
      {msg.pensamento && (
        <details className="raciocinio">
          <summary>💭 raciocínio</summary>
          <pre>{msg.pensamento}</pre>
        </details>
      )}
      <div className="corpo" ref={corpo} onClick={clicarCitacao} dangerouslySetInnerHTML={{ __html: html }} />
      {msg.fontes.length > 0 && (
        <div className="fontes">
          <ol>
            {msg.fontes.map((f, i) => (
              <li key={i}>
                <span className={`tipo ${f.tipo || ""}`}>{f.tipo || (f.acervo ? "acervo" : "web")}</span>
                <a href={hrefDaFonte(f)} target="_blank" rel="noopener">{f.titulo || f.url}</a>
              </li>
            ))}
          </ol>
        </div>
      )}
      {!tv && !msg.digitando && !msg.erro && msg.texto && (
        <div className="acoes-msg">
          <button type="button" title="Copiar resposta" onClick={copiar}><IconeCopiar /><span>{copiado ? "Copiado ✓" : "Copiar"}</span></button>
          <button type="button" title="Ouvir resposta" onClick={() => aoOuvir(msg.texto)}><IconeOuvir /><span>Ouvir</span></button>
        </div>
      )}
    </div>
  );
}
