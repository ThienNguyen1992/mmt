import { useCallback, useEffect, useRef, useState } from "react";
import { api, setStoredCsrf } from "./api/client";
import { useI18n } from "./i18n.jsx";
import AdminPage from "./pages/AdminPage";
import AuditPage from "./pages/AuditPage";
import LoginPage from "./pages/LoginPage";
import OverviewPage from "./pages/OverviewPage";
import PolicyEditorPage from "./pages/PolicyEditorPage";
import ReportsPage from "./pages/ReportsPage";
import RequestsPage from "./pages/RequestsPage";
import {
  IconActivity,
  IconGrid,
  IconInbox,
  IconLogout,
  IconShield,
  IconUsers,
} from "./icons";

// Cảnh báo an ninh (khác cảnh báo mất kết nối): có nội dung dịch sẵn theo alert_type
const SECURITY_ALERT_TYPES = new Set(["child_account_is_admin"]);

const PAGE_META = {
  overview: {
    title: "Family Overview",
    sub: "Monitor devices, screen time, and child requests.",
  },
  policy: {
    title: "Rules & Schedule",
    sub: "Daily limits, weekly schedule, and content filters for this device.",
  },
  reports: {
    title: "Usage Reports",
    sub: "Detailed breakdown of apps, domains, and blocked events.",
  },
  requests: {
    title: "Child Requests",
    sub: "Review extra time or wrongly blocked site requests.",
  },
  audit: {
    title: "Audit Log",
    sub: "Read-only activity log for full transparency.",
  },
};

function initialsOf(value) {
  const parts = String(value || "")
    .replace(/@.*$/, "")
    .split(/[\s._-]+/)
    .filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 1).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
}

export default function App() {
  const { t } = useI18n();
  const [user, setUser] = useState(null);
  const [booting, setBooting] = useState(true);
  const [tab, setTab] = useState("overview");
  const [selectedDeviceId, setSelectedDeviceId] = useState("");
  const [selectedChild, setSelectedChild] = useState({ id: "", name: "" });
  const [alerts, setAlerts] = useState([]);
  const [toast, setToast] = useState(null);
  const toastTimerRef = useRef(null);

  const showToast = useCallback((type, message) => {
    if (toastTimerRef.current) {
      clearTimeout(toastTimerRef.current);
    }
    setToast({ type, message });
    toastTimerRef.current = setTimeout(() => {
      setToast(null);
      toastTimerRef.current = null;
    }, 4500);
  }, []);

  useEffect(() => {
    return () => {
      if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    };
  }, []);

  useEffect(() => {
    async function checkSession() {
      try {
        const me = await api.me();
        setUser(me);
      } catch {
        setUser(null);
      } finally {
        setBooting(false);
      }
    }
    checkSession();
  }, []);

  useEffect(() => {
    if (!user || user.role === "admin") {
      setAlerts([]);
      return;
    }
    let cancelled = false;
    async function pollAlerts() {
      try {
        const res = await api.listDeviceAlerts();
        if (!cancelled) {
          setAlerts(res.alerts || []);
        }
      } catch {
        // Bỏ qua lỗi mạng tạm thời khi polling ngầm
      }
    }
    pollAlerts();
    const timer = setInterval(pollAlerts, 5000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [user]);

  async function handleAckAlert(alertId) {
    try {
      await api.ackDeviceAlert(alertId);
      setAlerts((prev) => prev.filter((a) => a.id !== alertId));
    } catch {
      // Giữ nguyên nếu chưa xác nhận thành công
    }
  }

  async function handleLogout() {
    try {
      await api.logout();
    } catch {
      // Ignore if session already expired
    }
    setStoredCsrf("");
    setUser(null);
    setTab("overview");
  }

  if (booting) {
    return (
      <div className="boot-screen">
        <div className="boot-card">
          <span className="boot-spinner" />
          {t("checkingSession")}
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <LoginPage
        onSuccess={async () => {
          const me = await api.me();
          setUser(me);
          setTab("overview");
        }}
      />
    );
  }

  const isAdmin = user.role === "admin";
  const isParent = user.role === "parent";
  const activeNav = tab === "policy" || tab === "reports" ? "overview" : tab;
  const pageTitleMap = {
    overview: t("pageOverviewTitle"),
    policy: t("pagePolicyTitle"),
    reports: t("pageReportsTitle"),
    requests: t("pageRequestsTitle"),
    audit: t("pageAuditTitle"),
  };
  const pageSubMap = {
    overview: t("pageOverviewSub"),
    policy: t("pagePolicySub"),
    reports: t("pageReportsSub"),
    requests: t("pageRequestsSub"),
    audit: t("pageAuditSub"),
  };
  const title = isAdmin
    ? t("pageAdminTitle")
    : tab === "reports" && selectedChild.name
      ? t("pageReportsChildTitle", { name: selectedChild.name })
      : pageTitleMap[tab] || pageTitleMap.overview;
  const sub = isAdmin ? t("pageAdminSub") : pageSubMap[tab] || pageSubMap.overview;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <span className="brand-mark">
            <IconShield size={20} />
          </span>
          <span className="brand-text">
            <span className="brand-name">
              OpenGuard <em>Kids</em>
            </span>
            <span className="brand-sub">
              {isAdmin ? t("adminConsole") : t("parentConsole")}
            </span>
          </span>
        </div>

        <nav className="side-nav">
          <p className="nav-group-label">{t("console")}</p>
          {isAdmin ? (
            <button className="nav-item active" type="button">
              <IconUsers />
              <span>{t("navAdmin")}</span>
            </button>
          ) : (
            <>
              <button
                className={`nav-item ${activeNav === "overview" ? "active" : ""}`}
                onClick={() => setTab("overview")}
              >
                <IconGrid />
                <span>{t("overview")}</span>
              </button>
              {isParent && (
                <button
                  className={`nav-item ${activeNav === "requests" ? "active" : ""}`}
                  onClick={() => setTab("requests")}
                >
                  <IconInbox />
                  <span>{t("requests")}</span>
                </button>
              )}
              <button
                className={`nav-item ${activeNav === "audit" ? "active" : ""}`}
                onClick={() => setTab("audit")}
              >
                <IconActivity />
                <span>{t("auditLog")}</span>
              </button>
            </>
          )}
        </nav>

        <div className="side-foot">
          <div className="user-card">
            <span className="user-avatar">{initialsOf(user.email)}</span>
            <span className="user-meta">
              <span className="user-email" title={user.email}>
                {user.email}
              </span>
              <span className="user-role">{user.role}</span>
            </span>
          </div>
          <button
            className="btn btn-ghost btn-sm"
            onClick={handleLogout}
            title={t("signOut")}
            aria-label={t("signOut")}
          >
            <IconLogout size={15} />
            <span className="btn-label">{t("signOut")}</span>
          </button>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="topbar-title">
            <p className="crumb">
              OpenGuard <span>/</span>{" "}
              {isAdmin
                ? t("navAdmin")
                : activeNav === "overview"
                  ? t("dashboard")
                  : pageTitleMap[tab] || pageTitleMap.overview}
            </p>
            <h1 className="page-title">{title}</h1>
            <p className="page-sub">{sub}</p>
          </div>
          <div className="topbar-right">
            <span
              className={`chip ${isAdmin ? "chip-amber" : isParent ? "chip-accent" : "chip-violet"}`}
            >
              {isAdmin ? t("roleAdmin") : isParent ? t("roleParent") : t("roleChildView")}
            </span>
            <span className="avatar avatar-sm" aria-hidden="true">
              {initialsOf(user.email)}
            </span>
          </div>
        </header>

        <main className="content">
          {alerts.length > 0 && (
            <section className="disconnect-alerts" aria-live="polite">
              {alerts.map((a) => (
                <div className="alert alert-error disconnect-alert-card" key={a.id}>
                  <div className="disconnect-alert-body">
                    <div className="disconnect-alert-head">
                      <span className="badge badge-deny">
                        {SECURITY_ALERT_TYPES.has(a.alert_type)
                          ? t("securityAlert")
                          : t("disconnectAlert")}
                      </span>
                      <strong>
                        {a.child_name} · {a.device_name}
                      </strong>
                      <span className="muted-xs">
                        {new Date(a.created_at).toLocaleString("en-US")}
                      </span>
                    </div>
                    <p className="disconnect-alert-msg">
                      {SECURITY_ALERT_TYPES.has(a.alert_type)
                        ? t(`alertMsg_${a.alert_type}`, { device: a.device_name })
                        : a.message}
                    </p>
                  </div>
                  {isParent && (
                    <button
                      className="btn btn-secondary btn-sm"
                      onClick={() => handleAckAlert(a.id)}
                    >
                      {t("dismiss")}
                    </button>
                  )}
                </div>
              ))}
            </section>
          )}
          {isAdmin && <AdminPage />}
          {!isAdmin && tab === "overview" && (
            <OverviewPage
              user={user}
              onAlertsSync={setAlerts}
              onOpenPolicy={(deviceId) => {
                setSelectedDeviceId(deviceId);
                setTab("policy");
              }}
              onOpenReports={(id, name) => {
                setSelectedChild({ id, name });
                setTab("reports");
              }}
              onEnterChildView={async (res, child) => {
                const me = await api.me();
                setUser(me);
                if (child) {
                  setSelectedChild({ id: child.id, name: child.name });
                  setTab("reports");
                } else {
                  setTab("overview");
                }
              }}
            />
          )}
          {!isAdmin && tab === "policy" && (
            <PolicyEditorPage
              deviceId={selectedDeviceId}
              onBack={() => setTab("overview")}
              onNotify={showToast}
            />
          )}
          {!isAdmin && tab === "reports" && (
            <ReportsPage
              childId={selectedChild.id}
              childName={selectedChild.name}
              user={user}
              onBack={() => setTab("overview")}
            />
          )}
          {!isAdmin && tab === "requests" && <RequestsPage />}
          {!isAdmin && tab === "audit" && <AuditPage childId={user.child_id || ""} />}
        </main>
      </div>
      {toast && (
        <div className="toast-stack" role="status" aria-live="polite">
          <div className={`toast toast-${toast.type}`}>
            <span className="toast-dot" aria-hidden="true" />
            <span className="toast-msg">{toast.message}</span>
            <button
              type="button"
              className="toast-close"
              onClick={() => setToast(null)}
              aria-label="Close notification"
            >
              ×
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
