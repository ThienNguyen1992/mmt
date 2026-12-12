import { useEffect, useState } from "react";
import { api } from "../api/client";
import { IconInbox, IconMonitor, IconUsers, IconWifi } from "../icons";

function initialsOf(value) {
  const parts = String(value || "")
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 1).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

export default function OverviewPage({
  user,
  onAlertsSync,
  onOpenPolicy,
  onOpenReports,
  onEnterChildView,
}) {
  const [data, setData] = useState({ children: [], pending_requests_count: 0 });
  const [newName, setNewName] = useState("");
  const [newAgeGroup, setNewAgeGroup] = useState("6-11");
  const [consentChecked, setConsentChecked] = useState(true);
  const defaultHost =
    window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1"
      ? "172.27.32.1"
      : window.location.hostname;
  const [serverHost, setServerHost] = useState(defaultHost);
  const [enrollResult, setEnrollResult] = useState(null);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  async function load() {
    try {
      const res = await api.overview();
      setData(res);
      if (onAlertsSync && Array.isArray(res.alerts)) {
        onAlertsSync(res.alerts);
      }
    } catch (e) {
      setErr(e.message);
    }
  }

  useEffect(() => {
    load();
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, []);

  async function handleCreateChild(e) {
    e.preventDefault();
    setErr("");
    setMsg("");
    try {
      await api.createChild(newName, newAgeGroup);
      setNewName("");
      setMsg("Đã thêm hồ sơ trẻ mới.");
      await load();
    } catch (e2) {
      setErr(e2.message);
    }
  }

  async function handleEnrollCode(childId) {
    setErr("");
    setEnrollResult(null);
    if (!consentChecked) {
      setErr("Vui lòng xác nhận đồng ý theo Nghị định 13/2023.");
      return;
    }
    try {
      const res = await api.createEnrollCode(childId, true);
      setEnrollResult(res);
    } catch (e2) {
      setErr(e2.message);
    }
  }

  async function handleCommand(deviceId, type, extra = {}) {
    setErr("");
    setMsg("");
    try {
      await api.sendCommand(deviceId, type, extra);
      setMsg(`Đã gửi lệnh "${type}" qua WebSocket tới thiết bị.`);
    } catch (e2) {
      setErr(e2.message);
    }
  }

  async function handleChildView(childId) {
    try {
      const res = await api.enableChildView(childId);
      onEnterChildView(res);
    } catch (e2) {
      setErr(e2.message);
    }
  }

  const children = data.children || [];
  const canManage = user.role !== "child-view";
  const totalDevices = children.reduce((n, c) => n + c.devices.length, 0);
  const onlineDevices = children.reduce(
    (n, c) => n + c.devices.filter((d) => d.is_online).length,
    0
  );
  const pending = data.pending_requests_count ?? 0;

  return (
    <div className="page">
      {err && <div className="alert alert-error">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}

      {enrollResult && (
        <div className="alert alert-ok enroll-alert">
          <span>
            <strong>Mã ghép đôi 8 ký tự:</strong>
            <span className="enroll-code">{enrollResult.code}</span>
          </span>
          <span className="muted-xs">Hết hạn: {enrollResult.expires_at}</span>
          <a
            className="btn btn-sm"
            href={`/enroll/agent-bundle?server_host=${encodeURIComponent(serverHost)}`}
            download="OpenGuardKids-Agent-Setup.zip"
            style={{ textDecoration: "none" }}
          >
            ⬇ Tải bộ cài Agent (.zip)
          </a>
        </div>
      )}

      <section className="stat-grid">
        <article className="stat" style={{ "--stat-accent": "#34d399" }}>
          <span className="stat-icon">
            <IconUsers />
          </span>
          <p className="stat-label">Hồ sơ trẻ</p>
          <p className="stat-value">{children.length}</p>
          <p className="stat-foot">Đang được giám sát</p>
        </article>

        <article className="stat" style={{ "--stat-accent": "#8b5cf6" }}>
          <span className="stat-icon">
            <IconMonitor />
          </span>
          <p className="stat-label">Thiết bị</p>
          <p className="stat-value">{totalDevices}</p>
          <p className="stat-foot">Đã ghép đôi</p>
        </article>

        <article className="stat" style={{ "--stat-accent": "#38bdf8" }}>
          <span className="stat-icon">
            <IconWifi />
          </span>
          <p className="stat-label">Đang online</p>
          <p className="stat-value">
            {onlineDevices}
            <small> / {totalDevices}</small>
          </p>
          <p className="stat-foot">
            {totalDevices === 0
              ? "Chưa có thiết bị"
              : onlineDevices === 0
                ? "Tất cả đang ngoại tuyến"
                : "Đang kết nối máy chủ"}
          </p>
        </article>

        <article className="stat" style={{ "--stat-accent": "#fbbf24" }}>
          <span className="stat-icon">
            <IconInbox />
          </span>
          <p className="stat-label">Yêu cầu chờ duyệt</p>
          <p className="stat-value">{pending}</p>
          <p className="stat-foot">
            {pending === 0 ? "Không có yêu cầu mới" : "Cần phụ huynh xử lý"}
          </p>
        </article>
      </section>

      <div className="section-head">
        <h2>Hồ sơ trẻ</h2>
        <span className="muted-sm">
          {children.length} hồ sơ · {totalDevices} thiết bị
        </span>
      </div>

      {children.length === 0 ? (
        <div className="card empty-state">
          <span className="empty-icon">
            <IconUsers size={22} />
          </span>
          <h3>Chưa có hồ sơ trẻ nào</h3>
          <p className="muted-sm">
            Tạo hồ sơ bên dưới để bắt đầu ghép đôi thiết bị và thiết lập luật sử
            dụng.
          </p>
        </div>
      ) : (
        <div className="grid-2">
          {children.map((child) => (
            <article className="card child-card" key={child.id}>
              <div className="child-head">
                <div className="child-id">
                  <span className="avatar">{initialsOf(child.name)}</span>
                  <span>
                    <h3 className="child-name">{child.name}</h3>
                    <span className="muted-xs">
                      Nhóm tuổi {child.age_group} · {child.devices.length} thiết
                      bị
                    </span>
                  </span>
                </div>
                <div className="row-actions">
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={() => onOpenReports(child.id, child.name)}
                  >
                    Báo cáo
                  </button>
                  {canManage && (
                    <>
                      <button
                        className="btn btn-sm"
                        onClick={() => handleEnrollCode(child.id)}
                      >
                        + Mã ghép đôi
                      </button>
                      <button
                        className="btn btn-ghost btn-sm"
                        onClick={() => handleChildView(child.id)}
                      >
                        Chế độ trẻ
                      </button>
                    </>
                  )}
                </div>
              </div>

              <div className="device-list">
                {child.devices.length === 0 ? (
                  <p className="empty-line">Chưa có thiết bị nào ghép đôi.</p>
                ) : (
                  child.devices.map((dev) => (
                    <div className="device" key={dev.id}>
                      <div className="device-id">
                        <span
                          className={`status-dot ${
                            dev.is_online ? "online" : "offline"
                          }`}
                        />
                        <span>
                          <span className="device-name">{dev.name}</span>
                          <span className="muted-xs block">
                            {dev.is_online ? "Đang hoạt động" : "Ngoại tuyến"}
                          </span>
                        </span>
                      </div>
                      {canManage && (
                        <div className="row-actions device-actions">
                          <button
                            className="btn btn-secondary btn-sm"
                            onClick={() => onOpenPolicy(dev.id)}
                          >
                            Luật &amp; Lịch
                          </button>
                          <button
                            className="btn btn-danger btn-sm"
                            onClick={() => handleCommand(dev.id, "lock_now")}
                          >
                            Khóa ngay
                          </button>
                          <button
                            className="btn btn-success btn-sm"
                            onClick={() => handleCommand(dev.id, "unlock")}
                          >
                            Mở khóa
                          </button>
                          <button
                            className="btn btn-ghost btn-sm"
                            onClick={() =>
                              handleCommand(dev.id, "add_minutes", {
                                minutes: 15,
                              })
                            }
                          >
                            +15 phút
                          </button>
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
            </article>
          ))}
        </div>
      )}

      {canManage && (
        <div className="grid-2 panel-row">
          <section className="card">
            <div className="card-head">
              <h3>Thêm hồ sơ trẻ</h3>
              <p className="muted-sm">
                Tạo hồ sơ mới để quản lý riêng thiết bị và luật cho từng bé.
              </p>
            </div>
            <form onSubmit={handleCreateChild} className="form-inline">
              <input
                className="input"
                placeholder="Tên của trẻ (vd: Bé An)"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                required
              />
              <select
                className="input"
                value={newAgeGroup}
                onChange={(e) => setNewAgeGroup(e.target.value)}
              >
                <option value="6-11">6-11 tuổi</option>
                <option value="12-15">12-15 tuổi</option>
              </select>
              <button className="btn" type="submit">
                Thêm trẻ
              </button>
            </form>
          </section>

          <section className="card card-glow">
            <div className="card-head">
              <h3>Cam kết &amp; Tuân thủ</h3>
              <p className="muted-sm">
                Bảo vệ dữ liệu cá nhân của trẻ theo Nghị định 13/2023/NĐ-CP.
              </p>
            </div>
            <label className="check-row">
              <input
                type="checkbox"
                checked={consentChecked}
                onChange={(e) => setConsentChecked(e.target.checked)}
              />
              <span>
                Tôi là cha mẹ/người giám hộ đồng ý cài đặt và giám sát thiết bị
                của trẻ.
              </span>
            </label>
            <p className="muted-xs">
              Mọi thao tác gửi lệnh tới thiết bị đều được ghi vào Audit Log để
              bảo đảm minh bạch.
            </p>
            <div className="form-inline" style={{ marginTop: 10 }}>
              <input
                className="input"
                value={serverHost}
                onChange={(e) => setServerHost(e.target.value)}
                placeholder="IP Server (vd 172.21.192.1)"
                title="IP Windows Host cho Hyper-V VM"
              />
              <a
                className="btn"
                href={`/enroll/agent-bundle?server_host=${encodeURIComponent(serverHost)}`}
                download="OpenGuardKids-Agent-Setup.zip"
                style={{ textDecoration: "none", whiteSpace: "nowrap" }}
              >
                ⬇ Tải bộ cài Agent (.zip)
              </a>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
