import { useEffect, useState } from "react";
import type { ResumoConversa } from "../tipos";
import { api, json } from "../api";
import { IconeFechar, IconeLapis, IconeLixo, IconeMais } from "../icones";

const APARELHO: Record<string, string> = { celular: "Celular", tablet: "Tablet", tv: "TV", computador: "Computador" };

function grupo(iso: string) {
  const d = new Date(iso), hoje = new Date();
  const dias = Math.floor((new Date(hoje.toDateString()).getTime() - new Date(d.toDateString()).getTime()) / 864e5);
  return dias <= 0 ? "Hoje" : dias === 1 ? "Ontem" : dias < 7 ? "Últimos 7 dias" : dias < 30 ? "Últimos 30 dias" : "Mais antigas";
}
const hora = (iso: string) => {
  const d = new Date(iso);
  return grupo(iso) === "Hoje" || grupo(iso) === "Ontem"
    ? d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString("pt-BR", { day: "2-digit", month: "short" });
};

interface Props {
  atual: string | null;
  versao: number; // muda quando uma conversa recebe mensagem nova: recarrega a lista
  aoAbrir: (id: string) => void;
  aoNova: () => void;
  aoApagou: (id: string) => void;
  aoFechar: () => void;
}

/** Painel lateral com todas as conversas guardadas: abrir, renomear e apagar. */
export function PainelConversas({ atual, versao, aoAbrir, aoNova, aoApagou, aoFechar }: Props) {
  const [lista, setLista] = useState<ResumoConversa[] | null>(null);
  const [busca, setBusca] = useState("");
  const carregar = () => json<ResumoConversa[]>("/api/conversas").then(setLista).catch(() => setLista([]));
  useEffect(() => { carregar(); }, [versao]);

  async function renomear(c: ResumoConversa) {
    const titulo = prompt("Nome da conversa:", c.titulo);
    if (!titulo?.trim()) return;
    await api(`/api/conversas/${c.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ titulo }) });
    carregar();
  }
  async function apagar(c: ResumoConversa) {
    if (!confirm(`Apagar a conversa "${c.titulo}"? Não dá para desfazer.`)) return;
    await api(`/api/conversas/${c.id}`, { method: "DELETE" });
    aoApagou(c.id);
    carregar();
  }

  const filtradas = (lista || []).filter((c) => c.titulo.toLowerCase().includes(busca.trim().toLowerCase()));
  const grupos: [string, ResumoConversa[]][] = [];
  for (const c of filtradas) {
    const g = grupo(c.atualizada);
    if (grupos.at(-1)?.[0] !== g) grupos.push([g, []]);
    grupos.at(-1)![1].push(c);
  }

  return (
    <aside className="painel painel-conversas" id="painel-conversas">
      <div className="painel-topo">
        <h2>Conversas</h2>
        <button className="fechar" aria-label="Fechar" onClick={aoFechar}><IconeFechar /></button>
      </div>
      <button className="nova-conversa" onClick={aoNova}><IconeMais /><span>Nova conversa</span></button>
      <p className="painel-ajuda">Cada aparelho começa com a própria conversa. Todas ficam guardadas aqui: abra qualquer uma, em qualquer aparelho, e continue de onde parou.</p>
      {(lista?.length || 0) > 5 && (
        <form className="busca" onSubmit={(e) => e.preventDefault()}>
          <input type="search" placeholder="Procurar conversa…" value={busca} onChange={(e) => setBusca(e.target.value)} />
        </form>
      )}
      {lista?.length === 0 && <p className="vazio">Nenhuma conversa guardada ainda.</p>}
      {grupos.map(([nome, itens]) => (
        <section key={nome} className="grupo-conversas">
          <h3>{nome}</h3>
          <ul>
            {itens.map((c) => (
              <li key={c.id} className={c.id === atual ? "atual" : ""}>
                <button className="abrir" onClick={() => aoAbrir(c.id)} title={c.titulo}>
                  <span className="titulo">{c.titulo}</span>
                  <small>{APARELHO[c.aparelho] ? `${APARELHO[c.aparelho]} · ` : ""}{hora(c.atualizada)} · {c.mensagens / 2 | 0} {c.mensagens / 2 === 1 ? "pergunta" : "perguntas"}</small>
                </button>
                <button className="acao" title="Renomear" aria-label="Renomear" onClick={() => renomear(c)}><IconeLapis /></button>
                <button className="acao apagar" title="Apagar" aria-label="Apagar" onClick={() => apagar(c)}><IconeLixo /></button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </aside>
  );
}
