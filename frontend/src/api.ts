// Conversa com o servidor da ASTRA (Python/FastAPI). Cuida da senha e da identificação da aba.

/** Identifica esta aba, para não mostrar duas vezes o que ela mesma perguntou. */
export const CLIENTE = Math.random().toString(36).slice(2) + Date.now().toString(36);

// A senha pode chegar pelo QR code (#senha=...): guarda e tira da barra de endereço.
{
  const m = location.hash.match(/senha=([^&]+)/);
  if (m) {
    localStorage.setItem("astra-senha", decodeURIComponent(m[1]));
    history.replaceState(null, "", location.pathname + location.search);
  }
}
let senha = localStorage.getItem("astra-senha") || "";
export const senhaAtual = () => senha;
export function definirSenha(nova: string) {
  senha = nova;
  localStorage.setItem("astra-senha", nova);
}

// Quem mostra a caixa de senha é o React; a API só pede e espera.
let pedirSenhaNaTela: () => Promise<void> = async () => {};
let pedindo: Promise<void> | null = null;
export function quandoPrecisarDeSenha(fn: () => Promise<void>) { pedirSenhaNaTela = fn; }
export function pedirSenha() {
  pedindo ??= pedirSenhaNaTela().finally(() => (pedindo = null));
  return pedindo;
}

export async function api(caminho: string, opcoes: RequestInit = {}): Promise<Response> {
  const headers = { ...(opcoes.headers as Record<string, string>), "x-astra-senha": encodeURIComponent(senha), "x-astra-cliente": CLIENTE };
  const r = await fetch(caminho, { ...opcoes, headers });
  if (r.status === 401) { await pedirSenha(); return api(caminho, opcoes); }
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch { /* resposta sem JSON */ }
    throw new Error(msg);
  }
  return r;
}
export const json = async <T = unknown>(caminho: string, opcoes?: RequestInit): Promise<T> => (await api(caminho, opcoes)).json();

export const linkArquivo = (caminho: string) =>
  `/api/acervo/arquivo?caminho=${encodeURIComponent(caminho)}&senha=${encodeURIComponent(senha)}`;

const naNas = (rota: string, caminho: string, extra = "") =>
  `/api/nas/${rota}?caminho=${encodeURIComponent(caminho)}${extra}&senha=${encodeURIComponent(senha)}`;
export const linkNas = (caminho: string, baixar = false) => naNas("arquivo", caminho, baixar ? "&baixar=1" : "");
export const linkMiniatura = (caminho: string) => naNas("miniatura", caminho);

/** Envia um arquivo para a NAS avisando quantos bytes já foram (o fetch não informa o progresso). */
export function enviarParaNas(arquivo: File, pasta: string, aoAndar: (bytes: number) => void, sinal: AbortSignal): Promise<string[]> {
  return new Promise((ok, falha) => {
    const x = new XMLHttpRequest();
    x.open("POST", `/api/nas?pasta=${encodeURIComponent(pasta)}`);
    x.setRequestHeader("x-astra-senha", encodeURIComponent(senha));
    x.upload.onprogress = (e) => aoAndar(Math.min(e.loaded, arquivo.size));
    x.onload = () => {
      if (x.status !== 200) return falha(new Error(x.status === 401 ? "senha incorreta" : `o servidor recusou (${x.status})`));
      ok(JSON.parse(x.responseText).erros);
    };
    x.onerror = () => falha(new Error("a conexão caiu"));
    x.onabort = () => falha(new DOMException("cancelado", "AbortError"));
    sinal.addEventListener("abort", () => x.abort(), { once: true });
    const fd = new FormData();
    fd.append("arquivos", arquivo);
    x.send(fd);
  });
}

/** Lê a resposta em streaming (uma linha JSON por evento). */
export async function lerLinhas(r: Response, aoLer: (ev: unknown) => void) {
  const leitor = r.body!.getReader();
  const dec = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await leitor.read();
    if (done) break;
    buffer += dec.decode(value, { stream: true });
    let quebra;
    while ((quebra = buffer.indexOf("\n")) >= 0) {
      const linha = buffer.slice(0, quebra).trim();
      buffer = buffer.slice(quebra + 1);
      if (linha) aoLer(JSON.parse(linha));
    }
  }
}
