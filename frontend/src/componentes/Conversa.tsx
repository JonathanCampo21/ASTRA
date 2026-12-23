import { useEffect, useLayoutEffect, useRef, useState, type ClipboardEvent, type DragEvent, type FormEvent, type KeyboardEvent } from "react";
import type { Mensagem } from "../tipos";
import { MensagemAstra } from "./MensagemAstra";
import { IconeAnexo, IconeEnviar, IconeFechar, IconeMicrofone } from "../icones";
import { prepararImagem, MAX_IMAGENS } from "../imagens";

const APARELHOS: Record<string, string> = {
  celular: "pelo celular", tv: "pela TV", tablet: "pelo tablet", computador: "pelo computador",
};
const SUGESTOES = [
  "Me dá o resumo do dia",
  "Me lembra de beber água em 30 minutos",
  "Quais as notícias de tecnologia de hoje?",
  "O que tem na minha NAS?",
];

/** Texto que outra parte da tela põe na caixa (ex.: "Perguntar" num arquivo da NAS). */
export interface Rascunho { texto: string }

interface Props {
  tv: boolean;
  nome: string;
  mensagens: Mensagem[];
  ocupada: boolean;
  aoEnviar: (texto: string, imagens?: string[], claude?: boolean) => void;
  claude: boolean; // mostrar o botão Claude
  rascunho: Rascunho | null;
  aoOuvir: (texto: string) => void;
  microfone: boolean;
  ouvindo: boolean;
  ditado: string;
  aoMicrofone: () => void;
}
type PropsEntrada = Pick<Props, "tv" | "ocupada" | "aoEnviar" | "claude" | "rascunho" | "microfone" | "ouvindo" | "ditado" | "aoMicrofone">;

function BoasVindas({ tv, nome, aoEnviar }: { tv: boolean; nome: string; aoEnviar: (t: string) => void }) {
  return (
    <div className="boas-vindas">
      <h1>Oi! Eu sou a {nome}.</h1>
      {tv ? (
        <p>Pergunte pelo celular ou pelo computador: a conversa aparece aqui, ao vivo. Ou escreva com o controle remoto aqui embaixo.</p>
      ) : (
        <>
          <p>Pergunte qualquer coisa, por texto ou por voz. Eu procuro nos seus arquivos e nas suas notas, pesquiso na internet, crio lembretes e controlo o PC.</p>
          <div className="sugestoes">
            {SUGESTOES.map((s) => <button key={s} className="sugestao" onClick={() => aoEnviar(s)}>{s}</button>)}
          </div>
        </>
      )}
    </div>
  );
}

function Entrada({ tv, ocupada, aoEnviar, claude, rascunho, microfone, ouvindo, ditado, aoMicrofone }: PropsEntrada) {
  const [texto, setTexto] = useState("");
  const [imagens, setImagens] = useState<string[]>([]);
  const [carregando, setCarregando] = useState(0);
  const [arrastando, setArrastando] = useState(false);
  const [aviso, setAviso] = useState("");
  const [paraClaude, setParaClaude] = useState(false); // vale só para a próxima mensagem
  const mostrado = ouvindo ? ditado : texto;
  const caixa = useRef<HTMLTextAreaElement>(null);
  const seletor = useRef<HTMLInputElement>(null);
  // a caixa cresce conforme o texto
  useLayoutEffect(() => {
    const c = caixa.current!;
    c.style.height = "auto";
    if (mostrado) c.style.height = c.scrollHeight + "px";
  }, [mostrado]);
  useEffect(() => {
    if (!rascunho) return;
    setTexto(rascunho.texto);
    const c = caixa.current!;
    c.focus();
    requestAnimationFrame(() => c.setSelectionRange(c.value.length, c.value.length));
  }, [rascunho]);
  async function anexar(arquivos: File[]) {
    const fotos = arquivos.filter((f) => f.type.startsWith("image/") || /\.(heic|heif|avif|tiff?)$/i.test(f.name));
    if (!fotos.length) return false;
    const vagas = MAX_IMAGENS - imagens.length;
    if (vagas <= 0 || fotos.length > vagas) setAviso(`No máximo ${MAX_IMAGENS} imagens por mensagem.`);
    const escolhidas = fotos.slice(0, Math.max(0, vagas));
    setCarregando((n) => n + escolhidas.length);
    for (const f of escolhidas) {
      try {
        const url = await prepararImagem(f);
        setImagens((l) => (l.length < MAX_IMAGENS ? [...l, url] : l));
      } catch (e) {
        setAviso((e as Error).message);
      } finally {
        setCarregando((n) => n - 1);
      }
    }
    caixa.current?.focus();
    return true;
  }
  function colar(e: ClipboardEvent) {
    const arquivos = [...e.clipboardData.items].filter((i) => i.kind === "file").map((i) => i.getAsFile()).filter(Boolean) as File[];
    if (arquivos.some((f) => f.type.startsWith("image/"))) { e.preventDefault(); anexar(arquivos); }
  }
  function soltar(e: DragEvent) {
    e.preventDefault(); setArrastando(false);
    anexar([...e.dataTransfer.files]);
  }
  const pronto = !ocupada && !carregando && (!!mostrado.trim() || imagens.length > 0);
  function enviar(e?: FormEvent) {
    e?.preventDefault();
    if (!pronto || ouvindo) return;
    aoEnviar(texto, imagens, paraClaude);
    setTexto(""); setImagens([]); setParaClaude(false); setAviso("");
  }
  function tecla(e: KeyboardEvent) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); enviar(); }
  }
  return (
    <>
      <form className={`entrada${ouvindo ? " ouvindo" : ""}${arrastando ? " arrastando" : ""}`} onSubmit={enviar}
        onClick={() => caixa.current?.focus()}
        onDragOver={(e) => { if ([...e.dataTransfer.items].some((i) => i.kind === "file")) { e.preventDefault(); setArrastando(true); } }}
        onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setArrastando(false); }}
        onDrop={soltar}>
        {(imagens.length > 0 || carregando > 0) && (
          <div className="anexos">
            {imagens.map((url, i) => (
              <figure key={i} className="anexo">
                <img src={url} alt={`Imagem ${i + 1}`} />
                <button type="button" aria-label="Tirar imagem" title="Tirar imagem"
                  onClick={(e) => { e.stopPropagation(); setImagens((l) => l.filter((_, j) => j !== i)); }}><IconeFechar /></button>
              </figure>
            ))}
            {Array.from({ length: carregando }, (_, i) => <figure key={"c" + i} className="anexo carregando" aria-label="Preparando imagem" />)}
          </div>
        )}
        {!tv && (
          <>
            <button type="button" className="anexar" aria-label="Anexar imagem" title="Anexar imagem (ou cole com Ctrl+V)"
              onClick={(e) => { e.stopPropagation(); seletor.current?.click(); }}><IconeAnexo /></button>
            <input ref={seletor} type="file" accept="image/*,.heic,.heif" multiple hidden
              onChange={(e) => { anexar([...(e.target.files || [])]); e.target.value = ""; }} />
          </>
        )}
        <textarea ref={caixa} rows={1} value={mostrado} onChange={(e) => setTexto(e.target.value)} onKeyDown={tecla} onPaste={colar} readOnly={ouvindo}
          placeholder={ouvindo ? "Ouvindo… pode falar" : paraClaude ? "Pergunte ao Claude" : imagens.length ? "Pergunte algo sobre a imagem" : matchMedia("(max-width: 560px)").matches ? "Mensagem" : "Como posso ajudar?"}
          title="Enter envia · Shift+Enter quebra linha · Ctrl+V cola imagem" autoComplete="off" />
        <div className="entrada-barra">
          {ouvindo && <span className="ouvindo-rotulo"><i />Ouvindo</span>}
          <span className="espaco" />
          {claude && (
            <button type="button" className={`chamar-claude${paraClaude ? " ativo" : ""}`} aria-pressed={paraClaude} aria-label="Perguntar ao Claude"
              title="Mandar só esta mensagem ao Claude (pela internet)"
              onClick={(e) => { e.stopPropagation(); setParaClaude((v) => !v); caixa.current?.focus(); }}><i aria-hidden="true">C</i><span>Claude</span></button>
          )}
          {microfone && (
            <button type="button" className={`microfone${ouvindo ? " ativo" : ""}`} onClick={(e) => { e.stopPropagation(); aoMicrofone(); }}
              aria-label={ouvindo ? "Parar de ouvir" : "Falar com a ASTRA"} aria-pressed={ouvindo}
              title={ouvindo ? "Parar de ouvir (Esc)" : "Conversar por voz"}><IconeMicrofone /></button>
          )}
          <button type="submit" className="enviar" aria-label="Enviar" disabled={!pronto}><IconeEnviar /></button>
        </div>
        {paraClaude && <p className="aviso-anexo">Esta mensagem, o fim da conversa e os arquivos que você citar pelo nome completo vão para o Claude, na internet.</p>}
        {aviso && <p className="aviso-anexo">{aviso}</p>}
        {arrastando && <div className="solte-aqui">Solte a imagem aqui</div>}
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
            <div key={m.id} className={`msg usuario${m.imagens?.length ? " com-imagens" : ""}`}>
              {!!m.imagens?.length && (
                <div className="imagens-msg">
                  {m.imagens.map((url, i) => <a key={i} href={url} target="_blank" rel="noreferrer"><img src={url} alt={`Imagem ${i + 1}`} /></a>)}
                </div>
              )}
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
