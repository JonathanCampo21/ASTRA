import type { EstadoVisual } from "./visual/holograma";
export type { EstadoVisual };

export interface Aviso { id: number; titulo: string; texto: string; tipo?: "lembrete" | "erro" }

export type Modo = "normal" | "tv";

export interface Fonte {
  titulo?: string;
  url?: string;
  acervo?: boolean;
  caminho?: string;
  tipo?: "acervo" | "obsidian" | "web";
}

/** Eventos que o servidor manda durante uma resposta (NDJSON em /api/conversa e SSE em /api/eventos). */
export type Evento = (
  | { tipo: "conversa"; titulo?: string }
  | { tipo: "usuario"; texto: string; aparelho?: string; origem?: string; imagens?: string[] }
  | { tipo: "leitura"; humor: string; origem?: string }
  | { tipo: "pensamento"; texto: string; origem?: string }
  | { tipo: "corrigir"; pensamento?: string; texto?: string; origem?: string }
  | { tipo: "ferramenta"; nome: string; origem?: string }
  | { tipo: "texto"; texto: string; origem?: string }
  | { tipo: "fim"; texto?: string; fontes?: Fonte[]; titulo?: string; origem?: string }
  | { tipo: "erro"; erro: string; origem?: string }
  | { tipo: "nova"; origem?: string }
  | { tipo: "lembrete"; id: string; texto: string; quando: string; origem?: string }
) & { origem?: string; conversa?: string };

export interface ResumoConversa {
  id: string;
  titulo: string;
  criada: string;
  atualizada: string;
  aparelho: string;
  mensagens: number;
}

export interface Mensagem {
  id: number;
  papel: "usuario" | "astra";
  texto: string;
  imagens?: string[];
  aparelho?: string;
  etiquetas: { texto: string; ferramenta?: boolean }[];
  pensamento: string;
  fontes: Fonte[];
  digitando: boolean;
  erro: boolean;
}

export interface Estado {
  nome: string;
  versao: string;
  modelo: string;
  memoria_trechos: number;
  acervo_arquivos: number;
  acervo_trechos: number;
  acervo_pendentes: number;
  acervo_pasta: string;
  sincronizando: boolean;
  aparelhos_conectados: number;
}

export interface ArquivoAcervo {
  caminho: string;
  tamanho: number;
  trechos: number;
  indexado: boolean;
  aviso?: string;
}

/** Mensagem como o servidor guarda na conversa (/api/conversas/:id). */
export interface MsgSalva { role: string; content: string; imagens?: string[] }
