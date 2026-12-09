export type EstadoVisual = "parada" | "pensando" | "ferramenta" | "falando" | "erro";
export interface RedeNeural {
  estado(nome: EstadoVisual): void;
  pulso(forca?: number): void;
  destruir(): void;
}
export function criarRedeNeural(canvas: HTMLCanvasElement, opcoes?: { leve?: boolean }): RedeNeural;
