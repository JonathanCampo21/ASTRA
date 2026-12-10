import { useEffect, useRef, useState, type DragEvent } from "react";
import type { ArquivoAcervo, Estado } from "../tipos";
import { api, json, linkArquivo } from "../api";
import { IconeArquivo, IconeFechar, IconeLixo, IconeSincronizar } from "../icones";

const trechos = (n: number) => `${n} ${n === 1 ? "trecho" : "trechos"}`;
const tamanho = (b: number) =>
  b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(0)} KB` : `${(b / 1048576).toFixed(1)} MB`;

interface Props {
  status: Estado | null;
  aoFechar: () => void;
  atualizarStatus: () => Promise<Estado | null>;
}

/** Painel lateral do acervo: enviar, listar, buscar e apagar documentos. */
export function PainelAcervo({ status, aoFechar, atualizarStatus }: Props) {
  const [arquivos, setArquivos] = useState<ArquivoAcervo[] | null>(null);
  const [enviando, setEnviando] = useState("");
  const [arrastando, setArrastando] = useState(false);
  const [busca, setBusca] = useState("");
  const [resultados, setResultados] = useState<{ caminho: string; texto: string }[] | null>(null);
  const seletor = useRef<HTMLInputElement>(null);

  const carregar = () => json<ArquivoAcervo[]>("/api/acervo").then(setArquivos).catch(() => setArquivos([]));
  useEffect(() => { carregar(); atualizarStatus(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // busca enquanto digita (espera a pessoa parar um pouco)
  useEffect(() => {
    if (!busca.trim()) { setResultados(null); return; }
    const t = setTimeout(() => {
      json<{ caminho: string; texto: string }[]>(`/api/acervo/buscar?q=${encodeURIComponent(busca)}&k=5`)
        .then(setResultados).catch(() => setResultados([]));
    }, 350);
    return () => clearTimeout(t);
  }, [busca]);

  async function enviar(lista: File[]) {
    if (!lista.length) return;
    const fd = new FormData();
    lista.forEach((a) => fd.append("arquivos", a));
    setEnviando(`enviando ${lista.length} ${lista.length === 1 ? "arquivo" : "arquivos"} e lendo…`);
    try {
      const r = await json<{ erros: string[] }>("/api/acervo", { method: "POST", body: fd });
      if (r.erros.length) alert("Alguns arquivos não entraram:\n\n" + r.erros.join("\n"));
    } catch (e) { alert("Erro ao enviar: " + (e as Error).message); }
    setEnviando("");
    carregar(); atualizarStatus();
  }

  async function apagar(a: ArquivoAcervo) {
    if (!confirm(`Apagar "${a.caminho}" do acervo? O arquivo será removido da pasta.`)) return;
    await api(`/api/acervo?caminho=${encodeURIComponent(a.caminho)}`, { method: "DELETE" });
    carregar(); atualizarStatus();
  }

  async function sincronizar() {
    await json("/api/acervo/sincronizar", { method: "POST" });
    const t = setInterval(async () => {
      const s = await atualizarStatus();
      if (!s?.sincronizando) { clearInterval(t); carregar(); }
    }, 1500);
  }

  const soltar = (e: DragEvent, entrou: boolean) => { e.preventDefault(); setArrastando(entrou); };
  const resumo = enviando || (status?.sincronizando ? "sincronizando…" : status
    ? `${status.acervo_arquivos} arquivos · ${trechos(status.acervo_trechos)}` + (status.acervo_pendentes ? ` · ${status.acervo_pendentes} pendentes` : "")
    : "—");

  return (
    <aside className="painel" id="painel-acervo">
      <div className="painel-topo">
        <h2>Acervo</h2>
        <button className="fechar" aria-label="Fechar" onClick={aoFechar}><IconeFechar /></button>
      </div>
      <p className="painel-ajuda">Seus documentos. A ASTRA consulta tudo que estiver aqui.
        {status && <><br /><span className="pasta">Pasta: {status.acervo_pasta}</span></>}
      </p>

      <label className={`soltar ${arrastando ? "ativo" : ""}`}
        onDragEnter={(e) => soltar(e, true)} onDragOver={(e) => soltar(e, true)} onDragLeave={(e) => soltar(e, false)}
        onDrop={(e) => { soltar(e, false); enviar([...e.dataTransfer.files]); }}>
        <input ref={seletor} type="file" multiple hidden onChange={(e) => { enviar([...(e.target.files || [])]); e.target.value = ""; }} />
        <strong>Arraste arquivos aqui</strong> ou clique para escolher
        <small>PDF, Word, Excel, PowerPoint, LibreOffice, RTF, e-books, e-mails, CSV, TXT, HTML, JSON, código e qualquer arquivo de texto</small>
      </label>

      <div className="acervo-barra">
        <span>{resumo}</span>
        <button className="botao pequeno" title="Reler a pasta do acervo" onClick={sincronizar}><IconeSincronizar /><span>Sincronizar</span></button>
      </div>

      <form className="busca" onSubmit={(e) => e.preventDefault()}>
        <input type="search" placeholder="Buscar no acervo…" value={busca} onChange={(e) => setBusca(e.target.value)} />
      </form>
      {resultados && (
        <div className="resultados-busca">
          {resultados.length === 0 && <p className="vazio">Nada encontrado.</p>}
          {resultados.map((t, i) => <div key={i} className="resultado"><strong>{t.caminho}</strong><p>{t.texto}</p></div>)}
        </div>
      )}

      <ul className="lista-arquivos">
        {arquivos?.length === 0 && <li className="vazio">Nenhum arquivo ainda. Arraste alguns aqui em cima.</li>}
        {arquivos?.map((a) => (
          <li key={a.caminho}>
            <IconeArquivo />
            <a className="nome" target="_blank" rel="noopener" href={linkArquivo(a.caminho)}>{a.caminho}</a>
            <span className={`info ${a.indexado ? "" : "pendente"}`} title={a.aviso || undefined}>{a.indexado ? trechos(a.trechos) : a.aviso ? "esperando o modelo de visão" : "pendente"} · {tamanho(a.tamanho)}</span>
            <button title="Apagar do acervo" aria-label={`Apagar ${a.caminho}`} onClick={() => apagar(a)}><IconeLixo /></button>
          </li>
        ))}
      </ul>
    </aside>
  );
}
