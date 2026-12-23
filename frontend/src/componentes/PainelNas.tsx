import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";
import type { ArquivoNas, Estado, ItemLixeira, ListaNas, PastaNas } from "../tipos";
import { api, enviarParaNas, json, linkMiniatura, linkNas } from "../api";
import {
  IconeArquivo, IconeAudio, IconeCaixa, IconeFechar, IconeImagem, IconeLixo, IconeOpcoes, IconePasta, IconePastaNova,
  IconeSincronizar, IconeSubir, IconeVideo,
} from "../icones";

const ICONES: Partial<Record<ArquivoNas["tipo"], () => React.ReactNode>> = {
  imagem: IconeImagem, video: IconeVideo, audio: IconeAudio, compactado: IconeCaixa,
};
const LEITURA = {
  lido: { texto: "ela conhece", dica: "Está na memória da ASTRA" },
  pendente: { texto: "vai ler", dica: "A ASTRA ainda vai ler este arquivo" },
  guardado: { texto: "", dica: "Só guardado: a ASTRA não lê este formato" },
};

function tamanho(b: number) {
  for (const [un, casas] of [["B", 0], ["KB", 0], ["MB", 1], ["GB", 1]] as const) {
    if (b < 1024) return `${b.toFixed(casas).replace(".", ",")} ${un}`;
    b /= 1024;
  }
  return `${b.toFixed(1).replace(".", ",")} TB`;
}
const data = (iso: string) => new Date(iso).toLocaleDateString("pt-BR", { day: "2-digit", month: "short", year: "2-digit" });
const corpo = (metodo: string, dados: unknown): RequestInit =>
  ({ method: metodo, headers: { "Content-Type": "application/json" }, body: JSON.stringify(dados) });

function Capa({ a }: { a: ArquivoNas }) {
  const [falhou, setFalhou] = useState(false);
  if (a.tipo === "imagem" && !falhou)
    return <img className="capa" src={linkMiniatura(a.caminho)} alt="" loading="lazy" onError={() => setFalhou(true)} />;
  const I = ICONES[a.tipo] || IconeArquivo;
  return <span className="capa"><I /></span>;
}

interface Item { nome: string; caminho: string }
interface Props {
  status: Estado | null;
  aoFechar: () => void;
  aoPerguntar: (nome: string) => void;
  atualizarStatus: () => Promise<Estado | null>;
}

/** A NAS: arquivos e pastas guardados no PC, acessíveis de qualquer aparelho. */
export function PainelNas({ status, aoFechar, aoPerguntar, atualizarStatus }: Props) {
  const [pasta, setPasta] = useState("");
  const [lista, setLista] = useState<ListaNas | null>(null);
  const [erro, setErro] = useState("");
  const [aviso, setAviso] = useState<{ texto: string; desfazer?: string } | null>(null);
  const [aberto, setAberto] = useState("");           // item com as opções à mostra
  const [movendo, setMovendo] = useState<Item | null>(null);
  const [envio, setEnvio] = useState<{ nome: string; parte: number } | null>(null);
  const [arrastando, setArrastando] = useState(false);
  const [busca, setBusca] = useState("");
  const [achados, setAchados] = useState<{ nomes: ArquivoNas[]; textos: { caminho: string; texto: string }[] } | null>(null);
  const [lixeira, setLixeira] = useState<{ itens: ItemLixeira[]; dias: number } | null>(null);
  const seletor = useRef<HTMLInputElement>(null);
  const cancelar = useRef<AbortController | null>(null);
  const pastaRef = useRef(pasta);
  pastaRef.current = pasta;

  const carregar = useCallback(async (onde = pastaRef.current) => {
    try {
      const l = await json<ListaNas>(`/api/nas?pasta=${encodeURIComponent(onde)}`);
      if (onde === pastaRef.current) { setLista(l); setErro(""); }
    } catch (e) {
      if (onde === pastaRef.current) setErro((e as Error).message);
    }
  }, []);
  useEffect(() => { setLista(null); setAberto(""); carregar(pasta); }, [pasta, carregar]);
  useEffect(() => { atualizarStatus(); }, [atualizarStatus]);
  useEffect(() => () => cancelar.current?.abort(), []);

  // enquanto ela lê os arquivos novos, a lista vai se atualizando
  const lendo = !!status?.sincronizando;
  useEffect(() => {
    if (!lendo) return;
    const t = setInterval(() => { carregar(); atualizarStatus(); }, 2500);
    return () => { clearInterval(t); carregar(); };
  }, [lendo, carregar, atualizarStatus]);

  useEffect(() => {
    const q = busca.trim();
    if (!q) { setAchados(null); return; }
    let valendo = true;
    const t = setTimeout(async () => {
      const e = encodeURIComponent(q);
      const [nomes, textos] = await Promise.all([
        json<ArquivoNas[]>(`/api/nas/procurar?q=${e}`).catch(() => []),
        json<{ caminho: string; texto: string }[]>(`/api/acervo/buscar?q=${e}&k=5`).catch(() => []),
      ]);
      if (valendo) setAchados({ nomes, textos });
    }, 300);
    return () => { valendo = false; clearTimeout(t); };
  }, [busca]);

  /** Roda uma ação, mostra o erro se houver e recarrega a lista. */
  async function fazer(acao: () => Promise<unknown>) {
    setAberto(""); setAviso(null);
    try { await acao(); } catch (e) { setAviso({ texto: (e as Error).message }); }
    carregar(); atualizarStatus();
  }

  async function enviar(arquivos: File[]) {
    if (!arquivos.length || envio) return;
    setAviso(null);
    const destino = pasta, total = arquivos.reduce((s, a) => s + a.size, 0) || 1;
    const controle = (cancelar.current = new AbortController());
    const erros: string[] = [];
    let feito = 0;
    for (const a of arquivos) {
      try {
        erros.push(...await enviarParaNas(a, destino, (b) => setEnvio({ nome: a.name, parte: (feito + b) / total }), controle.signal));
      } catch (e) {
        if ((e as Error).name === "AbortError") break;
        erros.push(`${a.name}: ${(e as Error).message}`);
      }
      feito += a.size;
      carregar();
    }
    setEnvio(null);
    if (erros.length) setAviso({ texto: "Não entrou: " + erros.join("; ") });
    carregar(); atualizarStatus();
  }

  const criarPasta = () => {
    const nome = prompt("Nome da pasta:")?.trim();
    if (nome) fazer(() => json("/api/nas/pasta", corpo("POST", { nome, dentro: pasta })));
  };
  const renomear = (i: Item) => {
    const nome = prompt("Novo nome:", i.nome)?.trim();
    if (nome && nome !== i.nome) fazer(() => json("/api/nas", corpo("PATCH", { caminho: i.caminho, nome })));
  };
  const apagar = (i: Item) => fazer(async () => {
    const r = await json<{ id: string }>(`/api/nas?caminho=${encodeURIComponent(i.caminho)}`, { method: "DELETE" });
    setAviso({ texto: `"${i.nome}" foi para a lixeira.`, desfazer: r.id });
  });
  const abrirLixeira = () => json<{ itens: ItemLixeira[]; dias: number }>("/api/nas/lixeira").then(setLixeira)
    .catch((e) => setAviso({ texto: e.message }));
  const restaurar = (id: string) => fazer(async () => {
    await json(`/api/nas/lixeira/${id}`, { method: "POST" });
    if (lixeira) await abrirLixeira();
  });
  const esvaziar = () => {
    if (confirm("Apagar de vez tudo que está na lixeira? Não dá para desfazer."))
      fazer(async () => { await api("/api/nas/lixeira", { method: "DELETE" }); await abrirLixeira(); });
  };
  const largar = () => {
    const m = movendo!;
    setMovendo(null);
    fazer(() => json("/api/nas", corpo("PATCH", { caminho: m.caminho, pasta })));
  };
  const reler = () => fazer(() => json("/api/acervo/sincronizar", { method: "POST" }));
  const ir = (p: string) => { setBusca(""); setPasta(p); };

  const opcoes = (i: Item, ehPasta = false) => aberto === i.caminho && (
    <div className="opcoes">
      {!ehPasta && <button onClick={() => { setAberto(""); aoPerguntar(i.nome); }}>Perguntar</button>}
      <a href={linkNas(i.caminho, true)} download onClick={() => setAberto("")}>{ehPasta ? "Baixar (.zip)" : "Baixar"}</a>
      <button onClick={() => renomear(i)}>Renomear</button>
      <button onClick={() => { setAberto(""); setBusca(""); setMovendo({ nome: i.nome, caminho: i.caminho }); }}>Mover</button>
      <button className="perigo" onClick={() => apagar(i)}>Apagar</button>
    </div>
  );
  const botaoOpcoes = (i: Item) => (
    <button className="mais" aria-label={`Opções de ${i.nome}`} aria-expanded={aberto === i.caminho}
      onClick={() => setAberto((a) => (a === i.caminho ? "" : i.caminho))}><IconeOpcoes /></button>
  );
  const linhaPasta = (p: PastaNas) => (
    <li key={p.caminho}>
      <button className="abrir" onClick={() => ir(p.caminho)} disabled={movendo?.caminho === p.caminho}>
        <span className="capa pasta"><IconePasta /></span>
        <span className="textos"><strong>{p.nome}</strong><small>{p.itens} {p.itens === 1 ? "item" : "itens"}</small></span>
      </button>
      {!movendo && botaoOpcoes(p)}
      {opcoes(p, true)}
    </li>
  );
  const linhaArquivo = (a: ArquivoNas, comPasta = false) => {
    const l = LEITURA[a.leitura];
    return (
      <li key={a.caminho} className={movendo ? "apagado" : ""}>
        <a className="abrir" href={linkNas(a.caminho)} target="_blank" rel="noopener" title={a.nome}>
          <Capa a={a} />
          <span className="textos">
            <strong>{a.nome}</strong>
            <small>{comPasta && a.caminho !== a.nome ? a.caminho.slice(0, -a.nome.length - 1) + " · " : ""}{tamanho(a.tamanho)} · {data(a.modificado)}
              {l.texto && <span className={`leitura ${a.leitura}`} title={a.aviso || l.dica}>{l.texto}</span>}</small>
          </span>
        </a>
        {!movendo && botaoOpcoes(a)}
        {opcoes(a)}
      </li>
    );
  };

  const partes = pasta ? pasta.split("/") : [];
  const vazia = lista && !lista.pastas.length && !lista.arquivos.length;
  const soltar = (e: DragEvent) => { e.preventDefault(); setArrastando(false); enviar([...e.dataTransfer.files]); };

  let conteudo;
  if (lixeira) conteudo = (
    <>
      <div className="linha-titulo">
        <h3>Lixeira</h3>
        {lixeira.itens.length > 0 && <button className="texto perigo" onClick={esvaziar}>Esvaziar</button>}
        <button className="texto" onClick={() => setLixeira(null)}>Voltar aos arquivos</button>
      </div>
      <p className="painel-ajuda">O que você apaga fica aqui por {lixeira.dias} dias.</p>
      {lixeira.itens.length === 0 && <p className="vazio">A lixeira está vazia.</p>}
      <ul className="arquivos">
        {lixeira.itens.map((i) => (
          <li key={i.id}>
            <div className="abrir">
              <span className="capa">{i.pasta ? <IconePasta /> : <IconeArquivo />}</span>
              <span className="textos"><strong>{i.nome}</strong><small>apagado em {data(i.quando)}</small></span>
            </div>
            <button className="texto" onClick={() => restaurar(i.id)}>Restaurar</button>
          </li>
        ))}
      </ul>
    </>
  );
  else if (achados) conteudo = (
    <>
      <h3>Pelo nome</h3>
      {achados.nomes.length ? <ul className="arquivos">{achados.nomes.map((a) => linhaArquivo(a, true))}</ul>
        : <p className="vazio">Nenhum arquivo com esse nome.</p>}
      {achados.textos.length > 0 && (
        <>
          <h3>Parecidos no conteúdo</h3>
          {achados.textos.map((t, i) => (
            <a key={i} className="resultado" href={linkNas(t.caminho)} target="_blank" rel="noopener"><strong>{t.caminho}</strong><p>{t.texto}</p></a>
          ))}
        </>
      )}
    </>
  );
  else conteudo = (
    <>
      <nav className="trilha" aria-label="Pasta atual">
        <button onClick={() => ir("")} disabled={!pasta}>Início</button>
        {partes.map((p, i) => (
          <span key={i}><i aria-hidden="true">/</i>
            <button onClick={() => ir(partes.slice(0, i + 1).join("/"))} disabled={i === partes.length - 1}>{p}</button></span>
        ))}
      </nav>
      {erro && <p className="vazio">{erro} <button className="texto" onClick={() => (pasta ? ir("") : carregar())}>{pasta ? "Ir para o início" : "Tentar de novo"}</button></p>}
      {!lista && !erro && <ul className="arquivos esqueleto" aria-label="Carregando">{[0, 1, 2, 3].map((i) => <li key={i}><span className="capa" /><span className="textos" /></li>)}</ul>}
      {vazia && !movendo && <p className="vazio">{pasta ? "Esta pasta está vazia." : "Sua NAS está vazia."} Toque em Enviar para guardar qualquer arquivo.</p>}
      {lista && <ul className="arquivos">{lista.pastas.map(linhaPasta)}{lista.arquivos.map((a) => linhaArquivo(a))}</ul>}
    </>
  );

  const disco = lista?.disco;
  return (
    <aside className={`painel painel-nas${arrastando ? " arrastando" : ""}`} id="painel-nas" aria-label="NAS"
      onDragOver={(e) => { e.preventDefault(); setArrastando(true); }} onDrop={soltar}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setArrastando(false); }}>
      <div className="painel-topo">
        <h2>NAS</h2>
        <button className="fechar" aria-label="Fechar" onClick={aoFechar}><IconeFechar /></button>
      </div>
      {!lixeira && !movendo && (
        <>
          <form className="busca" onSubmit={(e) => e.preventDefault()}>
            <input type="search" aria-label="Buscar arquivos" placeholder="Buscar por nome ou assunto" value={busca} onChange={(e) => setBusca(e.target.value)} />
          </form>
          <div className="ferramentas-nas">
            <button className="principal" onClick={() => seletor.current?.click()} disabled={!!envio}><IconeSubir /><span>Enviar</span></button>
            <button onClick={criarPasta}><IconePastaNova /><span>Nova pasta</span></button>
            <button onClick={abrirLixeira}><IconeLixo /><span>Lixeira</span></button>
            <input ref={seletor} type="file" multiple hidden onChange={(e) => { enviar([...(e.target.files || [])]); e.target.value = ""; }} />
          </div>
        </>
      )}
      {movendo && (
        <div className="faixa">
          <span>Abra a pasta de destino de <strong>{movendo.nome}</strong></span>
          <button className="texto" onClick={() => setMovendo(null)}>Cancelar</button>
          <button className="principal" onClick={largar}>Mover para cá</button>
        </div>
      )}
      {envio && (
        <div className="faixa" role="status">
          <span>Enviando {envio.nome}</span><b>{Math.round(envio.parte * 100)}%</b>
          <button className="texto" onClick={() => cancelar.current?.abort()}>Cancelar</button>
          <progress value={envio.parte} />
        </div>
      )}
      {aviso && (
        <div className="faixa" role="status">
          <span>{aviso.texto}</span>
          {aviso.desfazer && <button className="texto" onClick={() => restaurar(aviso.desfazer!)}>Desfazer</button>}
          <button className="texto" onClick={() => setAviso(null)}>Fechar</button>
        </div>
      )}
      <div className="corpo-nas">{conteudo}</div>
      <footer className="rodape-nas">
        <div>
          <span title={status?.acervo_pasta}>{disco ? `${tamanho(disco.livre)} livres de ${tamanho(disco.total)}` : " "}</span>
          <button className="texto" onClick={reler} disabled={lendo} title="Procurar arquivos colocados direto na pasta do PC">
            <IconeSincronizar />{lendo ? "Lendo…" : "Atualizar"}</button>
        </div>
        {disco && <meter min={0} max={disco.total} high={disco.total * 0.9} value={disco.total - disco.livre} aria-label="Espaço usado no disco" />}
      </footer>
      {arrastando && <div className="solte-aqui">Solte para guardar{pasta ? ` em ${partes.at(-1)}` : ""}</div>}
    </aside>
  );
}
