// Markdown simples e seguro: escapa todo o HTML antes de formatar.

export function escapar(t: string) {
  return t.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}
function inline(t: string) {
  return t
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    ;
}
const EMOJI = /(\p{Extended_Pictographic}|\p{Regional_Indicator})(\uFE0F|\u200D|\p{Extended_Pictographic}|[\u{1F3FB}-\u{1F3FF}])*/gu;

/** Texto como ela deve aparecer: sem marcas de citação [1], sem emojis e sem assinatura no fim. */
export function limpar(texto: string) {
  return texto
    .replace(/\s?\[\d{1,2}\](?!\()/g, "")
    .replace(EMOJI, "")
    .replace(/\n+\s*[—–-]\s*(a\s+)?astra\.?\s*$/i, "")
    .replace(/[ \t]+([.,!?;:])/g, "$1")
    .replace(/[ \t]{2,}/g, " ")
    .replace(/[ \t]+$/gm, "")
    .trim();
}
export function markdown(texto: string) {
  const blocos: string[] = [];
  texto = escapar(limpar(texto)).replace(/```[\w-]*\n?([\s\S]*?)(```|$)/g, (_, codigo: string) => {
    blocos.push(`<pre><code>${codigo.replace(/\n$/, "")}</code></pre>`);
    return `\u0000${blocos.length - 1}\u0000`;
  });
  const html: string[] = [];
  let lista: "ul" | "ol" | null = null;
  const fecharLista = () => { if (lista) { html.push(`</${lista}>`); lista = null; } };
  let paragrafo: string[] = [];
  const fecharParagrafo = () => { if (paragrafo.length) { html.push(`<p>${inline(paragrafo.join("<br>"))}</p>`); paragrafo = []; } };
  for (const linha of texto.split("\n")) {
    const bloco = linha.match(/^\u0000(\d+)\u0000$/);
    const titulo = linha.match(/^(#{1,4})\s+(.*)/);
    const item = linha.match(/^\s*[-*•]\s+(.*)/);
    const num = linha.match(/^\s*\d+[.)]\s+(.*)/);
    if (bloco) { fecharParagrafo(); fecharLista(); html.push(blocos[+bloco[1]]); }
    else if (titulo) { fecharParagrafo(); fecharLista(); html.push(`<h4>${inline(titulo[2])}</h4>`); }
    else if (item || num) {
      fecharParagrafo();
      const tipo = item ? "ul" : "ol";
      if (lista !== tipo) { fecharLista(); html.push(`<${tipo}>`); lista = tipo; }
      html.push(`<li>${inline((item || num)![1])}</li>`);
    } else if (!linha.trim()) { fecharParagrafo(); fecharLista(); }
    else { fecharLista(); paragrafo.push(linha); }
  }
  fecharParagrafo(); fecharLista();
  return html.join("").replace(/\u0000(\d+)\u0000/g, (_, i: string) => blocos[+i]);
}
