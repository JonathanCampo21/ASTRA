// ASTRA — rede neural 3D (o "rosto" da ASTRA).
// Uma esfera de neurônios ligados (casca + camada interna + núcleo), girando em 3D,
// com sinais de luz que percorrem as ligações. Reage ao estado e ao humor.
// Desenhada em <canvas> 2D com projeção em perspectiva: sem bibliotecas, funciona offline.
// Uso: const rede = criarRedeNeural(canvas, { leve }); rede.estado("pensando"); rede.pulso(0.05); rede.destruir();

export function criarRedeNeural(el, opcoes = {}) {
  const ESTADOS = {
    //            giro  sinais/s  cascata  núcleo  respiração
    parada:     { giro: 0.12, sinais: 1.2, cascata: 0.25, nucleo: 0.55, resp: 1.0 },
    ouvindo:    { giro: 0.16, sinais: 4,   cascata: 0.45, nucleo: 0.90, resp: 3.4 },
    pensando:   { giro: 0.45, sinais: 14,  cascata: 0.65, nucleo: 0.95, resp: 2.6 },
    ferramenta: { giro: 0.30, sinais: 9,   cascata: 0.50, nucleo: 1.00, resp: 2.0, ondas: true },
    falando:    { giro: 0.22, sinais: 5,   cascata: 0.40, nucleo: 0.80, resp: 1.6 },
    erro:       { giro: 0.05, sinais: 0.5, cascata: 0.10, nucleo: 0.35, resp: 0.6 },
  };

  let canvas, ctx, largura = 0, altura = 0, dpr = 1;
  let nos = [], ligacoes = [], vizinhos = [], sinais = [];
  let estado = { ...ESTADOS.parada }, alvoEstado = ESTADOS.parada;
  let angY = 0, angX = 0.35, arrasteX = 0, arrasteY = 0, arrastando = false, ultimoX = 0, ultimoY = 0;
  let energiaNucleo = 0, acumuladorSinais = 0, tempo = 0, ultimoQuadro = 0;
  let cor1 = [143, 211, 255], cor2 = [91, 108, 255], alvo1 = cor1, alvo2 = cor2;
  let sprite = null, corSprite = "", ultimoSprite = 0;
  let leve = false, parado = false, vivo = true, quadroId = 0;
  const parar = new AbortController(); // remove todos os eventos de uma vez em destruir()
  const observadores = [];

  // ---------------------------------------------------------------- montagem da rede
  function montar(qtdCasca, qtdInterna) {
    nos = []; ligacoes = []; sinais = [];
    const ouro = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < qtdCasca; i++) { // esfera de Fibonacci: pontos bem distribuídos
      const y = 1 - (i / (qtdCasca - 1)) * 2, r = Math.sqrt(1 - y * y), th = ouro * i;
      nos.push(no(Math.cos(th) * r, y, Math.sin(th) * r, 1));
    }
    for (let i = 0; i < qtdInterna; i++) {
      const u = Math.random() * 2 - 1, th = Math.random() * Math.PI * 2, raio = 0.35 + Math.random() * 0.3;
      const r = Math.sqrt(1 - u * u);
      nos.push(no(Math.cos(th) * r * raio, u * raio, Math.sin(th) * r * raio, 2));
    }
    nos.push(no(0, 0, 0, 3)); // núcleo
    const nucleo = nos.length - 1;
    const pares = new Set();
    const ligar = (a, b) => {
      const k = a < b ? `${a}-${b}` : `${b}-${a}`;
      if (a !== b && !pares.has(k)) { pares.add(k); ligacoes.push([a, b]); }
    };
    for (let i = 0; i < nucleo; i++) { // cada neurônio se liga aos mais próximos
      const d = [];
      for (let j = 0; j < nucleo; j++) if (j !== i) d.push([dist2(nos[i], nos[j]), j]);
      d.sort((a, b) => a[0] - b[0]);
      const k = nos[i].camada === 1 ? 3 : 4;
      for (let n = 0; n < k; n++) ligar(i, d[n][1]);
    }
    for (let i = qtdCasca; i < nucleo; i++) if (i % 2 === 0) ligar(i, nucleo); // camada interna -> núcleo
    vizinhos = nos.map(() => []);
    ligacoes.forEach(([a, b], idx) => { vizinhos[a].push(idx); vizinhos[b].push(idx); });
  }
  function no(x, y, z, camada) {
    return { x, y, z, camada, fase: Math.random() * Math.PI * 2, energia: 0, px: 0, py: 0, pz: 0, esc: 1 };
  }
  const dist2 = (a, b) => (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2;

  // ---------------------------------------------------------------- cores
  function lerCores() {
    const css = getComputedStyle(document.body);
    alvo1 = rgb(css.getPropertyValue("--c1")) || alvo1;
    alvo2 = rgb(css.getPropertyValue("--c2")) || alvo2;
  }
  function rgb(hex) {
    const m = hex.trim().match(/^#?([0-9a-f]{6})$/i);
    if (!m) return null;
    const n = parseInt(m[1], 16);
    return [n >> 16, (n >> 8) & 255, n & 255];
  }
  const mistura = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
  const css = (c, a = 1) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`;

  function atualizarSprite(agora) { // brilho dos neurônios: desenhado uma vez, reaproveitado
    const chave = cor1.map((v) => v | 0).join();
    if (chave === corSprite || agora - ultimoSprite < 80) return;
    corSprite = chave; ultimoSprite = agora;
    const t = 64;
    sprite = document.createElement("canvas");
    sprite.width = sprite.height = t;
    const g = sprite.getContext("2d");
    const grad = g.createRadialGradient(t / 2, t / 2, 0, t / 2, t / 2, t / 2);
    grad.addColorStop(0, "rgba(255,255,255,1)");
    grad.addColorStop(0.18, css(cor1, 0.95));
    grad.addColorStop(0.45, css(cor1, 0.25));
    grad.addColorStop(1, css(cor1, 0));
    g.fillStyle = grad;
    g.fillRect(0, 0, t, t);
  }

  // ---------------------------------------------------------------- sinais (impulsos)
  function disparar(origem = null, forca = 1) {
    if (!ligacoes.length) return;
    let idx;
    if (origem === null) idx = (Math.random() * ligacoes.length) | 0;
    else {
      const v = vizinhos[origem];
      if (!v.length) return;
      idx = v[(Math.random() * v.length) | 0];
    }
    const [a, b] = ligacoes[idx];
    const de = origem === null ? (Math.random() < 0.5 ? a : b) : origem;
    sinais.push({ lig: idx, de, para: de === a ? b : a, t: 0, vel: 1.2 + Math.random() * 1.6, forca });
    if (sinais.length > 400) sinais.shift();
  }
  function ondaDoNucleo() {
    const nucleo = nos.length - 1;
    for (let i = 0; i < 6; i++) disparar(nucleo, 1);
  }

  // ---------------------------------------------------------------- quadro
  function quadro(agora) {
    if (!vivo) return;
    quadroId = requestAnimationFrame(quadro);
    if (parado || !largura) return;
    const minDt = leve ? 1 / 30 : 0;
    let dt = Math.min(0.05, (agora - ultimoQuadro) / 1000 || 0);
    if (dt < minDt) return;
    ultimoQuadro = agora;
    tempo += dt;

    // transições suaves de estado e de cor
    const s = 1 - Math.pow(0.02, dt);
    for (const k of ["giro", "sinais", "cascata", "nucleo", "resp"]) estado[k] += (alvoEstado[k] - estado[k]) * s;
    cor1 = mistura(cor1, alvo1, s * 1.5); cor2 = mistura(cor2, alvo2, s * 1.5);
    atualizarSprite(agora);

    if (!arrastando) { arrasteX *= 0.94; arrasteY *= 0.94; }
    angY += (estado.giro + arrasteX) * dt;
    angX = Math.max(-1.2, Math.min(1.2, angX + arrasteY * dt));
    if (!arrastando) angX += (0.35 - angX) * dt * 0.5;

    acumuladorSinais += estado.sinais * dt;
    while (acumuladorSinais > 1) { disparar(); acumuladorSinais -= 1; }
    if (alvoEstado.ondas && Math.random() < dt * 1.5) ondaDoNucleo();
    energiaNucleo = Math.max(0, energiaNucleo - dt * 1.8);

    projetar();
    desenhar();
  }

  function projetar() {
    const cy = Math.cos(angY), sy = Math.sin(angY), cx = Math.cos(angX), sx = Math.sin(angX);
    const raio = Math.min(largura, altura) * 0.36, D = 3.2, foco = D * raio;
    const resp = 1 + Math.sin(tempo * estado.resp) * 0.025;
    for (const n of nos) {
      const oscila = n.camada === 3 ? 0 : Math.sin(tempo * 1.3 + n.fase) * 0.025;
      const k = resp * (1 + oscila + n.energia * 0.04);
      let x = n.x * k, y = n.y * k, z = n.z * k;
      const x1 = x * cy - z * sy, z1 = x * sy + z * cy;  // gira em Y
      const y2 = y * cx - z1 * sx, z2 = y * sx + z1 * cx; // inclina em X
      const esc = foco / (D - z2) / raio;
      n.px = largura / 2 + x1 * raio * esc;
      n.py = altura / 2 + y2 * raio * esc;
      n.pz = z2; n.esc = esc;
      n.energia = Math.max(0, n.energia - 0.016 * (leve ? 2 : 1));
    }
  }

  function desenhar() {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, largura, altura);
    const raio = Math.min(largura, altura) * 0.36;
    ctx.globalCompositeOperation = "lighter";

    // halo e núcleo
    const nucleoForca = (estado.nucleo + energiaNucleo * 0.6) * (largura < 200 ? 0.45 : 1); // pequena: menos brilho
    const g = ctx.createRadialGradient(largura / 2, altura / 2, 0, largura / 2, altura / 2, raio * 1.5);
    g.addColorStop(0, css(cor1, 0.55 * nucleoForca));
    g.addColorStop(0.18, css(cor2, 0.35 * nucleoForca));
    g.addColorStop(0.55, css(cor2, 0.07 * nucleoForca));
    g.addColorStop(1, css(cor2, 0));
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, largura, altura);

    // ligações (mais fortes na frente)
    ctx.lineWidth = Math.max(0.6, raio / 160);
    for (const [a, b] of ligacoes) {
      const na = nos[a], nb = nos[b];
      const prof = ((na.pz + nb.pz) / 2 + 1) / 2; // 0 = fundo, 1 = frente
      const brilho = Math.max(na.energia, nb.energia);
      ctx.strokeStyle = css(mistura(cor2, cor1, prof), 0.05 + prof * 0.22 + brilho * 0.5);
      ctx.beginPath(); ctx.moveTo(na.px, na.py); ctx.lineTo(nb.px, nb.py); ctx.stroke();
    }

    // sinais percorrendo as ligações
    const vivos = [];
    for (const s of sinais) {
      s.t += s.vel * (1 / 60) * (leve ? 2 : 1);
      const a = nos[s.de], b = nos[s.para];
      if (s.t >= 1) {
        b.energia = Math.min(1, b.energia + 0.8 * s.forca);
        if (b.camada === 3) energiaNucleo = Math.min(1, energiaNucleo + 0.3);
        if (Math.random() < estado.cascata && s.forca > 0.25) disparar(s.para, s.forca * 0.8); // reação em cadeia
        continue;
      }
      vivos.push(s);
      const x = a.px + (b.px - a.px) * s.t, y = a.py + (b.py - a.py) * s.t;
      const tx = a.px + (b.px - a.px) * Math.max(0, s.t - 0.18), ty = a.py + (b.py - a.py) * Math.max(0, s.t - 0.18);
      const prof = ((a.pz + b.pz) / 2 + 1) / 2;
      const grad = ctx.createLinearGradient(tx, ty, x, y);
      grad.addColorStop(0, css(cor1, 0));
      grad.addColorStop(1, css([255, 255, 255], 0.35 + prof * 0.6));
      ctx.strokeStyle = grad;
      ctx.lineWidth = Math.max(1, raio / 90) * (0.6 + prof);
      ctx.beginPath(); ctx.moveTo(tx, ty); ctx.lineTo(x, y); ctx.stroke();
    }
    sinais = vivos;

    // neurônios (de trás para frente)
    const ordem = nos.slice().sort((p, q) => p.pz - q.pz);
    const base = Math.max(3, raio / 26);
    for (const n of ordem) {
      const prof = (n.pz + 1) / 2;
      let tam = base * n.esc * (n.camada === 1 ? 1 : n.camada === 2 ? 0.8 : largura < 200 ? 1.6 : 3.2) * (1 + n.energia * 1.6);
      if (n.camada === 3) tam *= 1 + energiaNucleo * 0.5 + Math.sin(tempo * estado.resp * 1.5) * 0.06;
      ctx.globalAlpha = n.camada === 3 ? 0.9 : 0.25 + prof * 0.65 + n.energia * 0.3;
      if (sprite) ctx.drawImage(sprite, n.px - tam * 2, n.py - tam * 2, tam * 4, tam * 4);
    }
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = "source-over";
  }

  // ---------------------------------------------------------------- tamanho e interação
  function ajustar() {
    const r = canvas.getBoundingClientRect();
    dpr = Math.min(window.devicePixelRatio || 1, leve ? 1 : 2);
    largura = r.width; altura = r.height;
    canvas.width = Math.round(largura * dpr); canvas.height = Math.round(altura * dpr);
    const pequeno = largura < 160;
    const casca = pequeno ? 70 : leve ? 110 : 170, interna = pequeno ? 14 : leve ? 26 : 40;
    if (nos.length !== casca + interna + 1) montar(casca, interna);
    // mudar o tamanho apaga o canvas depois do quadro já desenhado: redesenha na hora (senão some durante a animação)
    if (sprite && ctx) { projetar(); desenhar(); }
  }
  function interacao() {
    const inicio = (x, y) => { arrastando = true; ultimoX = x; ultimoY = y; };
    const mover = (x, y) => {
      if (!arrastando) return;
      arrasteX = (x - ultimoX) * 0.08; arrasteY = (y - ultimoY) * 0.08;
      ultimoX = x; ultimoY = y;
    };
    const fim = () => { arrastando = false; };
    const op = { signal: parar.signal };
    canvas.addEventListener("pointerdown", (e) => { canvas.setPointerCapture(e.pointerId); inicio(e.clientX, e.clientY); }, op);
    canvas.addEventListener("pointermove", (e) => mover(e.clientX, e.clientY), op);
    canvas.addEventListener("pointerup", fim, op);
    canvas.addEventListener("pointercancel", fim, op);
    canvas.addEventListener("dblclick", () => { for (let i = 0; i < 12; i++) disparar(); }, op); // cutucar a rede
  }

  // ---------------------------------------------------------------- início
  canvas = el;
  ctx = canvas.getContext("2d");
  leve = !!opcoes.leve;
  parado = matchMedia("(prefers-reduced-motion: reduce)").matches;
  ajustar();
  lerCores(); cor1 = alvo1; cor2 = alvo2;
  const ro = new ResizeObserver(ajustar); ro.observe(canvas);
  const mo = new MutationObserver(lerCores);
  mo.observe(document.body, { attributes: true, attributeFilter: ["data-humor", "data-estado"] });
  observadores.push(ro, mo);
  interacao();
  if (parado) { projetar(); atualizarSprite(1e9); desenhar(); } // sem animação: um quadro bonito parado
  quadroId = requestAnimationFrame(quadro);

  // ---------------------------------------------------------------- API
  return {
    estado(nome) {
      alvoEstado = ESTADOS[nome] || ESTADOS.parada;
      if (nome === "pensando" || nome === "ferramenta") ondaDoNucleo();
      if (parado) { lerCores(); cor1 = alvo1; cor2 = alvo2; corSprite = ""; atualizarSprite(1e9); projetar(); desenhar(); }
    },
    pulso(forca = 0.05) { // palavras chegando / voz falando
      energiaNucleo = Math.min(1, energiaNucleo + forca * 3);
      const n = 1 + Math.round(forca * 20);
      for (let i = 0; i < n; i++) disparar(Math.random() < 0.3 ? nos.length - 1 : null, 0.7);
    },
    destruir() {
      vivo = false;
      cancelAnimationFrame(quadroId);
      parar.abort();
      observadores.forEach((o) => o.disconnect());
    },
  };
}
