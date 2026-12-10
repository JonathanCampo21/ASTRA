export type EstadoVisual = "parada" | "ouvindo" | "pensando" | "ferramenta" | "falando" | "erro";
export interface Holograma {
  estado(nome: EstadoVisual): void;
  pulso(forca?: number): void;
  destruir(): void;
}
export function criarHolograma(canvas: HTMLCanvasElement, opcoes?: { leve?: boolean }): Holograma;
