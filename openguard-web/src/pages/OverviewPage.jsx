import { useEffect, useState } from "react";
import { api } from "../api/client";
import TotpCard from "../components/TotpCard";
import { useI18n } from "../i18n.jsx";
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

function formatCountdown(totalSec) {
  const sec = Math.max(0, Math.floor(totalSec));
  const hrs = Math.floor(sec / 3600);
  const mins = Math.floor((sec % 3600) / 60);
  const secs = sec % 60;
  const pad = (n) => String(n).padStart(2, "0");
  return hrs > 0 ? `${hrs}:${pad(mins)}:${pad(secs)}` : `${pad(mins)}:${pad(secs)}`;
}

export default function OverviewPage({
  user,
  onAlertsSync,
  onOpenPolicy,
  onOpenReports,
  onEnterChildView,
  onNotify,
}) {
  const { t } = useI18n();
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
  const [enrollRemainingSec, setEnrollRemainingSec] = useState(null);
  const [childCodeResult, setChildCodeResult] = useState(null);
  const [busyCmdKey, setBusyCmdKey] = useState(null);
  const [toast, setToast] = useState(null);

  async function load() {
    try {
      const res = await api.overview();
      setData(res);
      if (onAlertsSync && Array.isArray(res.alerts)) {
        onAlertsSync(res.alerts);
      }
    } catch (e) {
      setToast({ kind: "error", text: e.message });
    }
  }

  useEffect(() => {
    load();
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    if (!enrollResult?.expires_at) {
      setEnrollRemainingSec(null);
      return;
    }
    const expiresAtMs = Date.parse(enrollResult.expires_at);
    if (!Number.isFinite(expiresAtMs)) {
      setEnrollRemainingSec(null);
      return;
    }

    const updateRemaining = () => {
      const remaining = Math.ceil((expiresAtMs - Date.now()) / 1000);
      if (remaining <= 0) {
        setEnrollResult(null);
        setEnrollRemainingSec(null);
        return false;
      }
      setEnrollRemainingSec(remaining);
      return true;
    };

    if (!updateRemaining()) return;
    const timer = setInterval(updateRemaining, 1000);
    return () => clearInterval(timer);
  }, [enrollResult]);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 3500);
    return () => clearTimeout(timer);
  }, [toast]);

  async function handleCreateChild(e) {
    e.preventDefault();
    try {
      const createdName = newName;
      await api.createChild(newName, newAgeGroup);
      setNewName("");
      setToast({ kind: "ok", text: t("childCreatedMsg", { name: createdName }) });
      await load();
    } catch (e2) {
      setToast({ kind: "error", text: e2.message });
    }
  }

  async function handleEnrollCode(childId) {
    if (!consentChecked) {
      setToast({ kind: "error", text: t("confirmConsentErr") });
      return;
    }
    if (
      enrollResult &&
      enrollResult.child_id === childId &&
      enrollRemainingSec !== null &&
      enrollRemainingSec > 0
    ) {
      return;
    }
    try {
      const res = await api.createEnrollCode(childId, true);
      setEnrollResult({ ...res, child_id: childId });
    } catch (e2) {
      setToast({ kind: "error", text: e2.message });
    }
  }

  async function handleCommand(deviceId, type, extra = {}) {
    const cmdKey = `${deviceId}:${type}`;
    if (busyCmdKey === cmdKey) return;
    setBusyCmdKey(cmdKey);
    try {
      await api.sendCommand(deviceId, type, extra);
      const key = `cmd_${type}`;
      const label = t(key, extra);
      setToast({
        kind: "ok",
        text: t("commandSentMsg", { cmd: label !== key ? label : type }),
      });
    } catch (e2) {
      setToast({ kind: "error", text: e2.message });
    } finally {
      setBusyCmdKey((prev) => (prev === cmdKey ? null : prev));
    }
  }

  function handleChildView(child) {
    onEnterChildView(null, child);
  }

  async function handleChildViewCode(child) {
    try {
      const res = await api.createChildViewCode(child.id);
      setChildCodeResult(res);
    } catch (e2) {
      setToast({ kind: "error", text: e2.message });
    }
  }

  async function handleDeleteDevice(dev) {
    const confirmed = window.confirm(t("confirmDeleteDevice", { name: dev.name }));
    if (!confirmed) return;
    const cmdKey = `${dev.id}:revoke`;
    setBusyCmdKey(cmdKey);
    try {
      await api.revokeDevice(dev.id);
      setToast({ kind: "ok", text: t("deviceDeletedMsg", { name: dev.name }) });
      await load();
    } catch (e2) {
      setToast({ kind: "error", text: e2.message });
    } finally {
      setBusyCmdKey((prev) => (prev === cmdKey ? null : prev));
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
      {toast && (
        <div
          className={`toast-float ${toast.kind === "error" ? "toast-error" : "toast-ok"}`}
          role="status"
        >
          <span>{toast.text}</span>
          <button
            type="button"
            className="toast-close"
            onClick={() => setToast(null)}
            aria-label="Close"
          >
            ×
          </button>
        </div>
      )}

      {childCodeResult && (
        <div className="alert alert-ok enroll-alert">
          <span>
            <strong>{t("childViewCodeLabel")}</strong>
            <span className="enroll-code">{childCodeResult.code}</span>
            <span className="muted-xs" style={{ marginLeft: 8 }}>
              ({childCodeResult.child_name})
            </span>
          </span>
          <button
            type="button"
            className="btn btn-ghost btn-xs"
            onClick={() => setChildCodeResult(null)}
          >
            ✕
          </button>
        </div>
      )}

      {enrollResult && (
        <div className="alert alert-ok enroll-alert">
          <span>
            <strong>{t("pairingCodeLabel")}</strong>
            <span className="enroll-code">{enrollResult.code}</span>
          </span>
          <span className="muted-xs">
            {t("expires")}{" "}
            {enrollRemainingSec !== null
              ? formatCountdown(enrollRemainingSec)
              : enrollResult.expires_at}
          </span>
          {consentChecked ? (
            <a
              className="btn btn-sm"
              href={`/enroll/agent-bundle?server_host=${encodeURIComponent(serverHost)}`}
              download="OpenGuardKids-Agent-Setup.zip"
              style={{ textDecoration: "none" }}
            >
              {t("downloadInstaller")}
            </a>
          ) : (
            <button
              type="button"
              className="btn btn-sm"
              disabled
              title={t("confirmConsentErr")}
            >
              {t("downloadInstaller")}
            </button>
          )}
        </div>
      )}

      <section className="stat-grid">
        <article className="stat" style={{ "--stat-accent": "#34d399" }}>
          <span className="stat-icon">
            <IconUsers />
          </span>
          <p className="stat-label">{t("childProfiles")}</p>
          <p className="stat-value">{children.length}</p>
          <p className="stat-foot">{t("monitored")}</p>
        </article>

        <article className="stat" style={{ "--stat-accent": "#8b5cf6" }}>
          <span className="stat-icon">
            <IconMonitor />
          </span>
          <p className="stat-label">{t("devices")}</p>
          <p className="stat-value">{totalDevices}</p>
          <p className="stat-foot">{t("paired")}</p>
        </article>

        <article className="stat" style={{ "--stat-accent": "#38bdf8" }}>
          <span className="stat-icon">
            <IconWifi />
          </span>
          <p className="stat-label">{t("online")}</p>
          <p className="stat-value">
            {onlineDevices}
            <small> / {totalDevices}</small>
          </p>
          <p className="stat-foot">
            {totalDevices === 0
              ? t("noDevices")
              : onlineDevices === 0
                ? t("allOffline")
                : t("connectedToServer")}
          </p>
        </article>

        <article className="stat" style={{ "--stat-accent": "#fbbf24" }}>
          <span className="stat-icon">
            <IconInbox />
          </span>
          <p className="stat-label">{t("pendingRequests")}</p>
          <p className="stat-value">{pending}</p>
          <p className="stat-foot">
            {pending === 0 ? t("noNewRequests") : t("needsParentReview")}
          </p>
        </article>
      </section>

      <div className="section-head">
        <h2>{t("childProfiles")}</h2>
        <span className="muted-sm">
          {t("profilesDevicesSummary", { children: children.length, devices: totalDevices })}
        </span>
      </div>

      {children.length === 0 ? (
        <div className="card empty-state">
          <span className="empty-icon">
            <IconUsers size={22} />
          </span>
          <h3>{t("noChildProfiles")}</h3>
          <p className="muted-sm">{t("noChildProfilesSub")}</p>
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
                      {t("ageSummary", { age: child.age_group, count: child.devices.length })}
                    </span>
                  </span>
                </div>
                <div className="row-actions">
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={() => onOpenReports(child.id, child.name)}
                  >
                    {t("reports")}
                  </button>
                  {canManage && (
                    <>
                      <button
                        className="btn btn-sm"
                        disabled={!consentChecked}
                        title={!consentChecked ? t("confirmConsentErr") : undefined}
                        onClick={() => handleEnrollCode(child.id)}
                      >
                        {t("addPairingCode")}
                      </button>
                      <button
                        className="btn btn-ghost btn-sm"
                        onClick={() => handleChildView(child)}
                      >
                        {t("childView")}
                      </button>
                      <button
                        className="btn btn-ghost btn-sm"
                        onClick={() => handleChildViewCode(child)}
                      >
                        {t("childViewCodeBtn")}
                      </button>
                    </>
                  )}
                </div>
              </div>

              <div className="device-list">
                {child.devices.length === 0 ? (
                  <p className="empty-line">{t("noDevicesPaired")}</p>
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
                            {dev.is_online ? t("online") : t("offline")}
                          </span>
                        </span>
                      </div>
                      {canManage && (
                        <div className="row-actions device-actions">
                          <button
                            className="btn btn-secondary btn-sm"
                            onClick={() => onOpenPolicy(dev.id)}
                          >
                            {t("rulesAndSchedule")}
                          </button>
                          <button
                            className="btn btn-danger btn-sm"
                            disabled={busyCmdKey === `${dev.id}:lock_now`}
                            onClick={() => handleCommand(dev.id, "lock_now")}
                          >
                            {t("lockNow")}
                          </button>
                          <button
                            className="btn btn-success btn-sm"
                            disabled={busyCmdKey === `${dev.id}:unlock`}
                            onClick={() => handleCommand(dev.id, "unlock")}
                          >
                            {t("unlock")}
                          </button>
                          <button
                            className="btn btn-ghost btn-sm"
                            disabled={busyCmdKey === `${dev.id}:add_minutes`}
                            onClick={() =>
                              handleCommand(dev.id, "add_minutes", {
                                minutes: 15,
                              })
                            }
                          >
                            {busyCmdKey === `${dev.id}:add_minutes` ? "…" : t("plus15Min")}
                          </button>
                          <button
                            className="btn btn-danger btn-sm"
                            disabled={busyCmdKey === `${dev.id}:revoke`}
                            onClick={() => handleDeleteDevice(dev)}
                          >
                            {busyCmdKey === `${dev.id}:revoke` ? "…" : t("deleteDevice")}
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
        <>
          <div className="grid-2 panel-row">
            <section className="card">
              <div className="card-head">
                <h3>{t("addChildProfile")}</h3>
                <p className="muted-sm">{t("addChildSub")}</p>
              </div>
              <form onSubmit={handleCreateChild} className="form-inline">
                <input
                  className="input"
                  placeholder={t("childNamePlaceholder")}
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  required
                />
                <select
                  className="input"
                  value={newAgeGroup}
                  onChange={(e) => setNewAgeGroup(e.target.value)}
                >
                  <option value="6-11">{t("ages6_11")}</option>
                  <option value="12-15">{t("ages12_15")}</option>
                </select>
                <button className="btn" type="submit">
                  {t("addChildBtn")}
                </button>
              </form>
            </section>

            <section className="card card-glow">
              <div className="card-head">
                <h3>{t("consentTitle")}</h3>
                <p className="muted-sm">{t("consentSub")}</p>
              </div>
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={consentChecked}
                  onChange={(e) => setConsentChecked(e.target.checked)}
                />
                <span>{t("consentLabel")}</span>
              </label>
              <p className="muted-xs">{t("consentNote")}</p>
              <div className="form-inline" style={{ marginTop: 10 }}>
                <input
                  className="input"
                  value={serverHost}
                  onChange={(e) => setServerHost(e.target.value)}
                  placeholder={t("serverIpPlaceholder")}
                  title={t("serverIpTitle")}
                />
                {consentChecked ? (
                  <a
                    className="btn"
                    href={`/enroll/agent-bundle?server_host=${encodeURIComponent(serverHost)}`}
                    download="OpenGuardKids-Agent-Setup.zip"
                    style={{ textDecoration: "none", whiteSpace: "nowrap" }}
                  >
                    {t("downloadAgentBtn")}
                  </a>
                ) : (
                  <button
                    type="button"
                    className="btn"
                    disabled
                    title={t("confirmConsentErr")}
                    style={{ whiteSpace: "nowrap" }}
                  >
                    {t("downloadAgentBtn")}
                  </button>
                )}
              </div>
            </section>
          </div>
          <TotpCard onNotify={onNotify} />
        </>
      )}
    </div>
  );
}
