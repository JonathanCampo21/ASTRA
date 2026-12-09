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
