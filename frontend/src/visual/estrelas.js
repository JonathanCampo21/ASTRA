// Céu escuro em camadas: muitas estrelas fracas, algumas médias, poucas brilhantes com halo,
// um leve deslocamento (parece que o céu gira devagar) e, de vez em quando, uma estrela cadente.
// Uso: const ceu = criarEstrelas(canvas, { leve }); ceu.destruir();

export function criarEstrelas(c, opcoes = {}) {
  const g = c.getContext("2d");
  const reduzir = matchMedia("(prefers-reduced-motion: reduce)").matches || !!opcoes.leve; // TVs têm processador fraco
  const TONS = ["#cfd8ff", "#ffffff", "#b9c8ff", "#ffe9c4", "#c9b8ff"];
  let pts = [], cadente = null, proxima = 4, w = 0, h = 0, dpr = 1, ultimo = 0, vivo = true, id = 0;
  const halo = document.createElement("canvas");
  halo.width = halo.height = 32;
  {
    const hg = halo.getContext("2d"), gr = hg.createRadialGradient(16, 16, 0, 16, 16, 16);
    gr.addColorStop(0, "rgba(255,255,255,.9)"); gr.addColorStop(0.25, "rgba(190,205,255,.35)"); gr.addColorStop(1, "rgba(190,205,255,0)");
    hg.fillStyle = gr; hg.fillRect(0, 0, 32, 32);
  }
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
    if (!vivo) return;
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
      id = requestAnimationFrame(desenhar);
    }
    g.globalAlpha = 1;
  }
  const aoRedimensionar = () => { montar(); if (reduzir) desenhar(); };
  montar(); desenhar();
  addEventListener("resize", aoRedimensionar);
  return {
    destruir() { vivo = false; cancelAnimationFrame(id); removeEventListener("resize", aoRedimensionar); },
  };
}
