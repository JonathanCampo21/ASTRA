import { useEffect, useRef, useState } from "react";
import { json } from "../api";
import { calar, falar } from "../voz";

interface EstadoVoz {
  motor: string;
  atual: string;
  ritmo: string;
  amostra: string;
  vozes: { id: string; nome: string }[];
  ritmos: { id: string; nome: string }[];
}

interface Props {
  ligada: boolean;
  aoLigar: (ligada: boolean) => void;
  aoFechar: () => void;
}

/** Menu do botão Voz: ligar a leitura, escolher a voz e o ritmo (com amostra na hora). */
export function MenuVoz({ ligada, aoLigar, aoFechar }: Props) {
  const [estado, setEstado] = useState<EstadoVoz | null>(null);
  const [tocando, setTocando] = useState("");
  const caixa = useRef<HTMLDivElement>(null);

  useEffect(() => { json<EstadoVoz>("/api/voz").then(setEstado).catch(() => {}); }, []);
  useEffect(() => { // clicar fora fecha
    const fora = (e: PointerEvent) => {
      const alvo = e.target as HTMLElement;
      if (!caixa.current?.contains(alvo) && !alvo.closest("#btn-voz")) aoFechar();
    };
    addEventListener("pointerdown", fora);
    return () => removeEventListener("pointerdown", fora);
  }, [aoFechar]);

  async function escolher(mudanca: { nome?: string; ritmo?: string }) {
    try {
      const r = await json<EstadoVoz>("/api/voz", {
        method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(mudanca),
      });
      setEstado(r);
      ouvirAmostra(r);
    } catch { /* servidor antigo: ignora */ }
  }
  function ouvirAmostra(e = estado) {
    if (!e) return;
    calar();
    setTocando(e.atual + e.ritmo);
    falar(e.amostra, { fim: () => setTocando("") });
  }
  useEffect(() => () => calar(), []);

  const natural = estado?.motor !== "navegador";
  return (
    <div className="menu-voz" ref={caixa} role="dialog" aria-label="Voz">
      <label className="interruptor">
        <span>
          <strong>Ler as respostas em voz alta</strong>
          <small>Ela fala tudo o que responder neste aparelho</small>
        </span>
        <input type="checkbox" checked={ligada} onChange={(e) => aoLigar(e.target.checked)} />
        <i aria-hidden="true" />
      </label>

      {estado && natural && (
        <>
          <h4>Voz</h4>
          <ul className="vozes">
            {estado.vozes.map((v) => {
              const [nome, desc] = v.nome.split(" · ");
              return (
                <li key={v.id}>
                  <button className={v.id === estado.atual ? "atual" : ""} onClick={() => escolher({ nome: v.id })}>
                    <span className="radio" aria-hidden="true" />
                    <span><strong>{nome}</strong><small>{desc}</small></span>
                    {v.id === estado.atual && tocando && <span className="onda" aria-label="tocando"><i /><i /><i /></span>}
                  </button>
                </li>
              );
            })}
          </ul>
          <h4>Ritmo</h4>
          <div className="ritmos" role="radiogroup">
            {estado.ritmos.map((r) => (
              <button key={r.id} role="radio" aria-checked={r.id === estado.ritmo} className={r.id === estado.ritmo ? "atual" : ""}
                onClick={() => escolher({ ritmo: r.id })}>{r.nome}</button>
            ))}
          </div>
          <button className="amostra" onClick={() => ouvirAmostra()}>{tocando ? "Tocando…" : "Ouvir amostra"}</button>
          <p className="nota">Toque numa voz para ouvir. A escolha vale para todos os aparelhos.</p>
        </>
      )}
      {estado && !natural && <p className="nota">Usando a voz do aparelho (voz.motor: navegador no config.yaml).</p>}
    </div>
  );
}
