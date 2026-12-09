// Reconhecimento de voz do navegador (Chrome, Edge, Safari e Android). Fora do localhost só funciona em HTTPS.

type Reconhecedor = {
  lang: string; interimResults: boolean; continuous: boolean;
  onresult: ((e: { resultIndex: number; results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void; stop(): void; abort(): void;
};
const w = window as unknown as { SpeechRecognition?: new () => Reconhecedor; webkitSpeechRecognition?: new () => Reconhecedor };
const Classe = w.SpeechRecognition || w.webkitSpeechRecognition;

/** O navegador sabe ouvir? (no Firefox não sabe) */
export const temMicrofone = !!Classe;

export const ERROS_MICROFONE: Record<string, string> = {
  "not-allowed": isSecureContext
    ? "O navegador bloqueou o microfone. Libere no cadeado ao lado do endereço."
    : "Neste endereço (http) o navegador não libera o microfone. No PC use localhost; no celular, o acesso pelo Tailscale (https).",
  "service-not-allowed": "O navegador não liberou o reconhecimento de voz.",
  "audio-capture": "Não achei nenhum microfone.",
  network: "O reconhecimento de voz do navegador precisa de internet.",
};

/** Ouve uma frase. Devolve uma função que para de ouvir. */
export function ouvir(ao: { parcial?: (t: string) => void; final: (t: string) => void; erro?: (codigo: string) => void; fim?: () => void }) {
  if (!Classe) { ao.erro?.("sem-suporte"); return () => {}; }
  const r = new Classe();
  r.lang = "pt-BR";
  r.interimResults = true;
  r.continuous = false; // termina sozinho quando a pessoa para de falar
  let texto = "";
  let entregue = false;
  r.onresult = (e) => {
    let parcial = "";
    texto = "";
    for (let i = 0; i < e.results.length; i++) {
      const trecho = e.results[i][0].transcript;
      if (e.results[i].isFinal) texto += trecho; else parcial += trecho;
    }
    ao.parcial?.((texto + parcial).trim());
  };
  r.onerror = (e) => { if (e.error !== "no-speech" && e.error !== "aborted") ao.erro?.(e.error); };
  r.onend = () => {
    if (!entregue && texto.trim()) { entregue = true; ao.final(texto.trim()); }
    ao.fim?.();
  };
  try { r.start(); } catch { ao.erro?.("ocupado"); ao.fim?.(); }
  return () => { entregue = true; try { r.abort(); } catch { /* já parou */ } };
}

/** Avisos do sistema (aparecem mesmo com a aba em segundo plano). */
export function pedirNotificacoes() {
  if ("Notification" in window && Notification.permission === "default") Notification.requestPermission().catch(() => {});
}
export function notificar(titulo: string, texto: string) {
  if (!("Notification" in window) || Notification.permission !== "granted") return;
  const opcoes = { body: texto, icon: "/web/icones/icone-192.png", tag: titulo + texto };
  try { new Notification(titulo, opcoes); } catch { // no Android só pelo service worker
    navigator.serviceWorker?.getRegistration().then((r) => r?.showNotification(titulo, opcoes)).catch(() => {});
  }
}
