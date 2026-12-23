// Ícones em SVG (desenhados com linhas, herdam a cor do texto).
import type { ReactNode } from "react";

const Icone = ({ children }: { children: ReactNode }) => <svg viewBox="0 0 24 24" aria-hidden="true">{children}</svg>;

export const IconeVoz = () => <Icone><path d="M4 10v4h4l5 4V6L8 10H4z" /><path d="M16.5 8.5a5 5 0 0 1 0 7" /><path d="M19 6a8.5 8.5 0 0 1 0 12" /></Icone>;
export const IconeOuvir = () => <Icone><path d="M4 10v4h4l5 4V6L8 10H4z" /><path d="M16.5 8.5a5 5 0 0 1 0 7" /></Icone>;
export const IconeAparelhos = () => <Icone><rect x="7" y="2.5" width="10" height="19" rx="2.5" /><path d="M11 18h2" /></Icone>;
export const IconeMais = () => <Icone><path d="M12 5v14M5 12h14" /></Icone>;
export const IconePasta = () => <Icone><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /></Icone>;
export const IconeTelaCheia = () => <Icone><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" /></Icone>;
export const IconeAnexo = () => <Icone><path d="M21 11.5l-8.6 8.6a5.5 5.5 0 0 1-7.8-7.8l9.2-9.2a3.7 3.7 0 0 1 5.2 5.2l-9.2 9.2a1.8 1.8 0 0 1-2.6-2.6l8.5-8.5" /></Icone>;
export const IconeEnviar = () => <Icone><path d="M12 19V5M5 12l7-7 7 7" /></Icone>;
export const IconeCopiar = () => <Icone><rect x="9" y="9" width="11" height="11" rx="2" /><path d="M5 15V6a2 2 0 0 1 2-2h9" /></Icone>;
export const IconeFechar = () => <Icone><path d="M6 6l12 12M18 6L6 18" /></Icone>;
export const IconeSincronizar = () => <Icone><path d="M20 11a8 8 0 0 0-14.5-4.5L4 8" /><path d="M4 4v4h4" /><path d="M4 13a8 8 0 0 0 14.5 4.5L20 16" /><path d="M20 20v-4h-4" /></Icone>;
export const IconeLixo = () => <Icone><path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3" /></Icone>;
export const IconeArquivo = () => <Icone><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5" /></Icone>;
export const IconePastaNova = () => <Icone><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /><path d="M12 10.5v5M9.5 13h5" /></Icone>;
export const IconeSubir = () => <Icone><path d="M12 16V5M7.5 9.5L12 5l4.5 4.5M5 19h14" /></Icone>;
export const IconeOpcoes = () => <Icone><path d="M5 12h.01M12 12h.01M19 12h.01" strokeWidth="3" /></Icone>;
export const IconeVideo = () => <Icone><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M10 9.5v5l4.5-2.5z" /></Icone>;
export const IconeAudio = () => <Icone><path d="M9 18V6l10-2v12" /><circle cx="6.5" cy="18" r="2.5" /><circle cx="16.5" cy="16" r="2.5" /></Icone>;
export const IconeImagem = () => <Icone><rect x="3" y="4" width="18" height="16" rx="2" /><circle cx="8.5" cy="9.5" r="1.5" /><path d="M4 18l5.5-5 3.5 3 3-2.5 4.5 4" /></Icone>;
export const IconeCaixa = () => <Icone><rect x="4" y="3" width="16" height="18" rx="2" /><path d="M12 3v2M12 7v2M12 11v2" /><rect x="10.5" y="14.5" width="3" height="3" /></Icone>;
export const IconeMicrofone = () => <Icone><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M8.5 21h7" /></Icone>;
export const IconeConversas = () => <Icone><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-4.5 4v-4h0A1.5 1.5 0 0 1 4 14.5z" /><path d="M8 8h8M8 11.5h5" /></Icone>;
export const IconeLapis = () => <Icone><path d="M4 20h4L19 9l-4-4L4 16z" /><path d="M13.5 6.5l4 4" /></Icone>;
