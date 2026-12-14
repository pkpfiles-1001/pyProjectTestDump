import { useEffect, useState } from "react";
import {
  Activity,
  Bot,
  MessageSquare,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api } from "./api";
import type { Health } from "./types";
import { CustomerDashboard } from "./components/CustomerDashboard";
import { ManagerDashboard } from "./components/ManagerDashboard";
import { ToastStack, useToasts } from "./components/Toasts";

type View = "customer" | "manager";

function readView(): View {
  return window.location.hash.replace("#", "") === "manager" ? "manager" : "customer";
}

export default function App() {
  const [view, setView] = useState<View>(readView);
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState(false);
  const { toasts, notify, dismiss } = useToasts();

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

  const agentReady = Boolean(health?.llm_configured);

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
            <span className={`status-dot ${healthError ? "offline" : "online"}`} />
            <Activity size={14} />
            <span>{healthError ? "API offline" : "API connected"}</span>
          </div>
          <div className="status-line">
            <span className={`status-dot ${agentReady ? "online" : "warning"}`} />
            <Bot size={14} />
            <span>{agentReady ? "Agent ready" : "Agent key needed"}</span>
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
