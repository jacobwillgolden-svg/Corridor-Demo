import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { ErrorBoundary } from "./ErrorBoundary";
import "./tokens.css";
import "./App.css";
import "./call/his-voice.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ErrorBoundary
      instead={
        <main className="page-broken">
          <h1>The payments desk closed for a moment</h1>
          <p>Reload the page to open it again. No money moves here, real or simulated, without a clear yes.</p>
          <button type="button" className="primary" onClick={() => window.location.reload()}>
            Reload
          </button>
        </main>
      }
    >
      <App />
    </ErrorBoundary>
  </StrictMode>,
);
