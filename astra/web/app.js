// ASTRA — interface local (computador, celular e TV). Sem bibliotecas externas: funciona offline.
"use strict";

const $ = (s) => document.querySelector(s);
const corpo = document.body;
const MODO_TV = corpo.dataset.modo === "tv";
const FERRAMENTAS = {
  buscar_web: "pesquisando na internet", ler_pagina: "lendo uma página", aprender_sobre: "estudando o assunto",
  consultar_memoria: "consultando a memória", buscar_acervo: "procurando no seu acervo",
  listar_acervo: "olhando o acervo", guardar_no_acervo: "guardando no acervo", lembrar: "anotando sobre você",
  calcular: "calculando", data_hora: "vendo a hora", ler_arquivo: "lendo um arquivo",
  escrever_arquivo: "salvando um arquivo", executar_python: "executando código",
};
const APARELHOS = { celular: "📱 pelo celular", tv: "📺 pela TV", tablet: "📱 pelo tablet", computador: "💻 pelo computador" };

// Identifica esta aba, para não mostrar duas vezes o que ela mesma perguntou.
const CLIENTE = Math.random().toString(36).slice(2) + Date.now().toString(36);

// A senha pode chegar pelo QR code (#senha=...): guarda e tira da barra de endereço.
(() => {
  const m = location.hash.match(/senha=([^&]+)/);
  if (m) {
    localStorage.setItem("astra-senha", decodeURIComponent(m[1]));
    history.replaceState(null, "", location.pathname + location.search);
  }
})();
let senha = localStorage.getItem("astra-senha") || "";
let vozLigada = localStorage.getItem(MODO_TV ? "astra-voz-tv" : "astra-voz") === "1";
let ocupada = false;

// ---------------------------------------------------------------- API
async function api(caminho, opcoes = {}) {
  opcoes.headers = { ...(opcoes.headers || {}), "x-astra-senha": encodeURIComponent(senha), "x-astra-cliente": CLIENTE };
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

let pedindoSenha = null;
function pedirSenha() {
  if (pedindoSenha) return pedindoSenha;
  pedindoSenha = new Promise((ok) => {
    const dlg = $("#dlg-senha");
    $("#form-senha").onsubmit = () => {
      senha = $("#senha").value;
      localStorage.setItem("astra-senha", senha);
      pedindoSenha = null;
      conectarEventos();
      ok();
    };
    dlg.showModal();
  });
  return pedindoSenha;
}

// ---------------------------------------------------------------- estado visual
function definirEstado(estado, texto) {
  corpo.dataset.estado = estado;
  if (window.Neural && corpo.classList.contains("com-rede")) Neural.estado(estado);
  $("#estado-texto").textContent = texto;
}
function pronta() { definirEstado("parada", MODO_TV ? "Pergunte pelo celular, pelo PC ou aqui mesmo" : "Pronta para conversar"); }
function definirHumor(humor) {
  corpo.dataset.humor = humor || "neutro";
  // o humor aparece só na cor da rede neural (sem frase embaixo dela)
}
let decaimento;
function pulsarOrbe(forca = 0.06) {
  if (window.Neural && corpo.classList.contains("com-rede")) Neural.pulso(forca);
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
function sumirBoasVindas() { $("#boas-vindas")?.remove(); corpo.classList.add("conversando"); } // a rede encolhe e sobe
function limitarNaTV() {
  if (!MODO_TV) return;
  const msgs = lista.querySelectorAll(".msg");
  for (let i = 0; i < msgs.length - 6; i++) msgs[i].remove(); // a TV mostra só o fim da conversa
}

function addUsuario(texto, aparelho = "") {
  sumirBoasVindas();
  const d = document.createElement("div");
  d.className = "msg usuario";
  d.textContent = texto;
  if (aparelho && APARELHOS[aparelho]) {
    const e = document.createElement("small");
    e.className = "origem";
    e.textContent = APARELHOS[aparelho];
    d.append(e);
  }
  lista.append(d);
  limitarNaTV();
  rolar();
}
function addAstra(textoInicial = "") {
  sumirBoasVindas();
  const d = document.createElement("div");
  d.className = "msg astra";
  d.innerHTML = '<div class="etiquetas"></div><div class="corpo"></div>';
  d.querySelector(".corpo").innerHTML = markdown(textoInicial);
  lista.append(d);
  limitarNaTV();
  rolar();
  return d;
}
const ICONE_COPIAR = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/></svg>';
const ICONE_OUVIR = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 10v4h4l5 4V6L8 10H4z"/><path d="M16.5 8.5a5 5 0 0 1 0 7"/></svg>';
function copiarTexto(texto) {
  if (navigator.clipboard && isSecureContext) return navigator.clipboard.writeText(texto);
  const t = document.createElement("textarea"); // fora do localhost (http na rede) o clipboard moderno não existe
  t.value = texto; t.style.position = "fixed"; t.style.opacity = "0";
  document.body.append(t); t.select(); document.execCommand("copy"); t.remove();
  return Promise.resolve();
}
function acoesDaResposta(msg, texto) {
  if (MODO_TV || !texto) return;
  msg.querySelector(".acoes-msg")?.remove();
  const barra = document.createElement("div");
  barra.className = "acoes-msg";
  barra.innerHTML = `<button type="button" title="Copiar resposta">${ICONE_COPIAR}<span>Copiar</span></button>`
    + `<button type="button" title="Ouvir resposta">${ICONE_OUVIR}<span>Ouvir</span></button>`;
  const [copiar, ouvir] = barra.querySelectorAll("button");
  copiar.onclick = async () => {
    await copiarTexto(texto);
    copiar.querySelector("span").textContent = "Copiado ✓";
    setTimeout(() => (copiar.querySelector("span").textContent = "Copiar"), 1600);
  };
  ouvir.onclick = () => { speechSynthesis?.cancel(); falar(texto); };
  msg.append(barra);
}
function etiqueta(msg, texto, classe = "") {
  const e = document.createElement("span");
  e.className = `etiqueta ${classe}`;
  e.textContent = texto;
  msg.querySelector(".etiquetas").append(e);
}
function linkArquivo(caminho) {
  return `/api/acervo/arquivo?caminho=${encodeURIComponent(caminho)}&senha=${encodeURIComponent(senha)}`;
}
function mostrarFontes(msg, fontes) {
  if (!fontes?.length) return;
  const div = document.createElement("div");
  div.className = "fontes";
  const itens = fontes.map((f, i) => {
    const href = f.acervo ? linkArquivo(f.caminho) : f.url;
    const tipo = f.acervo ? "acervo" : "web";
    return `<li><span class="tipo">${tipo}</span><a href="${escapar(href)}" target="_blank" rel="noopener">${escapar(f.titulo || f.url)}</a></li>`;
  }).join("");
  div.innerHTML = `Fontes:<ol>${itens}</ol>`;
  msg.append(div);
  msg.querySelectorAll(".cita").forEach((a) => {
    const f = fontes[+a.dataset.n - 1];
    if (f) { a.title = f.titulo; a.onclick = (e) => { e.preventDefault(); div.querySelectorAll("a")[+a.dataset.n - 1]?.click(); }; }
  });
}

// Monta uma resposta na tela a partir dos eventos (vale para esta aba e para outros aparelhos).
function criarResposta(msg) {
  const corpoMsg = msg.querySelector(".corpo");
  let resposta = "", pensamento = "", detalhes = null;
  msg.classList.add("digitando");
  definirEstado("pensando", "Pensando…");
  return function tratar(ev) {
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
    } else if (ev.tipo === "corrigir") {
      // o modelo escreveu o rascunho sem avisar: vai para o "raciocínio" e a resposta recomeça
      pensamento = ev.pensamento || "";
      resposta = ev.texto || "";
      if (pensamento) {
        if (!detalhes) {
          detalhes = document.createElement("details");
          detalhes.className = "raciocinio";
          detalhes.innerHTML = "<summary>💭 raciocínio</summary><pre></pre>";
          msg.insertBefore(detalhes, corpoMsg);
        }
        detalhes.querySelector("pre").textContent = pensamento;
      }
      corpoMsg.innerHTML = markdown(resposta);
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
      msg.classList.remove("digitando");
      msg.querySelector(".etiquetas")?.remove(); // humor e ferramentas só aparecem enquanto ela pensa
      acoesDaResposta(msg, resposta);
      rolar();
      return { fim: true, texto: resposta };
    } else if (ev.tipo === "erro") {
      msg.classList.remove("digitando");
      msg.classList.add("erro");
      corpoMsg.innerHTML = markdown(`**Não consegui responder.** ${ev.erro}`);
      definirEstado("erro", "Algo deu errado");
      setTimeout(pronta, 4000);
      return { fim: true, erro: true };
    }
    return null;
  };
}
function terminou(r, falarAgora) {
  if (r.erro) return;
  if (falarAgora && r.texto) falar(r.texto);
  else pronta();
}

// ---------------------------------------------------------------- conversa desta aba
async function enviar(texto) {
  if (ocupada || !texto.trim()) return;
  ocupada = true;
  $("#btn-enviar").disabled = true;
  window.speechSynthesis?.cancel();
  addUsuario(texto);
  const tratar = criarResposta(addAstra());
  let final = null;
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
        if (linha) final = tratar(JSON.parse(linha)) || final;
      }
    }
    if (final) terminou(final, vozLigada);
    else pronta();
  } catch (e) {
    terminou(tratar({ tipo: "erro", erro: e.message }), false);
  } finally {
    ocupada = false;
    $("#btn-enviar").disabled = false;
    rolar();
    atualizarStatus();
  }
}

// ---------------------------------------------------------------- conversas de outros aparelhos (ao vivo)
let fonteEventos = null, remota = null;
function conectarEventos() {
  fonteEventos?.close();
  fonteEventos = new EventSource(`/api/eventos?senha=${encodeURIComponent(senha)}`);
  fonteEventos.onmessage = (m) => {
    const ev = JSON.parse(m.data);
    if (ev.origem === CLIENTE) return; // esta aba já mostrou
    if (ev.tipo === "usuario") {
      window.speechSynthesis?.cancel();
      addUsuario(ev.texto, ev.aparelho);
      remota = criarResposta(addAstra());
    } else if (ev.tipo === "nova") {
      location.reload();
    } else if (remota) {
      const r = remota(ev);
      if (r?.fim) {
        remota = null;
        terminou(r, vozLigada && MODO_TV); // na TV, a voz lê também o que foi perguntado em outros aparelhos
        atualizarStatus();
      }
    }
  };
  fonteEventos.onopen = () => atualizarStatus();
}

// ---------------------------------------------------------------- voz (do próprio sistema, offline)
function vozPtBr() {
  const vozes = speechSynthesis.getVoices();
  return vozes.find((v) => /pt[-_]BR/i.test(v.lang) && /Francisca|Maria|Thalita|Luciana|Google/i.test(v.name))
    || vozes.find((v) => /pt[-_]BR/i.test(v.lang)) || vozes.find((v) => /^pt/i.test(v.lang));
}
function falar(texto) {
  if (!("speechSynthesis" in window)) return pronta();
  const limpo = texto.replace(/```[\s\S]*?```/g, " (trecho de código) ").replace(/\[\d+\]/g, "")
    .replace(/[*_#`>]/g, "").replace(/\((https?:[^)]+)\)/g, "");
  const u = new SpeechSynthesisUtterance(limpo);
  u.lang = "pt-BR";
  const v = vozPtBr();
  if (v) u.voice = v;
  u.rate = 1.05;
  u.onstart = () => definirEstado("falando", "Falando…");
  u.onboundary = () => pulsarOrbe(0.07);
  u.onend = u.onerror = () => pronta();
  speechSynthesis.speak(u);
}
function atualizarBotaoVoz() {
  $("#btn-voz").setAttribute("aria-pressed", String(vozLigada));
  $("#btn-voz .rotulo").textContent = vozLigada ? "Voz ligada" : "Voz";
}

// ---------------------------------------------------------------- status
const trechos = (n) => `${n} ${n === 1 ? "trecho" : "trechos"}`;
async function atualizarStatus() {
  try {
    const s = await json("/api/estado");
    $("#nome").textContent = s.nome;
    $("#nome-boas-vindas") && ($("#nome-boas-vindas").textContent = s.nome);
    document.title = s.nome;
    const chip = (texto, titulo, classe = "") => `<span class="chip ${classe}" title="${escapar(titulo)}">${escapar(texto)}</span>`;
    const n = (v, um, varios) => `${v} ${v === 1 ? um : varios}`;
    $("#status").innerHTML =
      chip("online", "A ASTRA está ligada e respondendo", "vivo") +
      chip(s.modelo.replace(/-\d{4}-q\d.*$/i, ""), `Modelo: ${s.modelo}`, "modelo") +
      chip(n(s.acervo_arquivos, "arquivo", "arquivos"), "Arquivos no seu acervo") +
      chip(n(s.memoria_trechos, "trecho da web", "trechos da web"), "O que ela aprendeu da internet") +
      (s.aparelhos_conectados > 1 ? chip(n(s.aparelhos_conectados, "aparelho", "aparelhos"), "Aparelhos com a ASTRA aberta agora") : "") +
      (s.sincronizando ? chip("sincronizando acervo…", "Lendo os arquivos novos do acervo", "ocupado") : "");
    if ($("#acervo-pasta")) {
      $("#acervo-pasta").textContent = `Pasta: ${s.acervo_pasta}`;
      $("#acervo-resumo").textContent = s.sincronizando ? "sincronizando…" :
        `${s.acervo_arquivos} arquivos · ${trechos(s.acervo_trechos)}` + (s.acervo_pendentes ? ` · ${s.acervo_pendentes} pendentes` : "");
    }
    return s;
  } catch (e) {
    $("#status").innerHTML = `<span class="chip erro" title="${escapar(e.message)}">sem conexão · o PC dela está ligado?</span>`;
  }
}

// ---------------------------------------------------------------- acervo
function tamanho(b) {
  return b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(0)} KB` : `${(b / 1048576).toFixed(1)} MB`;
}
async function carregarAcervo() {
  const itens = await json("/api/acervo");
  const ul = $("#lista-arquivos");
  ul.innerHTML = itens.length ? "" : '<li class="vazio">Nenhum arquivo ainda. Arraste alguns aqui em cima.</li>';
  for (const a of itens) {
    const li = document.createElement("li");
    li.innerHTML = `<span>📄</span><a class="nome" target="_blank" rel="noopener"></a>` +
      `<span class="info ${a.indexado ? "" : "pendente"}">${a.indexado ? trechos(a.trechos) : "pendente"} · ${tamanho(a.tamanho)}</span>` +
      `<button title="Apagar do acervo">🗑</button>`;
    li.querySelector(".nome").textContent = a.caminho;
    li.querySelector(".nome").href = linkArquivo(a.caminho);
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

// ---------------------------------------------------------------- aparelhos (celular e TV)
async function abrirAparelhos() {
  const dlg = $("#dlg-aparelhos"), alvo = $("#aparelhos-conteudo");
  dlg.showModal();
  alvo.innerHTML = '<p class="vazio">carregando…</p>';
  let c;
  try { c = await json("/api/conectar"); } catch (e) { alvo.innerHTML = `<p class="vazio">${escapar(e.message)}</p>`; return; }
  if (!c.rede_ativa) {
    alvo.innerHTML = `
      <p>Agora a ASTRA só aceita conexões deste computador. Para abrir no celular e na TV:</p>
      <ol class="passos">
        <li>No <code>config.yaml</code>, escolha uma senha em <code>servidor:</code> → <code>senha: "sua-senha"</code>.</li>
        <li>Feche a ASTRA e abra de novo com <code>.\\astra.bat servidor --rede</code>.</li>
        <li>Clique de novo em <strong>📱 Aparelhos</strong>: vai aparecer um QR code.</li>
      </ol>
      <p class="dica">Para ela já abrir assim junto com o Windows: <code>.\\astra.bat windows instalar --rede</code>.
      Na primeira vez, o Windows pergunta se libera o acesso na rede: marque <strong>Redes privadas</strong>.</p>`;
    return;
  }
  if (c.erro) { alvo.innerHTML = `<p>${escapar(c.erro)}</p>`; return; }
  alvo.innerHTML = `
    <div class="qr-area">
      <div class="qr">${c.qr}</div>
      <div>
        <h3>Celular ou tablet</h3>
        <p>Aponte a câmera para o QR code${c.senha_no_qr ? " (a senha já vai junto)" : ""}.
           Ou digite no navegador:<br><code class="url"></code></p>
        <p class="dica"><strong>Virar app:</strong> no Android, menu ⋮ → <em>Adicionar à tela inicial</em>.
           No iPhone, Safari → <em>Compartilhar</em> → <em>Adicionar à Tela de Início</em>.</p>
      </div>
    </div>
    <h3>📺 TV</h3>
    <p>Abra o navegador da TV (Samsung: <em>Internet</em>; LG: <em>Navegador da Web</em>; Android/Google TV:
       um navegador como o <em>TV Bro</em>) e digite:<br><code class="url-tv"></code></p>
    <p class="dica">Na TV, a conversa aparece em letras grandes e ao vivo. Pergunte pelo celular e veja a resposta no telão.
       Ligue a <strong>🔊 Voz</strong> na TV para ela falar pelas caixas de som.</p>
    <p class="dica">Os aparelhos precisam estar no mesmo Wi-Fi que este PC.</p>`;
  alvo.querySelector(".url").textContent = c.url;
  alvo.querySelector(".url-tv").textContent = c.url_tv;
}

// ---------------------------------------------------------------- estrelas do fundo
function estrelas() {
  // céu escuro em camadas: muitas estrelas fracas, algumas médias, poucas brilhantes com halo,
  // um leve deslocamento (parece que o céu gira devagar) e, de vez em quando, uma estrela cadente.
  const c = $("#estrelas"), g = c.getContext("2d");
  const reduzir = matchMedia("(prefers-reduced-motion: reduce)").matches || MODO_TV; // TVs têm processador fraco
  const TONS = ["#cfd8ff", "#ffffff", "#b9c8ff", "#ffe9c4", "#c9b8ff"];
  let pts = [], cadente = null, proxima = 4, w = 0, h = 0, dpr = 1, ultimo = 0;
  const halo = document.createElement("canvas");
  halo.width = halo.height = 32;
  { const hg = halo.getContext("2d"), gr = hg.createRadialGradient(16, 16, 0, 16, 16, 16);
    gr.addColorStop(0, "rgba(255,255,255,.9)"); gr.addColorStop(0.25, "rgba(190,205,255,.35)"); gr.addColorStop(1, "rgba(190,205,255,0)");
    hg.fillStyle = gr; hg.fillRect(0, 0, 32, 32); }
  function montar() {
    dpr = Math.min(devicePixelRatio || 1, 2);
    w = innerWidth; h = innerHeight;
    c.width = w * dpr; c.height = h * dpr;
    const n = Math.round((w * h) / 2600);
    pts = Array.from({ length: n }, () => {
      const camada = Math.random();
      return {
        x: Math.random() * w, y: Math.random() * h,
        r: camada < 0.8 ? 0.3 + Math.random() * 0.5 : camada < 0.97 ? 0.8 + Math.random() * 0.6 : 1.3 + Math.random() * 0.9,
        brilho: camada < 0.8 ? 0.15 + Math.random() * 0.35 : 0.45 + Math.random() * 0.5,
        halo: camada >= 0.97,
        cor: TONS[(Math.random() * TONS.length) | 0],
        f: Math.random() * Math.PI * 2, v: 0.3 + Math.random() * 1.2,
        vel: camada < 0.8 ? 0.6 : camada < 0.97 ? 1.2 : 2, // as maiores "andam" mais: profundidade
      };
    });
  }
  function desenhar(agora = 0) {
    const dt = Math.min(0.05, (agora - ultimo) / 1000 || 0); ultimo = agora;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    for (const p of pts) {
      p.f += p.v * dt;
      p.x -= p.vel * dt; if (p.x < -4) p.x += w + 8;
      const a = p.brilho * (0.55 + 0.45 * Math.sin(p.f));
      if (p.halo) { g.globalAlpha = a * 0.8; g.drawImage(halo, p.x - p.r * 6, p.y - p.r * 6, p.r * 12, p.r * 12); }
      g.globalAlpha = a; g.fillStyle = p.cor;
      g.beginPath(); g.arc(p.x, p.y, p.r, 0, Math.PI * 2); g.fill();
    }
    if (!reduzir) { // estrela cadente
      proxima -= dt;
      if (!cadente && proxima <= 0) {
        cadente = { x: Math.random() * w * 0.8 + w * 0.2, y: Math.random() * h * 0.4, t: 0, ang: Math.PI * (0.78 + Math.random() * 0.1) };
        proxima = 8 + Math.random() * 14;
      }
      if (cadente) {
        cadente.t += dt;
        const d = cadente.t * 700, x = cadente.x + Math.cos(cadente.ang) * d, y = cadente.y + Math.sin(cadente.ang) * d;
        const cauda = 120, gr = g.createLinearGradient(x, y, x - Math.cos(cadente.ang) * cauda, y - Math.sin(cadente.ang) * cauda);
        const vida = Math.max(0, 1 - cadente.t / 0.9);
        gr.addColorStop(0, `rgba(255,255,255,${0.9 * vida})`); gr.addColorStop(1, "rgba(255,255,255,0)");
        g.globalAlpha = 1; g.strokeStyle = gr; g.lineWidth = 1.4;
        g.beginPath(); g.moveTo(x, y); g.lineTo(x - Math.cos(cadente.ang) * cauda, y - Math.sin(cadente.ang) * cauda); g.stroke();
        if (vida <= 0) cadente = null;
      }
      requestAnimationFrame(desenhar);
    }
    g.globalAlpha = 1;
  }
  montar(); desenhar();
  addEventListener("resize", () => { montar(); if (reduzir) desenhar(); });
}

// ---------------------------------------------------------------- início
async function iniciar() {
  estrelas();
  try { // rede neural 3D no lugar do orbe; se falhar, o orbe de CSS continua
    const cerebro = $("#cerebro");
    if (window.Neural && cerebro && cerebro.getContext) {
      Neural.iniciar(cerebro, { leve: MODO_TV });
      corpo.classList.add("com-rede");
    }
  } catch (e) { console.warn("rede neural indisponível", e); }
  atualizarBotaoVoz();
  pronta();
  try {
    const info = await (await fetch("/api/info")).json();
    if (info.precisa_senha && !senha) await pedirSenha();
  } catch { /* sem servidor: atualizarStatus avisa */ }
  const s = await atualizarStatus();
  try {
    for (const m of await json("/api/historico")) {
      if (m.role === "user") addUsuario(m.content);
      else { const d = addAstra(m.content); d.querySelector(".etiquetas")?.remove(); acoesDaResposta(d, m.content); }
    }
  } catch {}
  conectarEventos();
  if (s?.sincronizando) {
    const t = setInterval(async () => { const e = await atualizarStatus(); if (!e?.sincronizando) clearInterval(t); }, 2500);
  }
  // app instalável (só funciona em endereço seguro: localhost no PC ou https)
  if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register("/sw.js").catch(() => {});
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
  window.speechSynthesis?.cancel();
  location.reload();
};
$("#btn-voz").onclick = () => {
  vozLigada = !vozLigada;
  localStorage.setItem(MODO_TV ? "astra-voz-tv" : "astra-voz", vozLigada ? "1" : "0");
  if (!vozLigada) window.speechSynthesis?.cancel();
  else if ("speechSynthesis" in window) speechSynthesis.speak(new SpeechSynthesisUtterance("")); // libera o áudio (celular/TV)
  atualizarBotaoVoz();
};
if ("speechSynthesis" in window) speechSynthesis.onvoiceschanged = () => {};

if (!MODO_TV) {
  $("#btn-acervo").onclick = () => abrirAcervo($("#painel-acervo").hidden);
  $("#btn-fechar-acervo").onclick = () => abrirAcervo(false);
  $("#btn-aparelhos").onclick = abrirAparelhos;
  $("#btn-fechar-aparelhos").onclick = () => $("#dlg-aparelhos").close();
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
} else {
  $("#btn-tela-cheia").onclick = () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else document.documentElement.requestFullscreen?.().catch(() => {});
  };
}

iniciar();
