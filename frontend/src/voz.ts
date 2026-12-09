// Voz do próprio sistema (offline): lê as respostas em português.
import { limpar } from "./markdown";

export const temVoz = "speechSynthesis" in window;

function vozPtBr() {
  const vozes = speechSynthesis.getVoices();
  return vozes.find((v) => /pt[-_]BR/i.test(v.lang) && /Francisca|Maria|Thalita|Luciana|Google/i.test(v.name))
    || vozes.find((v) => /pt[-_]BR/i.test(v.lang)) || vozes.find((v) => /^pt/i.test(v.lang));
}
if (temVoz) speechSynthesis.onvoiceschanged = () => {};

export function calar() { if (temVoz) speechSynthesis.cancel(); }

/** Libera o áudio no celular e na TV (precisa acontecer dentro de um clique). */
export function liberarAudio() { if (temVoz) speechSynthesis.speak(new SpeechSynthesisUtterance("")); }

export function falar(texto: string, ao: { inicio?: () => void; palavra?: () => void; fim?: () => void } = {}) {
  if (!temVoz) { ao.fim?.(); return; }
  const limpo = limpar(texto).replace(/```[\s\S]*?```/g, " (trecho de código) ").replace(/\[\d+\]/g, "")
    .replace(/[*_#`>]/g, "").replace(/\((https?:[^)]+)\)/g, "");
  const u = new SpeechSynthesisUtterance(limpo);
  u.lang = "pt-BR";
  const v = vozPtBr();
  if (v) u.voice = v;
  u.rate = 1.05;
  u.onstart = () => ao.inicio?.();
  u.onboundary = () => ao.palavra?.();
  u.onend = u.onerror = () => ao.fim?.();
  speechSynthesis.speak(u);
}

export async function copiarTexto(texto: string) {
  if (navigator.clipboard && isSecureContext) {
    try { return await navigator.clipboard.writeText(texto); } catch { /* sem permissão: usa o jeito antigo */ }
  }
  const t = document.createElement("textarea"); // fora do localhost (http na rede) o clipboard moderno não existe
  t.value = texto; t.style.position = "fixed"; t.style.opacity = "0";
  document.body.append(t); t.select(); document.execCommand("copy"); t.remove();
}
