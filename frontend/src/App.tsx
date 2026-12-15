import { useEffect, useState } from "react";
import {
  Activity,
  Bot,
  MessageSquare,
  Moon,
  ShieldCheck,
  Sparkles,
  Sun,
} from "lucide-react";
import { api } from "./api";
import type { Health } from "./types";
import { CustomerDashboard } from "./components/CustomerDashboard";
import { ManagerDashboard } from "./components/ManagerDashboard";
import { ToastStack, useToasts } from "./components/Toasts";

type View = "customer" | "manager";
type Theme = "light" | "dark";

function readView(): View {
  return window.location.hash.replace("#", "") === "manager" ? "manager" : "customer";
}

function readTheme(): Theme {
  return window.localStorage.getItem("resolvix-theme") === "dark" ? "dark" : "light";
}

export default function App() {
  const [view, setView] = useState<View>(readView);
  const [theme, setTheme] = useState<Theme>(readTheme);
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState(false);
  const { toasts, notify, dismiss } = useToasts();

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    window.localStorage.setItem("resolvix-theme", theme);
  }, [theme]);

  useEffect(() => {
    const onHashChange = () => setView(readView());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    let cancelled = false;
    const check = async () => {
      try {
        const data = await api.health();
        if (!cancelled) {
          setHealth(data);
          setHealthError(false);
        }
      } catch {
        if (!cancelled) setHealthError(true);
      }
    };
    void check();
    const interval = window.setInterval(check, 20000);
    return () => {
      cancelled = true;
      window.clearInterval(interval);
    };
  }, []);

  const changeView = (next: View) => {
    window.location.hash = next;
    setView(next);
  };

  const apiConnected = Boolean(health) && !healthError;
  const agentReady = apiConnected && Boolean(health?.llm_configured);
  const apiStatus = healthError ? "offline" : apiConnected ? "online" : "warning";
  const agentStatus = agentReady ? "online" : healthError || health ? "offline" : "warning";
  const apiLabel = healthError ? "API offline" : apiConnected ? "API connected" : "API checking";
  const agentLabel = agentReady
    ? "Agent ready"
    : healthError
      ? "Agent offline"
      : health
        ? "Agent key needed"
        : "Agent checking";

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">
            <Sparkles size={22} />
          </div>
          <div className="brand-copy">
            <span className="brand-name">Resolvix</span>
            <span className="brand-sub">IntelliSupport AI</span>
          </div>
          <button
            type="button"
            className="theme-toggle"
            onClick={() => setTheme(theme === "light" ? "dark" : "light")}
            aria-label={`Switch to ${theme === "light" ? "dark" : "light"} theme`}
            aria-pressed={theme === "dark"}
            title={`Switch to ${theme === "light" ? "dark" : "light"} theme`}
          >
            {theme === "light" ? <Moon size={18} /> : <Sun size={18} />}
          </button>
        </div>

        <div className="nav-block">
          <span className="nav-label">Workspace</span>
          <nav className="nav">
            <button
              type="button"
              className={`nav-item ${view === "customer" ? "active" : ""}`}
              onClick={() => changeView("customer")}
            >
              <span className="nav-icon">
                <MessageSquare size={18} />
              </span>
              <span>
                <strong>Customer portal</strong>
                <small>Tickets & AI chat</small>
              </span>
            </button>
            <button
              type="button"
              className={`nav-item ${view === "manager" ? "active" : ""}`}
              onClick={() => changeView("manager")}
            >
              <span className="nav-icon">
                <ShieldCheck size={18} />
              </span>
              <span>
                <strong>Manager console</strong>
                <small>Policies & approvals</small>
              </span>
            </button>
          </nav>
        </div>

        <div className="sidebar-card">
          <div className="sidebar-card-icon">
            <ShieldCheck size={18} />
          </div>
          <strong>Human in the loop</strong>
          <p>
            Sensitive replacements pause the agent until a manager approves, edits or
            rejects the action.
          </p>
        </div>

        <div className="sidebar-status">
          <div className="status-line">
            <span className={`status-dot ${apiStatus}`} />
            <Activity size={14} />
            <span>{apiLabel}</span>
          </div>
          <div className="status-line">
            <span className={`status-dot ${agentStatus}`} />
            <Bot size={14} />
            <span>{agentLabel}</span>
          </div>
        </div>

        <div className="sidebar-footer">
          <span>Resolvix · Sprint build</span>
          <span>RAG + LangGraph</span>
        </div>
      </aside>

      <main className="main">
        {view === "customer" ? (
          <CustomerDashboard notify={notify} />
        ) : (
          <ManagerDashboard notify={notify} />
        )}
        <footer className="app-footer">
          <span>Document-grounded answers · checkpointed agent state · auditable decisions</span>
        </footer>
      </main>

      <ToastStack toasts={toasts} onDismiss={dismiss} />
    </div>
  );
}
