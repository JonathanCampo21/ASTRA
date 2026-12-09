import { useEffect, useRef, type RefObject } from "react";
import { criarRedeNeural, type RedeNeural } from "../visual/rede-neural";

interface Props {
  rede: RefObject<RedeNeural | null>;
  leve: boolean;
  texto: string;
}

/** A "presença" da ASTRA: a rede neural 3D e o que ela está fazendo agora. */
export function Presenca({ rede, leve, texto }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    try {
      rede.current = criarRedeNeural(canvas.current!, { leve });
    } catch (e) {
      console.warn("rede neural indisponível", e);
    }
    return () => { rede.current?.destruir(); rede.current = null; };
  }, [rede, leve]);
  return (
    <section className="presenca" aria-live="polite">
      <div className="orbe-area">
        <canvas className="cerebro" ref={canvas} aria-hidden="true" title="Arraste para girar · dois cliques para cutucar" />
      </div>
      <p className="estado-texto">{texto}</p>
    </section>
  );
}
