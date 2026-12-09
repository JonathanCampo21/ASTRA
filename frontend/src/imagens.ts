// Prepara imagens coladas/anexadas no chat: reduz fotos grandes no próprio aparelho (envio mais rápido).
// Formatos que o navegador não abre (ex.: HEIC no Chrome) vão como estão: o servidor converte.
export const MAX_IMAGENS = 4;
const LADO_MAX = 2000;
const LIMITE_BRUTO = 15 * 1024 * 1024;

function lerComoDataUrl(f: Blob): Promise<string> {
  return new Promise((ok, falha) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result));
    r.onerror = () => falha(new Error("Não consegui ler a imagem."));
    r.readAsDataURL(f);
  });
}

export async function prepararImagem(f: File): Promise<string> {
  let bmp: ImageBitmap | null = null;
  try {
    bmp = await createImageBitmap(f);
  } catch {
    bmp = null;
  }
  if (!bmp) {
    if (f.size > LIMITE_BRUTO) throw new Error("Imagem grande demais (máx. 15 MB).");
    return lerComoDataUrl(f);
  }
  const escala = Math.min(1, LADO_MAX / Math.max(bmp.width, bmp.height));
  if (escala === 1 && f.size < 1.5 * 1024 * 1024 && /^image\/(png|jpeg|webp)$/.test(f.type)) {
    bmp.close();
    return lerComoDataUrl(f);
  }
  const c = document.createElement("canvas");
  c.width = Math.round(bmp.width * escala);
  c.height = Math.round(bmp.height * escala);
  const x = c.getContext("2d")!;
  x.fillStyle = "#fff"; // transparência vira branco: texto continua legível
  x.fillRect(0, 0, c.width, c.height);
  x.drawImage(bmp, 0, 0, c.width, c.height);
  bmp.close();
  return c.toDataURL("image/jpeg", 0.9);
}
