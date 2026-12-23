import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import type { Modo } from "./tipos";
import "./estilo.css";
import "./nas.css";

// index.html e tv.html usam o mesmo app; o modo vem do <body data-modo="...">
const modo = (document.body.dataset.modo as Modo) || "normal";
createRoot(document.getElementById("raiz")!).render(<StrictMode><App modo={modo} /></StrictMode>);

// app instalável (só funciona em endereço seguro: localhost no PC ou https)
if ("serviceWorker" in navigator && window.isSecureContext && import.meta.env.PROD) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
