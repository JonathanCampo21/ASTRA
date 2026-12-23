// Estado da conversa: lista de mensagens e como cada evento do servidor muda uma resposta.
import type { Evento, Mensagem } from "./tipos";

export const FERRAMENTAS: Record<string, string> = {
  buscar_web: "pesquisando na internet", ler_pagina: "lendo uma página", aprender_sobre: "estudando o assunto",
  consultar_memoria: "consultando a memória", buscar_acervo: "procurando na sua NAS",
  listar_acervo: "olhando a NAS", guardar_no_acervo: "guardando na NAS", lembrar: "anotando sobre você",
  calcular: "calculando", clima: "vendo o clima", data_hora: "vendo a hora", ler_arquivo: "lendo um arquivo",
  escrever_arquivo: "salvando um arquivo", executar_python: "executando código",
  criar_lembrete: "criando o lembrete", listar_lembretes: "vendo seus lembretes", cancelar_lembrete: "cancelando o lembrete",
  buscar_notas: "procurando no Obsidian", ler_nota: "lendo a nota", criar_nota: "criando uma nota",
  anexar_nota: "escrevendo na nota", abrir_programa: "abrindo o programa", abrir_site: "abrindo o site",
  midia: "controlando a música", bloquear_pc: "bloqueando o PC", noticias: "lendo as notícias",
  resumo_do_dia: "montando o resumo do dia", ler_imagem: "olhando a imagem", converter_imagem: "convertendo a imagem",
  notas_por_tag: "procurando a tag no Obsidian", notas_que_citam: "seguindo os links das notas",
  procurar_arquivo: "procurando o arquivo", mover_arquivo: "organizando os arquivos", claude: "chamando o Claude",
};

let proximoId = 1;
export function novaMensagem(papel: Mensagem["papel"], texto = "", extra: Partial<Mensagem> = {}): Mensagem {
  return { id: proximoId++, papel, texto, etiquetas: [], pensamento: "", fontes: [], digitando: false, erro: false, ...extra };
}

export type Acao =
  | { tipo: "adicionar"; mensagens: Mensagem[] }
  | { tipo: "trocar"; mensagens: Mensagem[] }
  | { tipo: "prefixar"; mensagens: Mensagem[] }
  | { tipo: "evento"; id: number; ev: Evento };

/** Aplica um evento do servidor à resposta `id`. */
function aplicar(m: Mensagem, ev: Evento): Mensagem {
  switch (ev.tipo) {
    case "leitura":
      return ev.humor && ev.humor !== "neutro"
        ? { ...m, etiquetas: [...m.etiquetas, { texto: `humor: ${ev.humor.replace("brincalhao", "brincalhão")}` }] } : m;
    case "pensamento":
      return { ...m, pensamento: m.pensamento + ev.texto };
    case "corrigir": // o modelo escreveu o rascunho sem avisar: vai para o "raciocínio" e a resposta recomeça
      return { ...m, pensamento: ev.pensamento || "", texto: ev.texto || "" };
    case "ferramenta":
      return { ...m, etiquetas: [...m.etiquetas, { texto: FERRAMENTAS[ev.nome] || ev.nome, ferramenta: true }] };
    case "texto":
      return { ...m, texto: m.texto + ev.texto };
    case "fim": // humor e ferramentas só aparecem enquanto ela pensa
      return { ...m, texto: ev.texto || m.texto || "_(sem resposta)_", fontes: ev.fontes || [], autor: ev.autor, digitando: false, etiquetas: [] };
    case "erro":
      return { ...m, texto: `**Não consegui responder.** ${ev.erro}`, digitando: false, erro: true, etiquetas: [] };
    default:
      return m;
  }
}

export function conversa(estado: Mensagem[], acao: Acao): Mensagem[] {
  if (acao.tipo === "adicionar") return [...estado, ...acao.mensagens];
  if (acao.tipo === "trocar") return acao.mensagens;
  if (acao.tipo === "prefixar") return [...acao.mensagens, ...estado];
  return estado.map((m) => (m.id === acao.id ? aplicar(m, acao.ev) : m));
}
