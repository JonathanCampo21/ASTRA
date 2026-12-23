import { memo, useMemo, useRef, useState } from "react";
import type { Fonte, Mensagem } from "../tipos";
import { limpar, markdown } from "../markdown";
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
function Resposta({ msg, tv, aoOuvir }: Props) {
  const corpo = useRef<HTMLDivElement>(null);
  const html = useMemo(() => markdown(msg.texto), [msg.texto]);
  const [copiado, setCopiado] = useState(false);

  async function copiar() {
    await copiarTexto(limpar(msg.texto));
    setCopiado(true);
    setTimeout(() => setCopiado(false), 1600);
  }

  const classes = ["msg", "astra", msg.digitando && "digitando", msg.erro && "erro"].filter(Boolean).join(" ");
  return (
    <div className={classes}>
      {msg.autor === "claude" && <span className="autor">Claude</span>}
      {msg.etiquetas.length > 0 && (
        <div className="etiquetas">
          {msg.etiquetas.map((e, i) => <span key={i} className={`etiqueta ${e.ferramenta ? "ferramenta" : ""}`}>{e.texto}</span>)}
        </div>
      )}
      {msg.pensamento && (
        <details className="raciocinio">
          <summary>Raciocínio</summary>
          <pre>{msg.pensamento}</pre>
        </details>
      )}
      <div className="corpo" ref={corpo} dangerouslySetInnerHTML={{ __html: html }} />
      {msg.fontes.length > 0 && (
        <div className="fontes">
          {msg.autor === "claude" && <p className="enviados">Arquivos enviados ao Claude</p>}
          <ol>
            {msg.fontes.map((f, i) => (
              <li key={i}>
                <span className={`tipo ${f.tipo || ""}`}>{f.tipo === "obsidian" ? "nota" : f.acervo ? "arquivo" : f.tipo || "web"}</span>
                <a href={hrefDaFonte(f)} target="_blank" rel="noopener">{f.titulo || f.url}</a>
              </li>
            ))}
          </ol>
        </div>
      )}
      {!tv && !msg.digitando && !msg.erro && msg.texto && (
        <div className="acoes-msg">
          <button type="button" title="Copiar resposta" onClick={copiar}><IconeCopiar /><span>{copiado ? "Copiado" : "Copiar"}</span></button>
          <button type="button" title="Ouvir resposta" onClick={() => aoOuvir(limpar(msg.texto))}><IconeOuvir /><span>Ouvir</span></button>
        </div>
      )}
    </div>
  );
}

/** Só redesenha quando a própria mensagem muda: em conversa longa, cada palavra nova mexe numa resposta só. */
export const MensagemAstra = memo(Resposta, (a, b) => a.msg === b.msg && a.tv === b.tv);
