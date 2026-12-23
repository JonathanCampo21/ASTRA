import type { ReactNode } from "react";
import type { Estado } from "../tipos";
import { IconeAparelhos, IconeConversas, IconeMais, IconePasta, IconeTelaCheia, IconeVoz } from "../icones";

interface Props {
  tv: boolean;
  status: Estado | null;
  semConexao: string;
  voz: boolean;
  acervoAberto: boolean;
  conversasAberto: boolean;
  aoConversas: () => void;
  aoVoz: () => void;
  menuVoz?: ReactNode;
  menuVozAberto?: boolean;
  aoNova: () => void;
  aoAcervo: () => void;
  aoAparelhos: () => void;
}

const plural = (v: number, um: string, varios: string) => `${v} ${v === 1 ? um : varios}`;

function Chips({ status, semConexao }: { status: Estado | null; semConexao: string }) {
  if (semConexao) return <span className="chip erro" title={semConexao}>sem conexão · o PC dela está ligado?</span>;
  if (!status) return <span className="chip">conectando…</span>;
  return (
    <>
      <span className="chip vivo" title="A ASTRA está ligada e respondendo">online</span>
      <span className="chip modelo" title={`Modelo: ${status.modelo}`}>{status.modelo.replace(/-\d{4}-q\d.*$/i, "")}</span>
      <span className="chip" title="Arquivos que a ASTRA lê na sua NAS">{plural(status.acervo_arquivos, "arquivo", "arquivos")}</span>
      <span className="chip" title="O que ela aprendeu da internet">{plural(status.memoria_trechos, "trecho da web", "trechos da web")}</span>
      {status.aparelhos_conectados > 1 &&
        <span className="chip" title="Aparelhos com a ASTRA aberta agora">{plural(status.aparelhos_conectados, "aparelho", "aparelhos")}</span>}
      {status.sincronizando && <span className="chip ocupado" title="Lendo os arquivos novos da NAS">lendo arquivos…</span>}
    </>
  );
}

function telaCheia() {
  if (document.fullscreenElement) document.exitFullscreen();
  else document.documentElement.requestFullscreen?.().catch(() => {});
}

/** Barra de cima: marca, status e ações. */
export function Topo(p: Props) {
  return (
    <header className="topo">
      <div className="marca">
        <span className="marca-ponto" />
        <strong>{p.status?.nome || "ASTRA"}</strong>
        <span className="marca-sub">IA local</span>
      </div>
      <div className="status"><Chips status={p.status} semConexao={p.semConexao} /></div>
      <nav className="acoes">
        <span className="ancora-voz">
          <button id="btn-voz" aria-label="Voz" className={`botao${p.voz ? " ligado" : ""}`} aria-expanded={!!p.menuVozAberto} aria-haspopup="dialog"
            title="Voz: ligar a leitura e escolher a voz" onClick={p.aoVoz}>
            <IconeVoz /><span className="rotulo">{p.voz ? "Voz ligada" : "Voz"}</span>
          </button>
          {p.menuVoz}
        </span>
        {p.tv ? (
          <button id="btn-tela-cheia" className="botao" onClick={telaCheia}><IconeTelaCheia /><span className="rotulo">Tela cheia</span></button>
        ) : (
          <button id="btn-aparelhos" className="botao" title="Abrir a ASTRA no celular ou na TV" onClick={p.aoAparelhos}>
            <IconeAparelhos /><span className="rotulo">Aparelhos</span>
          </button>
        )}
        <button id="btn-conversas" className="botao" aria-label="Conversas" aria-expanded={p.conversasAberto} aria-controls="painel-conversas"
          title="Ver e abrir as conversas guardadas" onClick={p.aoConversas}>
          <IconeConversas /><span className="rotulo">Conversas</span>
        </button>
        <button id="btn-nova" className="botao" aria-label="Nova conversa" title="Começar uma conversa nova (a atual fica guardada em Conversas)" onClick={p.aoNova}>
          <IconeMais /><span className="rotulo">{p.tv ? "Nova" : "Nova conversa"}</span>
        </button>
        {!p.tv && (
          <button id="btn-acervo" className="botao destaque" title="NAS: seus arquivos, em todos os aparelhos" aria-label="NAS" aria-expanded={p.acervoAberto} aria-controls="painel-nas" onClick={p.aoAcervo}>
            <IconePasta /><span className="rotulo">NAS</span>
          </button>
        )}
      </nav>
    </header>
  );
}
