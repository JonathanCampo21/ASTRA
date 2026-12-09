import { useEffect, useRef, useState, type FormEvent } from "react";
import { json } from "../api";
import { IconeFechar } from "../icones";

/** <dialog> nativo controlado pelo React (abre com showModal, fecha com Esc). */
function Dialogo({ aberto, aoFechar, className, children, obrigatorio = false }:
  { aberto: boolean; aoFechar: () => void; className?: string; children: React.ReactNode; obrigatorio?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    if (aberto && !d.open) d.showModal();
    if (!aberto && d.open) d.close();
  }, [aberto]);
  return (
    <dialog ref={ref} className={className} onClose={aoFechar} onCancel={(e) => obrigatorio && e.preventDefault()}>
      {children}
    </dialog>
  );
}

interface Conectar {
  rede_ativa: boolean;
  erro?: string;
  url?: string;
  url_tv?: string;
  qr?: string;
  senha_no_qr?: boolean;
}

/** QR code e instruções para abrir a ASTRA no celular e na TV. */
export function DialogoAparelhos({ aberto, aoFechar }: { aberto: boolean; aoFechar: () => void }) {
  const [c, setC] = useState<Conectar | null>(null);
  const [erro, setErro] = useState("");
  useEffect(() => {
    if (!aberto) return;
    setC(null); setErro("");
    json<Conectar>("/api/conectar").then(setC).catch((e) => setErro(e.message));
  }, [aberto]);

  let conteudo: React.ReactNode = <p className="vazio">carregando…</p>;
  if (erro) conteudo = <p className="vazio">{erro}</p>;
  else if (c && !c.rede_ativa) conteudo = (
    <>
      <p>Agora a ASTRA só aceita conexões deste computador. Para abrir no celular e na TV:</p>
      <ol className="passos">
        <li>No <code>config.yaml</code>, escolha uma senha em <code>servidor:</code> → <code>senha: "sua-senha"</code>.</li>
        <li>Feche a ASTRA e abra de novo com <code>.\astra.bat servidor --rede</code>.</li>
        <li>Clique de novo em <strong>Aparelhos</strong>: vai aparecer um QR code.</li>
      </ol>
      <p className="dica">Para ela já abrir assim junto com o Windows: <code>.\astra.bat windows instalar --rede</code>.
        Na primeira vez, o Windows pergunta se libera o acesso na rede: marque <strong>Redes privadas</strong>.</p>
    </>
  );
  else if (c?.erro) conteudo = <p>{c.erro}</p>;
  else if (c) conteudo = (
    <>
      <div className="qr-area">
        {/* o SVG do QR é gerado pelo próprio servidor da ASTRA */}
        <div className="qr" dangerouslySetInnerHTML={{ __html: c.qr || "" }} />
        <div>
          <h3>Celular ou tablet</h3>
          <p>Aponte a câmera para o QR code{c.senha_no_qr ? " (a senha já vai junto)" : ""}.
            Ou digite no navegador:<br /><code className="url">{c.url}</code></p>
          <p className="dica"><strong>Virar app:</strong> no Android, menu ⋮ → <em>Adicionar à tela inicial</em>.
            No iPhone, Safari → <em>Compartilhar</em> → <em>Adicionar à Tela de Início</em>.</p>
        </div>
      </div>
      <h3>📺 TV</h3>
      <p>Abra o navegador da TV (Samsung: <em>Internet</em>; LG: <em>Navegador da Web</em>; Android/Google TV:
        um navegador como o <em>TV Bro</em>) e digite:<br /><code className="url-tv">{c.url_tv}</code></p>
      <p className="dica">Na TV, a conversa aparece em letras grandes e ao vivo. Pergunte pelo celular e veja a resposta no telão.
        Ligue a <strong>Voz</strong> na TV para ela falar pelas caixas de som.</p>
      <p className="dica">Os aparelhos precisam estar no mesmo Wi-Fi que este PC.</p>
      <h3>🌍 Fora de casa</h3>
      <p className="dica">Instale o <strong>Tailscale</strong> (grátis) neste PC e no celular, entre com a mesma conta nos dois e rode
        <code>.\astra.bat remoto ligar</code>. Ela mostra um endereço <code>https://…ts.net</code> que abre de qualquer lugar com internet,
        só nos seus aparelhos. Com https, o microfone do celular também funciona.</p>
    </>
  );

  return (
    <Dialogo aberto={aberto} aoFechar={aoFechar} className="aparelhos">
      <div className="painel-topo">
        <h2>Usar em outros aparelhos</h2>
        <button className="fechar" aria-label="Fechar" onClick={aoFechar}><IconeFechar /></button>
      </div>
      {conteudo}
    </Dialogo>
  );
}

/** Pede a senha quando o servidor está protegido. */
export function DialogoSenha({ aberto, tv, aoEntrar }: { aberto: boolean; tv: boolean; aoEntrar: (senha: string) => void }) {
  const [senha, setSenha] = useState("");
  function entrar(e: FormEvent) {
    e.preventDefault();
    if (senha) aoEntrar(senha);
  }
  return (
    <Dialogo aberto={aberto} aoFechar={() => {}} obrigatorio>
      <form onSubmit={entrar}>
        <h2>Senha da ASTRA</h2>
        <p>{tv ? "Digite a senha definida no config.yaml do computador." : "Este servidor está protegido por senha."}</p>
        <input type="password" required autoFocus value={senha} onChange={(e) => setSenha(e.target.value)} />
        <button className="botao destaque">Entrar</button>
      </form>
    </Dialogo>
  );
}
