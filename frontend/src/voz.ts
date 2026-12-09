// Voz da ASTRA. Primeiro tenta a voz natural (neural) que o PC gera em /api/falar; sem internet,
// usa a voz do próprio aparelho, escolhendo a mais natural que ele tiver.
import { limpar } from "./markdown";
import { api } from "./api";

export const temVoz = "speechSynthesis" in window;

// ---------------------------------------------------------------- voz do aparelho (reserva)
function vozDoAparelho() {
  const vozes = speechSynthesis.getVoices().filter((v) => /^pt/i.test(v.lang));
  const nota = (v: SpeechSynthesisVoice) =>
    (/pt[-_]BR/i.test(v.lang) ? 10 : 0) + (/natural|online|neural/i.test(v.name) ? 8 : 0) +
    (/Francisca|Thalita|Luciana|Google/i.test(v.name) ? 4 : 0) + (v.localService ? 0 : 1);
  return vozes.sort((a, b) => nota(b) - nota(a))[0];
}
if (temVoz) speechSynthesis.onvoiceschanged = () => {};

function falarNoAparelho(texto: string, ao: Callbacks, geracao: number) {
  if (!temVoz) { ao.fim?.(); return; }
  const u = new SpeechSynthesisUtterance(texto);
  u.lang = "pt-BR";
  const v = vozDoAparelho();
  if (v) u.voice = v;
  u.rate = 1.02;
  u.onstart = () => { if (geracao === atual) ao.inicio?.(); };
  u.onboundary = () => ao.palavra?.();
  u.onend = u.onerror = () => { if (geracao === atual) ao.fim?.(); };
  speechSynthesis.speak(u);
}

// ---------------------------------------------------------------- voz natural
type Callbacks = { inicio?: () => void; palavra?: () => void; fim?: () => void };

const tocador = new Audio();
tocador.preload = "auto";
let atual = 0;                 // cada fala nova invalida a anterior
let naturalFalhouEm = 0;       // sem internet: tenta de novo depois de alguns minutos
let pulso: ReturnType<typeof setInterval> | undefined;

/** Divide em pedaços por frase: o primeiro é curto para ela começar a falar logo. */
export function dividir(texto: string): string[] {
  const frases = texto.match(/[^.!?…\n]+[.!?…]*[\s\n]*/g)?.map((f) => f.trim()).filter(Boolean) || [];
  const partes: string[] = [];
  let parte = "";
  for (const f of frases) {
    const limite = partes.length === 0 ? 140 : 380;
    if (parte && parte.length + f.length > limite) { partes.push(parte); parte = ""; }
    parte = parte ? `${parte}\n${f}` : f;
  }
  if (parte) partes.push(parte);
  return partes;
}

async function baixar(texto: string): Promise<string> {
  const r = await api("/api/falar", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ texto }) });
  const audio = await r.blob();
  if (!audio.size) throw new Error("áudio vazio");
  return URL.createObjectURL(audio);
}

function tocar(url: string, geracao: number, ao: Callbacks): Promise<void> {
  return new Promise((ok) => {
    if (geracao !== atual) return ok();
    tocador.src = url;
    const acabou = () => { clearInterval(pulso); tocador.onended = tocador.onerror = null; URL.revokeObjectURL(url); ok(); };
    tocador.onended = acabou;
    tocador.onerror = acabou;
    tocador.play().then(() => {
      clearInterval(pulso);
      pulso = setInterval(() => { if (!tocador.paused) ao.palavra?.(); }, 160);
    }).catch(acabou);
  });
}

async function falarNatural(partes: string[], ao: Callbacks, geracao: number) {
  let proxima = baixar(partes[0]);
  for (let i = 0; i < partes.length; i++) {
    const url = await proxima;                         // se a primeira falhar, quem chamou usa a voz do aparelho
    if (geracao !== atual) { URL.revokeObjectURL(url); return; }
    proxima = i + 1 < partes.length ? baixar(partes[i + 1]) : Promise.resolve("");
    proxima.catch(() => {});                           // erro no meio: para ali mesmo
    if (i === 0) ao.inicio?.();
    await tocar(url, geracao, ao);
    if (i + 1 < partes.length) {
      try { await proxima; } catch { break; }
    }
  }
  if (geracao === atual) ao.fim?.();
}

// ---------------------------------------------------------------- uso
export function calar() {
  atual++;
  clearInterval(pulso);
  tocador.pause();
  if (temVoz) speechSynthesis.cancel();
}

/** Libera o áudio no celular e na TV (precisa acontecer dentro de um toque/clique). */
export function liberarAudio() {
  if (temVoz) speechSynthesis.speak(new SpeechSynthesisUtterance(""));
  // um instante de silêncio "destrava" o tocador no iPhone para as falas que vêm depois
  const taxa = 8000, n = 400, buf = new ArrayBuffer(44 + n * 2), d = new DataView(buf);
  const escrever = (o: number, s: string) => [...s].forEach((c, i) => d.setUint8(o + i, c.charCodeAt(0)));
  escrever(0, "RIFF"); d.setUint32(4, 36 + n * 2, true); escrever(8, "WAVEfmt "); d.setUint32(16, 16, true);
  d.setUint16(20, 1, true); d.setUint16(22, 1, true); d.setUint32(24, taxa, true); d.setUint32(28, taxa * 2, true);
  d.setUint16(32, 2, true); d.setUint16(34, 16, true); escrever(36, "data"); d.setUint32(40, n * 2, true);
  if (tocador.paused) {
    tocador.src = URL.createObjectURL(new Blob([buf], { type: "audio/wav" }));
    tocador.play().catch(() => {});
  }
}

export function falar(texto: string, ao: Callbacks = {}) {
  calar();
  const geracao = atual;
  const limpo = limpar(texto).replace(/```[\s\S]*?```/g, " ").replace(/[*_#`>]/g, "")
    .replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, "$1").replace(/https?:\/\/\S+/g, "").trim();
  if (!limpo) { ao.fim?.(); return; }
  if (Date.now() - naturalFalhouEm < 5 * 60_000) { falarNoAparelho(limpo, ao, geracao); return; }
  const partes = dividir(limpo);
  if (!partes.length) { falarNoAparelho(limpo, ao, geracao); return; }
  falarNatural(partes, ao, geracao).catch(() => {
    naturalFalhouEm = Date.now();
    if (geracao === atual) falarNoAparelho(limpo, ao, geracao);
  });
}

export async function copiarTexto(texto: string) {
  if (navigator.clipboard && isSecureContext) {
    try { return await navigator.clipboard.writeText(texto); } catch { /* sem permissão: usa o jeito antigo */ }
  }
  const t = document.createElement("textarea"); // fora do localhost (http na rede) o clipboard moderno não existe
  t.value = texto; t.style.position = "fixed"; t.style.opacity = "0";
  document.body.append(t); t.select(); document.execCommand("copy"); t.remove();
}
