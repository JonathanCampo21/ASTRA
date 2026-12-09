// ASTRA — interface local. Sem bibliotecas externas: funciona 100% offline.
"use strict";

const $ = (s) => document.querySelector(s);
const corpo = document.body;
const HUMORES = {
  alegre: "animada com você", neutro: "", curioso: "curiosa junto com você",
  brincalhao: "no clima da brincadeira", triste: "com cuidado e carinho",
  ansioso: "com calma, passo a passo", irritado: "direto ao ponto", cansado: "breve e objetiva",
};
const FERRAMENTAS = {
  buscar_web: "pesquisando na internet", ler_pagina: "lendo uma página", aprender_sobre: "estudando o assunto",
  consultar_memoria: "consultando a memória", buscar_acervo: "procurando no seu acervo",
  listar_acervo: "olhando o acervo", guardar_no_acervo: "guardando no acervo", lembrar: "anotando sobre você",
  calcular: "calculando", data_hora: "vendo a hora", ler_arquivo: "lendo um arquivo",
  escrever_arquivo: "salvando um arquivo", executar_python: "executando código",
};

let senha = localStorage.getItem("astra-senha") || "";
let vozLigada = localStorage.getItem("astra-voz") === "1";
let ocupada = false;

// ---------------------------------------------------------------- API
async function api(caminho, opcoes = {}) {
  opcoes.headers = { ...(opcoes.headers || {}), "x-astra-senha": senha };
  const r = await fetch(caminho, opcoes);
  if (r.status === 401) { await pedirSenha(); return api(caminho, opcoes); }
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch {}
    throw new Error(msg);
  }
  return r;
}
const json = async (c, o) => (await api(c, o)).json();

function pedirSenha() {
  return new Promise((ok) => {
    const dlg = $("#dlg-senha");
    $("#form-senha").onsubmit = () => {
      senha = $("#senha").value;
      localStorage.setItem("astra-senha", senha);
      ok();
    };
    dlg.showModal();
  });
}

// ---------------------------------------------------------------- estado visual
function definirEstado(estado, texto) {
  corpo.dataset.estado = estado;
  $("#estado-texto").textContent = texto;
}
function definirHumor(humor) {
  corpo.dataset.humor = humor || "neutro";
  const frase = HUMORES[humor];
  $("#humor-texto").textContent = frase ? `Percebi seu humor: ${humor.replace("brincalhao", "brincalhão")} · ${frase}` : "";
}
let decaimento;
function pulsarOrbe(forca = 0.06) {
  const orbe = $("#orbe");
  orbe.style.setProperty("--escala", (1 + Math.min(forca, 0.12)).toFixed(3));
  clearTimeout(decaimento);
  decaimento = setTimeout(() => orbe.style.setProperty("--escala", "1"), 110);
}

// ---------------------------------------------------------------- markdown (seguro)
function escapar(t) {
  return t.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function inline(t) {
  return t
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/\[(\d{1,2})\]/g, '<a class="cita" href="#" data-n="$1">$1</a>');
}
function markdown(texto) {
  const blocos = [];
  texto = escapar(texto).replace(/```[\w-]*\n?([\s\S]*?)(```|$)/g, (_, codigo) => {
    blocos.push(`<pre><code>${codigo.replace(/\n$/, "")}</code></pre>`);
    return `\u0000${blocos.length - 1}\u0000`;
  });
  const html = [];
  let lista = null;
  const fecharLista = () => { if (lista) { html.push(`</${lista}>`); lista = null; } };
  let paragrafo = [];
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
      html.push(`<li>${inline((item || num)[1])}</li>`);
    } else if (!linha.trim()) { fecharParagrafo(); fecharLista(); }
    else { fecharLista(); paragrafo.push(linha); }
  }
  fecharParagrafo(); fecharLista();
  return html.join("").replace(/\u0000(\d+)\u0000/g, (_, i) => blocos[+i]);
}

// ---------------------------------------------------------------- mensagens
const lista = $("#mensagens");
function rolar() { lista.scrollTop = lista.scrollHeight; }
function sumirBoasVindas() { $("#boas-vindas")?.remove(); }

function addUsuario(texto) {
  sumirBoasVindas();
  const d = document.createElement("div");
  d.className = "msg usuario";
  d.textContent = texto;
  lista.append(d);
  rolar();
}
function addAstra(textoInicial = "") {
  sumirBoasVindas();
  const d = document.createElement("div");
  d.className = "msg astra";
  d.innerHTML = '<div class="etiquetas"></div><div class="corpo"></div>';
  d.querySelector(".corpo").innerHTML = markdown(textoInicial);
  lista.append(d);
  rolar();
  return d;
}
function etiqueta(msg, texto, classe = "") {
  const e = document.createElement("span");
  e.className = `etiqueta ${classe}`;
  e.textContent = texto;
  msg.querySelector(".etiquetas").append(e);
}
function mostrarFontes(msg, fontes) {
  if (!fontes?.length) return;
  const div = document.createElement("div");
  div.className = "fontes";
  const itens = fontes.map((f, i) => {
    const href = f.acervo ? `/api/acervo/arquivo?caminho=${encodeURIComponent(f.caminho)}&senha=${encodeURIComponent(senha)}` : f.url;
    const tipo = f.acervo ? "acervo" : "web";
    return `<li id="f-${i + 1}"><span class="tipo">${tipo}</span><a href="${escapar(href)}" target="_blank" rel="noopener">${escapar(f.titulo || f.url)}</a></li>`;
  }).join("");
  div.innerHTML = `Fontes:<ol>${itens}</ol>`;
  msg.append(div);
  msg.querySelectorAll(".cita").forEach((a) => {
    const f = fontes[+a.dataset.n - 1];
    if (f) { a.title = f.titulo; a.onclick = (e) => { e.preventDefault(); div.querySelectorAll("a")[+a.dataset.n - 1]?.click(); }; }
  });
}

// ---------------------------------------------------------------- conversa
async function enviar(texto) {
  if (ocupada || !texto.trim()) return;
  ocupada = true;
  $("#btn-enviar").disabled = true;
  window.speechSynthesis?.cancel();
  addUsuario(texto);
  const msg = addAstra();
  msg.classList.add("digitando");
  const corpoMsg = msg.querySelector(".corpo");
  let resposta = "", pensamento = "", detalhes = null;
  definirEstado("pensando", "Pensando…");

  try {
    const r = await api("/api/conversa", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mensagem: texto }),
    });
    const leitor = r.body.getReader();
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
        if (!linha) continue;
        const ev = JSON.parse(linha);
        if (ev.tipo === "leitura") {
          definirHumor(ev.humor);
          if (ev.humor !== "neutro") etiqueta(msg, `humor: ${ev.humor.replace("brincalhao", "brincalhão")}`);
        } else if (ev.tipo === "pensamento") {
          pensamento += ev.texto;
          if (!detalhes) {
            detalhes = document.createElement("details");
            detalhes.className = "raciocinio";
            detalhes.innerHTML = "<summary>💭 raciocínio</summary><pre></pre>";
            msg.insertBefore(detalhes, corpoMsg);
          }
          detalhes.querySelector("pre").textContent = pensamento;
          pulsarOrbe(0.02);
        } else if (ev.tipo === "ferramenta") {
          definirEstado("ferramenta", (FERRAMENTAS[ev.nome] || `usando ${ev.nome}`) + "…");
          etiqueta(msg, FERRAMENTAS[ev.nome] || ev.nome, "ferramenta");
        } else if (ev.tipo === "texto") {
          if (corpo.dataset.estado !== "falando") definirEstado("falando", "Respondendo…");
          resposta += ev.texto;
          corpoMsg.innerHTML = markdown(resposta);
          pulsarOrbe(0.015 * Math.min(ev.texto.length, 6));
          rolar();
        } else if (ev.tipo === "fim") {
          resposta = ev.texto || resposta;
          corpoMsg.innerHTML = markdown(resposta || "_(sem resposta)_");
          mostrarFontes(msg, ev.fontes);
        } else if (ev.tipo === "erro") {
          throw new Error(ev.erro);
        }
      }
    }
    msg.classList.remove("digitando");
    if (vozLigada && resposta) falar(resposta);
    else definirEstado("parada", "Pronta para conversar");
  } catch (e) {
    msg.classList.remove("digitando");
    msg.classList.add("erro");
    corpoMsg.innerHTML = markdown(`**Não consegui responder.** ${e.message}`);
    definirEstado("erro", "Algo deu errado");
    setTimeout(() => definirEstado("parada", "Pronta para conversar"), 4000);
  } finally {
    ocupada = false;
    $("#btn-enviar").disabled = false;
    rolar();
    atualizarStatus();
  }
}

// ---------------------------------------------------------------- voz (do próprio sistema, offline)
function vozPtBr() {
  const vozes = speechSynthesis.getVoices();
  return vozes.find((v) => /pt[-_]BR/i.test(v.lang) && /Francisca|Maria|Thalita|Luciana|Google/i.test(v.name))
    || vozes.find((v) => /pt[-_]BR/i.test(v.lang)) || vozes.find((v) => /^pt/i.test(v.lang));
}
function falar(texto) {
  if (!("speechSynthesis" in window)) return definirEstado("parada", "Pronta para conversar");
  const limpo = texto.replace(/```[\s\S]*?```/g, " (trecho de código) ").replace(/\[\d+\]/g, "")
    .replace(/[*_#`>]/g, "").replace(/\((https?:[^)]+)\)/g, "");
  const u = new SpeechSynthesisUtterance(limpo);
  u.lang = "pt-BR";
  const v = vozPtBr();
  if (v) u.voice = v;
  u.rate = 1.05;
  u.onstart = () => definirEstado("falando", "Falando…");
  u.onboundary = () => pulsarOrbe(0.07);
  u.onend = u.onerror = () => definirEstado("parada", "Pronta para conversar");
  speechSynthesis.speak(u);
}
function atualizarBotaoVoz() {
  $("#btn-voz").setAttribute("aria-pressed", String(vozLigada));
  $("#btn-voz").textContent = vozLigada ? "🔊 Voz" : "🔈 Voz";
}

// ---------------------------------------------------------------- status
async function atualizarStatus() {
  try {
    const s = await json("/api/estado");
    $("#nome").textContent = s.nome;
    $("#nome-boas-vindas") && ($("#nome-boas-vindas").textContent = s.nome);
    document.title = s.nome;
    const sync = s.sincronizando ? " · sincronizando acervo…" : "";
    $("#status").textContent = `modelo ${s.modelo} · ${s.acervo_arquivos} arquivos no acervo · ` +
      `${s.memoria_trechos} trechos aprendidos da internet${sync}`;
    $("#acervo-pasta").textContent = `Pasta: ${s.acervo_pasta}`;
    $("#acervo-resumo").textContent = s.sincronizando ? "sincronizando…" :
      `${s.acervo_arquivos} arquivos · ${trechos(s.acervo_trechos)}` + (s.acervo_pendentes ? ` · ${s.acervo_pendentes} pendentes` : "");
    return s;
  } catch (e) {
    $("#status").textContent = `sem conexão com o servidor (${e.message})`;
  }
}

// ---------------------------------------------------------------- acervo
const trechos = (n) => `${n} ${n === 1 ? "trecho" : "trechos"}`;
function tamanho(b) {
  return b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(0)} KB` : `${(b / 1048576).toFixed(1)} MB`;
}
async function carregarAcervo() {
  const itens = await json("/api/acervo");
  const ul = $("#lista-arquivos");
  ul.innerHTML = itens.length ? "" : '<li class="vazio">Nenhum arquivo ainda. Arraste alguns aqui em cima.</li>';
  for (const a of itens) {
    const li = document.createElement("li");
    const href = `/api/acervo/arquivo?caminho=${encodeURIComponent(a.caminho)}&senha=${encodeURIComponent(senha)}`;
    li.innerHTML = `<span>📄</span><a class="nome" target="_blank" rel="noopener"></a>` +
      `<span class="info ${a.indexado ? "" : "pendente"}">${a.indexado ? trechos(a.trechos) : "pendente"} · ${tamanho(a.tamanho)}</span>` +
      `<button title="Apagar do acervo">🗑</button>`;
    li.querySelector(".nome").textContent = a.caminho;
    li.querySelector(".nome").href = href;
    li.querySelector("button").onclick = async () => {
      if (!confirm(`Apagar "${a.caminho}" do acervo? O arquivo será removido da pasta.`)) return;
      await api(`/api/acervo?caminho=${encodeURIComponent(a.caminho)}`, { method: "DELETE" });
      carregarAcervo(); atualizarStatus();
    };
    ul.append(li);
  }
}
async function enviarArquivos(arquivos) {
  if (!arquivos.length) return;
  const fd = new FormData();
  for (const a of arquivos) fd.append("arquivos", a);
  $("#acervo-resumo").textContent = `enviando ${arquivos.length} arquivo(s) e lendo…`;
  try {
    const r = await json("/api/acervo", { method: "POST", body: fd });
    if (r.erros.length) alert("Alguns arquivos não entraram:\n\n" + r.erros.join("\n"));
  } catch (e) { alert("Erro ao enviar: " + e.message); }
  carregarAcervo(); atualizarStatus();
}
async function buscarAcervo(q) {
  const div = $("#resultados-busca");
  if (!q.trim()) { div.innerHTML = ""; return; }
  const r = await json(`/api/acervo/buscar?q=${encodeURIComponent(q)}&k=5`);
  div.innerHTML = r.length ? "" : '<p class="vazio">Nada encontrado.</p>';
  for (const t of r) {
    const d = document.createElement("div");
    d.className = "resultado";
    d.innerHTML = "<strong></strong><p></p>";
    d.querySelector("strong").textContent = t.caminho;
    d.querySelector("p").textContent = t.texto;
    div.append(d);
  }
}
function abrirAcervo(abrir) {
  $("#painel-acervo").hidden = !abrir;
  $("#btn-acervo").setAttribute("aria-expanded", String(abrir));
  if (abrir) { carregarAcervo(); atualizarStatus(); }
}

// ---------------------------------------------------------------- estrelas do fundo
function estrelas() {
  const c = $("#estrelas"), g = c.getContext("2d");
  const reduzir = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let pts = [];
  function montar() {
    c.width = innerWidth * devicePixelRatio; c.height = innerHeight * devicePixelRatio;
    pts = Array.from({ length: Math.round(innerWidth * innerHeight / 6000) }, () => ({
      x: Math.random() * c.width, y: Math.random() * c.height,
      r: Math.random() * 1.2 * devicePixelRatio + 0.2, f: Math.random() * Math.PI * 2, v: 0.004 + Math.random() * 0.01,
    }));
  }
  function desenhar() {
    g.clearRect(0, 0, c.width, c.height);
    for (const p of pts) {
      p.f += p.v;
      g.globalAlpha = 0.25 + 0.55 * (0.5 + 0.5 * Math.sin(p.f));
      g.fillStyle = "#cfd8ff";
      g.beginPath(); g.arc(p.x, p.y, p.r, 0, Math.PI * 2); g.fill();
    }
    if (!reduzir) requestAnimationFrame(desenhar);
  }
  montar(); desenhar();
  addEventListener("resize", () => { montar(); if (reduzir) desenhar(); });
}

// ---------------------------------------------------------------- início
async function iniciar() {
  estrelas();
  atualizarBotaoVoz();
  const info = await (await fetch("/api/info")).json();
  if (info.precisa_senha && !senha) await pedirSenha();
  const s = await atualizarStatus();
  for (const m of await json("/api/historico")) {
    if (m.role === "user") addUsuario(m.content); else addAstra(m.content);
  }
  if (s?.sincronizando) {
    const t = setInterval(async () => { const e = await atualizarStatus(); if (!e?.sincronizando) clearInterval(t); }, 2500);
  }
}

const caixa = $("#texto");
$("#form").onsubmit = (e) => { e.preventDefault(); const t = caixa.value; caixa.value = ""; caixa.style.height = ""; enviar(t); };
caixa.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#form").requestSubmit(); }
});
caixa.addEventListener("input", () => { caixa.style.height = "auto"; caixa.style.height = caixa.scrollHeight + "px"; });
document.querySelectorAll(".sugestao").forEach((b) => (b.onclick = () => enviar(b.textContent)));
$("#btn-nova").onclick = async () => {
  await api("/api/nova", { method: "POST" });
  speechSynthesis?.cancel();
  location.reload();
};
$("#btn-voz").onclick = () => {
  vozLigada = !vozLigada;
  localStorage.setItem("astra-voz", vozLigada ? "1" : "0");
  if (!vozLigada) speechSynthesis?.cancel();
  atualizarBotaoVoz();
};
$("#btn-acervo").onclick = () => abrirAcervo($("#painel-acervo").hidden);
$("#btn-fechar-acervo").onclick = () => abrirAcervo(false);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") abrirAcervo(false); });
$("#arquivo").onchange = (e) => { enviarArquivos([...e.target.files]); e.target.value = ""; };
const soltar = $("#soltar");
["dragenter", "dragover"].forEach((t) => soltar.addEventListener(t, (e) => { e.preventDefault(); soltar.classList.add("ativo"); }));
["dragleave", "drop"].forEach((t) => soltar.addEventListener(t, (e) => { e.preventDefault(); soltar.classList.remove("ativo"); }));
soltar.addEventListener("drop", (e) => enviarArquivos([...e.dataTransfer.files]));
let tempoBusca;
$("#busca").addEventListener("input", (e) => { clearTimeout(tempoBusca); tempoBusca = setTimeout(() => buscarAcervo(e.target.value), 350); });
$("#form-busca").onsubmit = (e) => { e.preventDefault(); buscarAcervo($("#busca").value); };
$("#btn-sync").onclick = async () => {
  await json("/api/acervo/sincronizar", { method: "POST" });
  const t = setInterval(async () => {
    const s = await atualizarStatus();
    if (!s?.sincronizando) { clearInterval(t); carregarAcervo(); }
  }, 1500);
};
if ("speechSynthesis" in window) speechSynthesis.onvoiceschanged = () => {};

iniciar();
