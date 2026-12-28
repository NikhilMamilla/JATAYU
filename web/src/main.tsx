import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import { App } from "./App";
import { AuthProvider } from "./auth/AuthContext";
import "./styles/tokens.css";
import "./styles/fonts.css";
import "./styles.css";
// One file per owner, each person writes only in their own: case-tabs Saket, summary Sathwik.
import "./styles/case-tabs.css";
import "./styles/summary.css";
import "./styles/steps.css";
import "./styles/engine.css";
import "./styles/clear.css";
import "./styles/ask.css";
import "./styles/fool.css";
import "./styles/desk.css";
import "./styles/log.css";
import "./styles/helper.css";
import "./styles/tools.css";
import "./styles/loader.css";
import "./styles/frame.css";
import "./styles/login.css";
import "./styles/case.css";
import "./styles/proof.css";
import "./styles/newcase.css";
import "./styles/agents.css";
import "./styles/after.css";
import "./styles/lists.css";
import "./styles/audit.css";
import "./styles/compare.css";
import "./styles/engine-page.css";
import "./styles/settings.css";
import "./styles/governance.css";
import "./styles/results.css";
import "./styles/integrity.css";
import "./styles/risk-summary.css";
import "./styles/trade-context.css";
import "./styles/consent.css";
import "./styles/print.css";
import { readTheme, showTheme } from "./ui";

showTheme(readTheme());

const root = document.getElementById("root");
if (!root) throw new Error("#root element missing in index.html");

createRoot(root).render(
  <StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <App />
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
);
