// The web app's entry point: it renders App into index.html's #root element.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import { App } from "./App.tsx";

const root = document.getElementById("root");
if (root === null) {
  throw new Error("The #root element is missing from index.html.");
}

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
