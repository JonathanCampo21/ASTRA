import { useEffect, useRef, type RefObject } from "react";
import type { RedeNeural } from "../visual/rede-neural";
import { criarHolograma } from "../visual/holograma";

interface Props {
  rede: RefObject<RedeNeural | null>;
  leve: boolean;
  texto: string;
}

/** A "presença" da ASTRA: o holograma 3D e o que ela está fazendo agora. */
export function Presenca({ rede, leve, texto }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    try {
      rede.current = criarHolograma(canvas.current!, { leve });
    } catch (e) {
      console.warn("holograma indisponível", e);
    }
    return () => { rede.current?.destruir(); rede.current = null; };
  }, [rede, leve]);
  return (
    <section className="presenca" aria-live="polite">
      <div className="orbe-area">
        <canvas className="cerebro" ref={canvas} aria-hidden="true" title="Arraste para girar" />
      </div>
      <p className="estado-texto">{texto}</p>
    </section>
  );
}
