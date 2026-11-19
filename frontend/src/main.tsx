import "@fontsource/open-sans/400.css";
import "@fontsource/open-sans/600.css";
import "@fontsource/open-sans/700.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./app/App";

const root = document.getElementById("root");
if (!root) {
  throw new Error('index.html is missing the <div id="root"> mount point');
}

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
