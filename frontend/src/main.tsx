import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import AppAluno from "./aluno/AppAluno";
import { areaAluno } from "./lib/api";
import { ProvedorAvisos } from "./components/ui";
import "./index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ProvedorAvisos>
      {areaAluno() ? <AppAluno /> : <App />}
    </ProvedorAvisos>
  </StrictMode>,
);
