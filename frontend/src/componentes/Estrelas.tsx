import { useEffect, useRef } from "react";
import { criarEstrelas } from "../visual/estrelas";

/** Céu estrelado do fundo. */
export function Estrelas({ leve }: { leve: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const ceu = criarEstrelas(ref.current!, { leve });
    return () => ceu.destruir();
  }, [leve]);
  return <canvas id="estrelas" ref={ref} aria-hidden="true" />;
}
