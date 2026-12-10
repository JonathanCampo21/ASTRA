// Holograma da ASTRA: uma esfera de dados luminosa, em várias camadas que giram em sentidos
// diferentes. Cada camada tem arcos tracejados, painéis, blocos de "texto", marcações que
// saem da casca e, por dentro, grandes arcos de luz em volta de um núcleo. Um brilho
// (bloom) espalha a luz como num holograma. Reage ao estado e pulsa com a voz.
// Uso: const h = criarHolograma(canvas, { leve }); h.estado("pensando"); h.pulso(0.05); h.destruir();

export function criarHolograma(el, opcoes = {}) {
  const ESTADOS = {
    //            giro  brilho  cintila  núcleo  varredura  ondas
    parada:     { giro: 0.09, brilho: 0.85, cintila: 0.12, nucleo: 0.5, varre: 0, ondas: 0 },
    ouvindo:    { giro: 0.12, brilho: 1.00, cintila: 0.18, nucleo: 0.9, varre: 0, ondas: 1 },
    pensando:   { giro: 0.32, brilho: 1.10, cintila: 0.45, nucleo: 2.0, varre: 0, ondas: 0 },
    ferramenta: { giro: 0.22, brilho: 1.05, cintila: 0.30, nucleo: 1.4, varre: 1, ondas: 0 },
    falando:    { giro: 0.15, brilho: 1.00, cintila: 0.20, nucleo: 1.1, varre: 0, ondas: 0 },
    erro:       { giro: 0.03, brilho: 0.55, cintila: 0.05, nucleo: 0.3, varre: 0, ondas: 0 },
  };
  // camadas: raio, sentido/velocidade do giro e quanto de cada peça
  const CAMADAS = [
    { r: 1.00, giro: 1.0, arcos: 80, longs: 34, paineis: 34, textos: 40, frag: 240, pontos: 260, espinhos: 110, escadas: 8, aneis: 5, glifos: 26 },
    { r: 0.86, giro: -0.7, arcos: 46, longs: 18, paineis: 20, textos: 26, frag: 140, pontos: 140, espinhos: 0, escadas: 6, aneis: 1, glifos: 14 },
    { r: 0.68, giro: 1.3, arcos: 30, longs: 12, paineis: 14, textos: 18, frag: 90, pontos: 90, espinhos: 0, escadas: 5, aneis: 1, glifos: 8 },
    { r: 0.48, giro: -1.6, arcos: 16, longs: 6, paineis: 6, textos: 8, frag: 40, pontos: 40, espinhos: 0, escadas: 0 },
  ];

  let canvas, ctx, buf, bctx, pequeno, pctx, minimo, mctx, largura = 0, altura = 0, dpr = 1;
  let pecas = [], arcosGrandes = [], nucleoArcos = [], acendiveis = [], aneisExternos = [];
  let est = { ...ESTADOS.parada }, alvo = ESTADOS.parada;
  let angY = 0.5, angX = -0.25, angNucleo = 0, arrasteX = 0, arrasteY = 0;
  let arrastando = false, ultimoX = 0, ultimoY = 0;
  let energia = 0, tempo = 0, ultimoQuadro = 0, ondas = [], proximaOnda = 0;
  let cor1 = [160, 220, 255], cor2 = [60, 140, 255], alvo1 = cor1, alvo2 = cor2;
  const leve = !!opcoes.leve;
  let parado = false, vivo = true, quadroId = 0;
  // qualidade adaptativa: se o aparelho não der conta (~30 quadros/s), desliga o brilho caro
  let semBloom = leve, mediaDt = 1 / 60, tempoMedido = 0;
  const parar = new AbortController();
  const observadores = [];
  const aleatorio = (a, b) => a + Math.random() * (b - a);
  const naEsfera = (th, fi, r) => [Math.cos(fi) * Math.cos(th) * r, Math.sin(fi) * r, Math.cos(fi) * Math.sin(th) * r];
  const latitude = () => Math.asin(aleatorio(-0.96, 0.96)); // distribui por área (não amontoa nos polos)

  // ---------------------------------------------------------------- peças
  function tracejado() { // a maior parte das linhas é quebrada em pedaços, como dados
    if (Math.random() < 0.35) return null;
    const lista = [];
    for (let i = 0; i < 2 + Math.floor(Math.random() * 3); i++) lista.push(aleatorio(2, 18), aleatorio(1.5, 7));
    return lista;
  }
  function arcoLatitude(r, c) {
    const fi = latitude(), th0 = aleatorio(0, Math.PI * 2), comp = aleatorio(0.12, 1.4);
    const n = Math.max(3, Math.round(comp * 12)), pts = [];
    for (let i = 0; i <= n; i++) pts.push(naEsfera(th0 + (comp * i) / n, fi, r));
    return { pts, largura: aleatorio(0.5, 2.2), alfa: aleatorio(0.3, 0.95), traco: tracejado(), c };
  }
  function arcoLongitude(r, c) {
    const th = aleatorio(0, Math.PI * 2), fi0 = aleatorio(-1.4, 1.0), comp = aleatorio(0.12, 0.8);
    const n = Math.max(3, Math.round(comp * 12)), pts = [];
    for (let i = 0; i <= n; i++) pts.push(naEsfera(th, fi0 + (comp * i) / n, r));
    return { pts, largura: aleatorio(0.5, 1.5), alfa: aleatorio(0.3, 0.8), traco: tracejado(), c };
  }
  function tangente(r, th, fi) { // ponto (dx, dy) no plano tangente
    return (dx, dy) => naEsfera(th + dx / Math.max(0.2, Math.cos(fi)), fi + dy, r);
  }
  function painel(r, c) {
    const th = aleatorio(0, Math.PI * 2), fi = aleatorio(-1.15, 1.15), w = aleatorio(0.04, 0.17), h = aleatorio(0.03, 0.13);
    const p = tangente(r, th, fi);
    const lista = [{ pts: [p(-w, -h), p(w, -h), p(w, h), p(-w, h), p(-w, -h)], largura: 0.9, alfa: aleatorio(0.4, 0.9),
      preencher: aleatorio(0.04, 0.16), c }];
    for (let i = 1, q = Math.round(aleatorio(1, 4)); i <= q; i++) {
      const y = -h + (2 * h * i) / (q + 1);
      lista.push({ pts: [p(-w * 0.8, y), p(aleatorio(-w * 0.5, w * 0.85), y)], largura: 0.7, alfa: 0.55, c });
    }
    return lista;
  }
  function texto(r, c) { // fileiras de bloquinhos: parece texto holográfico
    const th = aleatorio(0, Math.PI * 2), fi = aleatorio(-1.2, 1.2), p = tangente(r, th, fi), blocos = [];
    const linhas = Math.round(aleatorio(2, 6)), passo = aleatorio(0.012, 0.02);
    for (let l = 0; l < linhas; l++) {
      let x = 0;
      const fim = aleatorio(0.06, 0.2);
      while (x < fim) {
        const w = aleatorio(0.004, 0.018);
        blocos.push(p(x, l * passo * 1.6));
        x += w + 0.008;
      }
    }
    return { pts: blocos, blocos: true, tamanho: aleatorio(0.8, 1.6), alfa: aleatorio(0.45, 1), c };
  }
  function fragmento(r, c) {
    const th = aleatorio(0, Math.PI * 2), fi = latitude(), comp = aleatorio(0.015, 0.08);
    const fim = Math.random() < 0.35 ? naEsfera(th, fi + comp, r) : naEsfera(th + comp / Math.cos(fi), fi, r);
    return { pts: [naEsfera(th, fi, r), fim], largura: aleatorio(0.5, 1.5), alfa: aleatorio(0.35, 1), c };
  }
  function espinho(c) {
    const th = aleatorio(0, Math.PI * 2), fi = latitude(), fim = aleatorio(1.03, 1.3);
    const base = naEsfera(th, fi, 0.98), ponta = naEsfera(th, fi, fim);
    const pts = Math.random() < 0.4 ? [base, ponta, naEsfera(th + 0.05, fi, fim)] : [base, ponta];
    return { pts, largura: aleatorio(0.5, 1.5), alfa: aleatorio(0.25, 0.75), c };
  }
  function escada(r, c) {
    const th = aleatorio(0, Math.PI * 2), fi0 = aleatorio(-0.9, 0.5), comp = aleatorio(0.2, 0.55), a = [], b = [];
    for (let i = 0; i <= 7; i++) { a.push(naEsfera(th, fi0 + (comp * i) / 7, r)); b.push(naEsfera(th + 0.07, fi0 + (comp * i) / 7, r)); }
    const lista = [{ pts: a, largura: 1, alfa: 0.75, c }, { pts: b, largura: 1, alfa: 0.75, c }];
    for (let i = 1; i < 7; i++) lista.push({ pts: [a[i], b[i]], largura: 0.7, alfa: 0.5, c });
    return lista;
  }
  function anelGraduado(r, c) { // anel de latitude inteiro com marcações, como um instrumento
    const fi = aleatorio(-0.7, 0.7), lista = [], n = Math.round(aleatorio(14, 40)), passo = (Math.PI * 2) / 72, ini = aleatorio(0, 6.28);
    const pts = [];
    for (let i = 0; i <= n; i++) pts.push(naEsfera(ini + i * passo, fi, r));
    lista.push({ pts, largura: 0.6, alfa: 0.35, traco: [1, 3], c });
    for (let i = 0; i < n; i++) {
      const longa = i % 6 === 0, d = longa ? 0.05 : 0.022;
      lista.push({ pts: [naEsfera(ini + i * passo, fi, r), naEsfera(ini + i * passo, fi + d, r)], largura: longa ? 0.9 : 0.5, alfa: longa ? 0.7 : 0.4, c });
    }
    return lista;
  }
  function glifo(r, c) { // pequenos círculos e mira na casca
    const th = aleatorio(0, Math.PI * 2), fi = aleatorio(-1.1, 1.1), p = tangente(r, th, fi);
    const raioG = aleatorio(0.012, 0.035), pts = [];
    for (let i = 0; i <= 16; i++) { const t = (i / 16) * Math.PI * 2; pts.push(p(Math.cos(t) * raioG, Math.sin(t) * raioG)); }
    const lista = [{ pts, largura: 0.7, alfa: aleatorio(0.5, 0.95), c }];
    if (Math.random() < 0.5) {
      lista.push({ pts: [p(-raioG * 1.8, 0), p(-raioG * 1.1, 0)], largura: 0.6, alfa: 0.7, c });
      lista.push({ pts: [p(raioG * 1.1, 0), p(raioG * 1.8, 0)], largura: 0.6, alfa: 0.7, c });
    }
    if (Math.random() < 0.35) lista.push({ pts: [p(0, 0)], ponto: 1.4, alfa: 1, quente: true, c });
    return lista;
  }
  function pontos(r, qtd, c) {
    const lista = [];
    for (let i = 0; i < qtd; i++) {
      lista.push({ pts: [naEsfera(aleatorio(0, Math.PI * 2), latitude(), r * aleatorio(0.97, 1.02))],
        ponto: aleatorio(0.7, 2.2), alfa: aleatorio(0.35, 1), quente: Math.random() < 0.08, c });
    }
    return lista;
  }

  // a casca não é fechada: tem rasgos (buracos), regiões densas e vazias e borda irregular
  function criarForma() {
    const dir = () => { const th = aleatorio(0, Math.PI * 2), fi = Math.asin(aleatorio(-1, 1)); return naEsfera(th, fi, 1); };
    const ondasF = [];
    for (let i = 0; i < 5; i++) ondasF.push({ d: dir(), f: aleatorio(1.5, 4), fase: aleatorio(0, 6.28), a: aleatorio(0.5, 1) });
    const buracos = [];
    for (let i = 0; i < 4; i++) buracos.push({ d: dir(), cos: Math.cos(aleatorio(0.3, 0.55)) });
    const ruido = (v) => { // -1..1, suave sobre a esfera
      let t = 0, soma = 0;
      for (const o of ondasF) { t += o.a * Math.cos((v[0] * o.d[0] + v[1] * o.d[1] + v[2] * o.d[2]) * o.f + o.fase); soma += o.a; }
      return t / soma;
    };
    return { ruido, buracos };
  }
  function manter(forma, v, c) {
    const n = Math.hypot(v[0], v[1], v[2]) || 1, u = [v[0] / n, v[1] / n, v[2] / n];
    if (c <= 1) {
      for (const b of forma.buracos) {
        const d = u[0] * b.d[0] + u[1] * b.d[1] + u[2] * b.d[2];
        if (d > b.cos) return Math.random() < 0.04; // quase vazio dentro do rasgo
        if (d > b.cos - 0.08) return Math.random() < 0.35; // borda do rasgo: esfarrapada
      }
    }
    const dens = 0.7 + 0.6 * forma.ruido(u);
    return Math.random() < Math.max(0.12, Math.min(1, dens));
  }
  function deformar(forma, lista, c) { // empurra o grupo para fora ou para dentro: a borda fica irregular
    const v = lista[0].pts[0], n = Math.hypot(v[0], v[1], v[2]) || 1;
    const k = 1 + forma.ruido([v[0] / n, v[1] / n, v[2] / n]) * (c === 0 ? 0.07 : 0.04) + aleatorio(-0.015, 0.015);
    for (const p of lista) p.pts = p.pts.map((q) => [q[0] * k, q[1] * k, q[2] * k]);
    return lista;
  }
  function riscos(forma, c) { // feixes de riscos saindo da casca, como nos fragmentos da referência
    const lista = [];
    const th = aleatorio(0, Math.PI * 2), fi = latitude();
    const base = naEsfera(th, fi, 1);
    if (!manter(forma, base, 0)) return lista;
    for (let i = 0, q = Math.round(aleatorio(2, 7)); i < q; i++) {
      const t2 = th + aleatorio(-0.06, 0.06), f2 = fi + aleatorio(-0.06, 0.06);
      const ini = aleatorio(0.9, 1.0), fim = ini + aleatorio(0.05, 0.28);
      lista.push({ pts: [naEsfera(t2, f2, ini), naEsfera(t2, f2, fim)], largura: aleatorio(0.5, 1.6), alfa: aleatorio(0.3, 0.9),
        traco: Math.random() < 0.5 ? [aleatorio(3, 10), aleatorio(2, 5)] : null, c });
    }
    return lista;
  }

  function montar(escala) {
    pecas = [];
    const q = (n) => Math.round(n * escala);
    const forma = criarForma();
    const por = (c, gerar) => { // gera um grupo, decide se fica (rasgos/densidade) e deforma
      const g = gerar(); const lista = Array.isArray(g) ? g : [g];
      if (!lista.length || !manter(forma, lista[0].pts[0], c)) return;
      pecas.push(...deformar(forma, lista, c));
    };
    CAMADAS.forEach((cam, c) => {
      const mais = c <= 1 ? 1.6 : 1.2; // compensa o que os rasgos tiram
      for (let i = 0; i < q(cam.arcos * mais); i++) por(c, () => arcoLatitude(cam.r, c));
      for (let i = 0; i < q(cam.longs * mais); i++) por(c, () => arcoLongitude(cam.r, c));
      for (let i = 0; i < q(cam.paineis * mais); i++) por(c, () => painel(cam.r, c));
      for (let i = 0; i < q(cam.textos * mais); i++) por(c, () => texto(cam.r, c));
      for (let i = 0; i < q(cam.frag * mais); i++) por(c, () => fragmento(cam.r * aleatorio(0.98, 1.01), c));
      for (let i = 0; i < q(cam.espinhos); i++) por(c, () => espinho(c));
      for (let i = 0; i < q(cam.escadas); i++) por(c, () => escada(cam.r, c));
      for (let i = 0; i < q(cam.aneis || 0); i++) por(c, () => anelGraduado(cam.r * 1.005, c));
      for (let i = 0; i < q(cam.glifos || 0); i++) por(c, () => glifo(cam.r, c));
      for (const pt of pontos(cam.r, q(cam.pontos * mais), c)) por(c, () => pt);
      if (c === 0) for (let i = 0; i < q(70); i++) pecas.push(...riscos(forma, c));
    });
    // poeira de luz no volume: dá profundidade entre as camadas
    for (let i = 0; i < q(320); i++) {
      const r = Math.cbrt(Math.random()) * 0.95;
      pecas.push({ pts: [naEsfera(aleatorio(0, Math.PI * 2), latitude(), r)], ponto: aleatorio(0.4, 1.1),
        alfa: aleatorio(0.15, 0.6), quente: Math.random() < 0.05, c: 1 + (i % 3) });
    }
    pecas.forEach((p) => { p.fase = Math.random() * Math.PI * 2; p.vel = aleatorio(0.5, 3); p.lat = p.pts[0][1]; p.acende = 0; });
    acendiveis = pecas.filter((p) => p.preencher || p.blocos);
    // grandes arcos de luz por dentro, cada um num plano inclinado
    arcosGrandes = [];
    for (let i = 0; i < 5; i++) {
      arcosGrandes.push({ r: aleatorio(0.45, 0.92), ini: aleatorio(0, 6.28), comp: aleatorio(1.2, 3.4),
        inclX: aleatorio(-1.2, 1.2), inclZ: aleatorio(-0.8, 0.8), giro: aleatorio(0.25, 0.7) * (i % 2 ? -1 : 1),
        largura: aleatorio(1.5, 4) });
    }
    aneisExternos = [
      { r: 1.16, incl: 1.18, inclZ: 0.32, giro: 0.5, marcas: 96, alfa: 0.4, comp: 0.55 },
      { r: 1.24, incl: -0.42, inclZ: -0.9, giro: -0.32, marcas: 0, alfa: 0.22, comp: 0.35 },
    ];
    nucleoArcos = [];
    for (let i = 0; i < 5; i++) {
      nucleoArcos.push({ r: aleatorio(0.1, 0.26), ini: aleatorio(0, 6.28), comp: aleatorio(2.4, 4.6),
        incl: aleatorio(-1.2, 1.2), giro: aleatorio(0.8, 1.8) * (i % 2 ? -1 : 1), largura: aleatorio(1.5, 3.5) });
    }
  }

  // ---------------------------------------------------------------- projeção
  let cx = 0, cy = 0, raio = 0;
  const angCamada = [0, 0, 0, 0];
  function girar([x, y, z], ay, ax, az = 0) {
    let ca = Math.cos(ay), sa = Math.sin(ay);
    let x1 = x * ca - z * sa, z1 = x * sa + z * ca, y1 = y;
    if (az) { const cz = Math.cos(az), sz = Math.sin(az); [x1, y1] = [x1 * cz - y1 * sz, x1 * sz + y1 * cz]; }
    ca = Math.cos(ax); sa = Math.sin(ax);
    return [x1, y1 * ca - z1 * sa, y1 * sa + z1 * ca];
  }
  // a rotação de uma camada é a mesma para todos os pontos: monta a matriz uma vez por quadro
  function matriz(ay, ax, az = 0) {
    return [girar([1, 0, 0], ay, ax, az), girar([0, 1, 0], ay, ax, az), girar([0, 0, 1], ay, ax, az)];
  }
  const aplicar = (m, [x, y, z]) => [
    x * m[0][0] + y * m[1][0] + z * m[2][0], x * m[0][1] + y * m[1][1] + z * m[2][1], x * m[0][2] + y * m[1][2] + z * m[2][2]];
  function projetar(v, escala) {
    const persp = 1 / (1 - v[2] * 0.2);
    return [cx + v[0] * raio * persp * escala, cy + v[1] * raio * persp * escala, v[2]];
  }
  const rgba = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${Math.max(0, Math.min(1, a)).toFixed(3)})`;
  const misturar = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  const BRANCO = [235, 248, 255];

  // ---------------------------------------------------------------- desenho
  function desenharCena(x) {
    x.setTransform(dpr, 0, 0, dpr, 0, 0);
    x.clearRect(0, 0, largura, altura);
    x.globalCompositeOperation = "lighter";
    x.lineCap = "round"; x.lineJoin = "round";
    const fina = Math.max(0.55, raio / 160);
    const escala = 1 + energia * 0.03 + Math.sin(tempo * 1.3) * 0.005;
    const varredura = Math.sin(tempo * 1.2) * 0.95;

    // névoa de luz atrás de tudo
    let g = x.createRadialGradient(cx, cy, 0, cx, cy, raio * 1.45);
    g.addColorStop(0, rgba(cor2, 0.28 * est.brilho + energia * 0.15));
    g.addColorStop(0.55, rgba(cor2, 0.07 * est.brilho));
    g.addColorStop(1, rgba(cor2, 0));
    x.fillStyle = g; x.fillRect(0, 0, largura, altura);

    const mats = angCamada.map((ang) => matriz(ang, angX));
    for (const p of pecas) {
      const m = mats[p.c];
      const pts = p.pts.map((v) => projetar(aplicar(m, v), escala));
      let z = 0;
      for (const v of pts) z += v[2];
      z /= pts.length;
      const frente = (z / CAMADAS[p.c].r + 1) / 2;
      const cintila = 1 - est.cintila * (0.5 + 0.5 * Math.sin(tempo * p.vel * 3 + p.fase));
      let a = p.alfa * (0.12 + 0.88 * frente) * cintila * est.brilho * (1 - p.c * 0.12) * (1 + p.acende * 1.8);
      if (est.varre > 0.01) a *= 1 + est.varre * 2 * Math.max(0, 1 - Math.abs(p.lat - varredura) * 5);
      if (a < 0.02) continue;
      const cor = p.quente ? BRANCO : misturar(misturar(cor2, cor1, 0.25 + frente * 0.75), BRANCO, p.acende * 0.6);
      if (p.ponto || p.blocos) {
        x.fillStyle = rgba(cor, a);
        const s = (p.ponto || p.tamanho) * fina * (0.55 + frente * 0.6);
        for (const v of pts) x.fillRect(v[0] - s / 2, v[1] - s / 2, p.blocos ? s * 1.8 : s, s);
        continue;
      }
      x.beginPath();
      x.moveTo(pts[0][0], pts[0][1]);
      for (let i = 1; i < pts.length; i++) x.lineTo(pts[i][0], pts[i][1]);
      if (p.preencher) { x.fillStyle = rgba(cor2, p.preencher * a * 1.6); x.fill(); }
      x.setLineDash(p.traco ? p.traco.map((d) => d * fina) : []);
      x.strokeStyle = rgba(cor, a);
      x.lineWidth = p.largura * fina * (0.6 + frente * 0.6);
      x.stroke();
    }
    x.setLineDash([]);

    // órbitas inclinadas por fora, com marcações
    for (const an of aneisExternos) {
      const giro = tempo * an.giro * 0.2;
      x.beginPath();
      for (let i = 0; i <= 120; i++) {
        const t = (i / 120) * Math.PI * 2 * an.comp;
        const v = projetar(girar([Math.cos(t) * an.r, 0, Math.sin(t) * an.r], angY * 0.15 + giro, an.incl, an.inclZ), escala);
        if (i === 0) x.moveTo(v[0], v[1]); else x.lineTo(v[0], v[1]);
      }
      x.setLineDash([2 * fina, 5 * fina]);
      x.strokeStyle = rgba(cor1, an.alfa * est.brilho); x.lineWidth = 0.7 * fina; x.stroke();
      x.setLineDash([]);
      for (let i = 0; i < an.marcas * an.comp; i++) {
        const t = (i / an.marcas) * Math.PI * 2, d = i % 8 === 0 ? 0.06 : 0.025;
        const a1 = girar([Math.cos(t) * an.r, 0, Math.sin(t) * an.r], angY * 0.15 + giro, an.incl, an.inclZ);
        const a2 = girar([Math.cos(t) * (an.r + d), 0, Math.sin(t) * (an.r + d)], angY * 0.15 + giro, an.incl, an.inclZ);
        const frente = (a1[2] / an.r + 1) / 2;
        const p1 = projetar(a1, escala), p2 = projetar(a2, escala);
        x.strokeStyle = rgba(cor1, (0.15 + frente * 0.6) * est.brilho); x.lineWidth = (i % 8 === 0 ? 1 : 0.6) * fina;
        x.beginPath(); x.moveTo(p1[0], p1[1]); x.lineTo(p2[0], p2[1]); x.stroke();
      }
    }

    // grandes arcos de luz
    for (const arco of arcosGrandes) {
      const pts = [];
      for (let i = 0; i <= 40; i++) {
        const t = arco.ini + angNucleo * arco.giro * 0.35 + (arco.comp * i) / 40;
        pts.push(projetar(girar([Math.cos(t) * arco.r, 0, Math.sin(t) * arco.r], angY * 0.3, arco.inclX, arco.inclZ), escala));
      }
      for (let i = 1; i < pts.length; i++) { // afina nas pontas, mais forte na frente
        const f = Math.sin((i / pts.length) * Math.PI), frente = (pts[i][2] / arco.r + 1) / 2;
        x.strokeStyle = rgba(misturar(cor1, BRANCO, 0.3), (0.15 + 0.75 * frente) * f * est.brilho * (0.75 + energia * 0.5));
        x.lineWidth = arco.largura * fina * f * (0.6 + frente * 0.7);
        x.beginPath(); x.moveTo(pts[i - 1][0], pts[i - 1][1]); x.lineTo(pts[i][0], pts[i][1]); x.stroke();
      }
      // um pulso de dados correndo pelo arco
      const k = Math.floor(((tempo * arco.giro * 0.35 + arco.ini) % 1 + 1) % 1 * (pts.length - 1));
      const v = pts[k], fr = (v[2] / arco.r + 1) / 2;
      const s = fina * (2 + energia * 2) * (0.6 + fr);
      const gc = x.createRadialGradient(v[0], v[1], 0, v[0], v[1], s * 4);
      gc.addColorStop(0, rgba(BRANCO, 0.9 * est.brilho * fr)); gc.addColorStop(1, rgba(cor1, 0));
      x.fillStyle = gc; x.beginPath(); x.arc(v[0], v[1], s * 4, 0, Math.PI * 2); x.fill();
    }

    // núcleo
    for (const n of nucleoArcos) {
      x.beginPath();
      for (let i = 0; i <= 28; i++) {
        const t = n.ini + angNucleo * n.giro + (n.comp * i) / 28;
        const r = n.r * (1 - i / 70);
        const v = projetar(girar([Math.cos(t) * r, 0, Math.sin(t) * r], angNucleo * 0.25, n.incl, n.incl * 0.5), escala);
        if (i === 0) x.moveTo(v[0], v[1]); else x.lineTo(v[0], v[1]);
      }
      x.strokeStyle = rgba(misturar(cor1, BRANCO, 0.5), (0.55 + energia * 0.45) * est.brilho);
      x.lineWidth = n.largura * fina;
      x.stroke();
    }
    g = x.createRadialGradient(cx, cy, 0, cx, cy, raio * 0.38);
    g.addColorStop(0, rgba(BRANCO, 0.9 * est.brilho + energia * 0.3));
    g.addColorStop(0.15, rgba(cor1, 0.55 * est.brilho + energia * 0.25));
    g.addColorStop(0.55, rgba(cor2, 0.14));
    g.addColorStop(1, rgba(cor2, 0));
    x.fillStyle = g;
    x.beginPath(); x.arc(cx, cy, raio * 0.38, 0, Math.PI * 2); x.fill();

    for (const o of ondas) {
      x.strokeStyle = rgba(cor1, (1 - o.t) * 0.5);
      x.lineWidth = fina * 1.4;
      x.beginPath(); x.ellipse(cx, cy, raio * (0.3 + o.t * 1.15), raio * (0.3 + o.t * 1.15) * 0.95, 0, 0, Math.PI * 2); x.stroke();
    }
  }

  function desenhar() {
    // a cena vai para um canvas de apoio; o brilho (bloom) é a mesma cena reduzida e ampliada de volta
    desenharCena(bctx);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalCompositeOperation = "source-over";
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (!semBloom) {
      pctx.globalCompositeOperation = "copy";
      pctx.drawImage(buf, 0, 0, pequeno.width, pequeno.height);
      mctx.globalCompositeOperation = "copy";
      mctx.drawImage(pequeno, 0, 0, minimo.width, minimo.height);
      ctx.globalCompositeOperation = "lighter";
      ctx.imageSmoothingEnabled = true;
      ctx.globalAlpha = 0.7;
      ctx.drawImage(pequeno, 0, 0, canvas.width, canvas.height);
      ctx.globalAlpha = 0.55;
      ctx.drawImage(minimo, 0, 0, canvas.width, canvas.height);
      ctx.globalAlpha = 1;
    }
    ctx.globalCompositeOperation = "lighter";
    ctx.drawImage(buf, 0, 0);
    ctx.globalCompositeOperation = "source-over";
  }

  // ---------------------------------------------------------------- animação
  function quadro(agora) {
    if (!vivo) return;
    const dt = Math.min(0.05, (agora - (ultimoQuadro || agora)) / 1000);
    ultimoQuadro = agora;
    tempo += dt;
    if (!semBloom && !document.hidden) {
      mediaDt += (dt - mediaDt) * 0.05;
      tempoMedido += dt;
      if (tempoMedido > 3 && mediaDt > 1 / 28) semBloom = true;
    }
    for (const k in est) est[k] += (alvo[k] - est[k]) * Math.min(1, dt * 2.5);
    cor1 = misturar(cor1, alvo1, Math.min(1, dt * 3));
    cor2 = misturar(cor2, alvo2, Math.min(1, dt * 3));
    if (!arrastando) { arrasteX *= 0.94; arrasteY *= 0.94; }
    angY += (est.giro + arrasteX) * dt * 2.2;
    CAMADAS.forEach((cam, i) => (angCamada[i] = i === 0 ? angY : angCamada[i] + est.giro * cam.giro * dt * 2.2));
    angX = Math.max(-1.1, Math.min(0.8, angX + arrasteY * dt * 2));
    angNucleo += est.nucleo * dt * 2;
    energia *= Math.pow(0.12, dt);
    for (const p of acendiveis) if (p.acende > 0) p.acende = Math.max(0, p.acende - dt * 1.4);
    if (acendiveis.length && Math.random() < dt * (3 + est.cintila * 14)) acendiveis[(Math.random() * acendiveis.length) | 0].acende = 1;
    if (est.ondas > 0.5 && tempo > proximaOnda) { ondas.push({ t: 0 }); proximaOnda = tempo + 0.9; }
    ondas.forEach((o) => (o.t += dt * 0.7));
    ondas = ondas.filter((o) => o.t < 1);
    desenhar();
    quadroId = requestAnimationFrame(quadro);
  }

  function ajustar() {
    const r = canvas.getBoundingClientRect();
    dpr = Math.min(window.devicePixelRatio || 1, leve ? 1 : 2);
    largura = r.width; altura = r.height;
    canvas.width = buf.width = Math.max(1, Math.round(largura * dpr));
    canvas.height = buf.height = Math.max(1, Math.round(altura * dpr));
    pequeno.width = Math.max(1, Math.round(canvas.width / 5)); pequeno.height = Math.max(1, Math.round(canvas.height / 5));
    minimo.width = Math.max(1, Math.round(canvas.width / 14)); minimo.height = Math.max(1, Math.round(canvas.height / 14));
    cx = largura / 2; cy = altura / 2; raio = Math.min(largura, altura) * 0.34;
    const escala = largura < 160 ? 0.3 : leve ? 0.55 : 1;
    if (!pecas.length || escala !== ajustar.escala) { montar(escala); ajustar.escala = escala; }
    desenhar(); // mudar o tamanho apaga o canvas: redesenha na hora
  }
  function lerCores() {
    const css = getComputedStyle(document.body);
    const rgb = (v) => {
      const m = v.trim().match(/^#([0-9a-f]{6})$/i);
      return m ? [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16)) : null;
    };
    alvo1 = rgb(css.getPropertyValue("--c1")) || alvo1;
    alvo2 = rgb(css.getPropertyValue("--c2")) || alvo2;
  }
  function interacao() {
    const op = { signal: parar.signal };
    canvas.addEventListener("pointerdown", (e) => {
      arrastando = true; ultimoX = e.clientX; ultimoY = e.clientY; canvas.setPointerCapture?.(e.pointerId);
    }, op);
    canvas.addEventListener("pointermove", (e) => {
      if (!arrastando) return;
      arrasteX = (e.clientX - ultimoX) * 0.06; arrasteY = (e.clientY - ultimoY) * 0.06;
      ultimoX = e.clientX; ultimoY = e.clientY;
    }, op);
    addEventListener("pointerup", () => (arrastando = false), op);
    canvas.addEventListener("dblclick", () => { energia = 1; ondas.push({ t: 0 }); }, op);
  }

  // ---------------------------------------------------------------- início
  canvas = el;
  ctx = canvas.getContext("2d");
  buf = document.createElement("canvas"); bctx = buf.getContext("2d");
  pequeno = document.createElement("canvas"); pctx = pequeno.getContext("2d");
  minimo = document.createElement("canvas"); mctx = minimo.getContext("2d");
  parado = matchMedia("(prefers-reduced-motion: reduce)").matches;
  lerCores(); cor1 = alvo1; cor2 = alvo2;
  ajustar();
  const ro = new ResizeObserver(ajustar); ro.observe(canvas);
  const mo = new MutationObserver(lerCores);
  mo.observe(document.body, { attributes: true, attributeFilter: ["data-humor", "data-estado"] });
  observadores.push(ro, mo);
  interacao();
  if (!parado) quadroId = requestAnimationFrame(quadro);

  return {
    estado(nome) {
      alvo = ESTADOS[nome] || ESTADOS.parada;
      if (nome === "pensando" || nome === "ferramenta") energia = Math.max(energia, 0.6);
      if (parado) { est = { ...alvo }; lerCores(); cor1 = alvo1; cor2 = alvo2; desenhar(); }
    },
    pulso(forca = 0.05) { energia = Math.min(1, energia + forca * 3); },
    destruir() {
      vivo = false;
      cancelAnimationFrame(quadroId);
      parar.abort();
      observadores.forEach((o) => o.disconnect());
    },
  };
}
