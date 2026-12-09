import type { Aviso } from "../tipos";
import { IconeFechar } from "../icones";

/** Avisos no canto da tela: lembretes ficam até você fechar; os outros somem sozinhos. */
export function Avisos({ avisos, aoFechar }: { avisos: Aviso[]; aoFechar: (id: number) => void }) {
  return (
    <div className="avisos" aria-live="assertive">
      {avisos.map((a) => (
        <div key={a.id} className={`aviso ${a.tipo || ""}`} role="status">
          <div>
            <strong>{a.titulo}</strong>
            <p>{a.texto}</p>
          </div>
          <button type="button" aria-label="Fechar aviso" onClick={() => aoFechar(a.id)}><IconeFechar /></button>
        </div>
      ))}
    </div>
  );
}
