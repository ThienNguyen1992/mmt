import { useEffect, useState } from "react";
import { api, setStoredCsrf } from "./api/client";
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
} from "./icons";

const PAGE_META = {
  admin: {
    title: "Quản trị hệ thống",
    sub: "Chỉ tạo tài khoản Phụ huynh và tạo hồ sơ trẻ cho Phụ huynh.",
  },
  overview: {
    title: "Tổng quan gia đình",
    sub: "Giám sát thiết bị, thời gian sử dụng và yêu cầu của trẻ.",
  },
  policy: {
    title: "Luật & Lịch",
    sub: "Hạn mức, lịch tuần và bộ lọc tên miền cho thiết bị.",
  },
  reports: {
    title: "Báo cáo sử dụng",
    sub: "Dữ liệu chi tiết về ứng dụng, tên miền và lượt chặn.",
  },
  requests: {
    title: "Yêu cầu từ trẻ",
    sub: "Duyệt xin thêm giờ hoặc báo chặn nhầm (NT3).",
  },
  audit: {
    title: "Audit Log",
    sub: "Nhật ký thao tác chỉ đọc — minh bạch theo NT5.",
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
  const [user, setUser] = useState(null);
  const [booting, setBooting] = useState(true);
  const [tab, setTab] = useState("overview");
  const [selectedDeviceId, setSelectedDeviceId] = useState("");
  const [selectedChild, setSelectedChild] = useState({ id: "", name: "" });

  useEffect(() => {
    async function checkSession() {
      try {
        const me = await api.me();
        setUser(me);
        if (me?.role === "admin") {
          setTab("admin");
        }
      } catch {
        setUser(null);
      } finally {
        setBooting(false);
      }
    }
    checkSession();
  }, []);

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
          Đang kiểm tra phiên đăng nhập...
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
          setTab(me?.role === "admin" ? "admin" : "overview");
        }}
      />
    );
  }

  const isAdmin = user.role === "admin";
  const isParent = user.role === "parent";
  const activeNav = isAdmin
    ? "admin"
    : tab === "policy" || tab === "reports"
      ? "overview"
      : tab;
  const meta = PAGE_META[isAdmin ? "admin" : tab] || PAGE_META.overview;
  const title =
    !isAdmin && tab === "reports" && selectedChild.name
      ? `Báo cáo · ${selectedChild.name}`
      : meta.title;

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
              {isAdmin ? "Admin Console" : "Parent Console"}
            </span>
          </span>
        </div>

        <nav className="side-nav">
          <p className="nav-group-label">Bảng điều khiển</p>
          {isAdmin ? (
            <button
              className={`nav-item ${activeNav === "admin" ? "active" : ""}`}
              onClick={() => setTab("admin")}
            >
              <IconGrid />
              <span>Quản trị Parent &amp; Bé</span>
            </button>
          ) : (
            <>
              <button
                className={`nav-item ${activeNav === "overview" ? "active" : ""}`}
                onClick={() => setTab("overview")}
              >
                <IconGrid />
                <span>Tổng quan</span>
              </button>
              {isParent && (
                <button
                  className={`nav-item ${activeNav === "requests" ? "active" : ""}`}
                  onClick={() => setTab("requests")}
                >
                  <IconInbox />
                  <span>Yêu cầu NT3</span>
                </button>
              )}
              <button
                className={`nav-item ${activeNav === "audit" ? "active" : ""}`}
                onClick={() => setTab("audit")}
              >
                <IconActivity />
                <span>Audit Log</span>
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
            title="Đăng xuất"
            aria-label="Đăng xuất"
          >
            <IconLogout size={15} />
            <span className="btn-label">Đăng xuất</span>
          </button>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="topbar-title">
            <p className="crumb">
              OpenGuard <span>/</span>{" "}
              {activeNav === "overview" ? "Dashboard" : meta.title}
            </p>
            <h1 className="page-title">{title}</h1>
            <p className="page-sub">{meta.sub}</p>
          </div>
          <div className="topbar-right">
            <span className={`chip ${isAdmin ? "chip-amber" : isParent ? "chip-accent" : "chip-violet"}`}>
              {isAdmin ? "Quản trị viên" : isParent ? "Phụ huynh" : "Chế độ trẻ"}
            </span>
            <span className="avatar avatar-sm" aria-hidden="true">
              {initialsOf(user.email)}
            </span>
          </div>
        </header>

        <main className="content">
          {isAdmin ? (
            <AdminPage />
          ) : (
            <>
              {tab === "overview" && (
                <OverviewPage
                  user={user}
                  onOpenPolicy={(deviceId) => {
                    setSelectedDeviceId(deviceId);
                    setTab("policy");
                  }}
                  onOpenReports={(id, name) => {
                    setSelectedChild({ id, name });
                    setTab("reports");
                  }}
                  onEnterChildView={async () => {
                    const me = await api.me();
                    setUser(me);
                    setTab("overview");
                  }}
                />
              )}
              {tab === "policy" && (
                <PolicyEditorPage
                  deviceId={selectedDeviceId}
                  onBack={() => setTab("overview")}
                />
              )}
              {tab === "reports" && (
                <ReportsPage
                  childId={selectedChild.id}
                  childName={selectedChild.name}
                  user={user}
                  onBack={() => setTab("overview")}
                />
              )}
              {tab === "requests" && <RequestsPage />}
              {tab === "audit" && <AuditPage childId={user.child_id || ""} />}
            </>
          )}
        </main>
      </div>
    </div>
  );
}
