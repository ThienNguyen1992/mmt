import { useEffect, useState } from "react";
import { api, apiUrl, getBackendHost } from "../api/client";
import Modal from "../components/Modal.jsx";
import TotpCard from "../components/TotpCard";
import { useI18n } from "../i18n.jsx";
import { IconInbox, IconMonitor, IconUsers, IconWifi } from "../icons";

const AGENT_HOST_FIXED = import.meta.env.VITE_AGENT_HOST_FIXED === "1";

function initialsOf(value) {
  const parts = String(value || "")
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 1).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function toDeadlineMs(entry, refNowMs) {
  if (!entry) return Number.NaN;
  if (Number.isFinite(entry.expires_in_sec)) {
    return refNowMs + Math.max(0, Number(entry.expires_in_sec)) * 1000;
  }
  return Date.parse(entry.expires_at || "");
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
  // Đồng ý phải là hành động chủ động của phụ huynh nên KHÔNG tick sẵn (Nghị định 13/2023).
  const [consentChecked, setConsentChecked] = useState(false);
  const [showConsentModal, setShowConsentModal] = useState(false);
  const defaultHost = getBackendHost("172.27.32.1");
  const [serverHost, setServerHost] = useState(defaultHost);
  // Bản online (Vercel + Render): Server tự điền tên miền công khai vào gói cài, không cần nhập IP.
  const agentBundleUrl = AGENT_HOST_FIXED
    ? apiUrl("/enroll/agent-bundle")
    : apiUrl(`/enroll/agent-bundle?server_host=${encodeURIComponent(serverHost)}`);
  const [enrollByChild, setEnrollByChild] = useState({});
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [childCodeResult, setChildCodeResult] = useState(null);
  const [busyCmdKey, setBusyCmdKey] = useState(null);
  const [toast, setToast] = useState(null);

  async function load() {
    try {
      const res = await api.overview();
      setData(res);
      const fetchedAt = Date.now();
      setEnrollByChild((prev) => {
        const nextEnroll = {};
        for (const ch of res.children || []) {
          if (ch.active_enrollment_code && ch.active_enrollment_code.code) {
            nextEnroll[ch.id] = {
              ...ch.active_enrollment_code,
              deadlineMs: toDeadlineMs(ch.active_enrollment_code, fetchedAt),
            };
          } else if (prev[ch.id]?._localAt && fetchedAt - prev[ch.id]._localAt < 5000) {
            nextEnroll[ch.id] = prev[ch.id];
          }
        }
        return nextEnroll;
      });
      setNowMs(fetchedAt);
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

  const hasActiveEnroll = Object.keys(enrollByChild).length > 0;
  useEffect(() => {
    if (!hasActiveEnroll) return undefined;
    setNowMs(Date.now());
    const timer = setInterval(() => {
      const cur = Date.now();
      setNowMs(cur);
      setEnrollByChild((prev) => {
        const next = {};
        let changed = false;
        for (const [cid, entry] of Object.entries(prev)) {
          if (Number.isFinite(entry.deadlineMs) && entry.deadlineMs > cur) {
            next[cid] = entry;
          } else {
            changed = true;
          }
        }
        return changed ? next : prev;
      });
    }, 1000);
    return () => clearInterval(timer);
  }, [hasActiveEnroll]);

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
    const existing = enrollByChild[childId];
    if (existing && Number.isFinite(existing.deadlineMs) && existing.deadlineMs > Date.now()) {
      return;
    }
    try {
      const res = await api.createEnrollCode(childId, consentChecked);
      const now = Date.now();
      setNowMs(now);
      setEnrollByChild((prev) => ({
        ...prev,
        [childId]: {
          ...res,
          deadlineMs: toDeadlineMs(res, now),
          _localAt: now,
        },
      }));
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
      await load();
    } catch (e2) {
      setToast({ kind: "error", text: e2.message });
      await load();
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
          {children.map((child) => {
            const activeEnroll = canManage ? enrollByChild[child.id] : null;
            return (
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

              {activeEnroll && (
                <div className="alert alert-ok enroll-alert" style={{ marginBottom: 0 }}>
                  <span>
                    <strong>{t("pairingCodeLabel")}</strong>
                    <span className="enroll-code">{activeEnroll.code}</span>
                  </span>
                  <span className="muted-xs">
                    {t("expires")}{" "}
                    {Number.isFinite(activeEnroll.deadlineMs)
                      ? formatCountdown(Math.max(0, Math.ceil((activeEnroll.deadlineMs - nowMs) / 1000)))
                      : activeEnroll.expires_at}
                  </span>
                  {consentChecked ? (
                    <a
                      className="btn btn-sm"
                      href={agentBundleUrl}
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
                            {" · "}
                            {dev.is_locked ? (
                              <span className="device-lock-state is-locked">
                                🔒 {t("deviceLockedLabel")}
                              </span>
                            ) : (
                              <span className="device-lock-state is-unlocked">
                                🔓 {t("deviceUnlockedLabel")}
                              </span>
                            )}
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
                          {dev.is_locked ? (
                            <button
                              className="btn btn-success btn-sm"
                              disabled={busyCmdKey === `${dev.id}:unlock`}
                              onClick={() => handleCommand(dev.id, "unlock")}
                            >
                              {busyCmdKey === `${dev.id}:unlock` ? "…" : t("unlock")}
                            </button>
                          ) : (
                            <button
                              className="btn btn-danger btn-sm"
                              disabled={busyCmdKey === `${dev.id}:lock_now`}
                              onClick={() => handleCommand(dev.id, "lock_now")}
                            >
                              {busyCmdKey === `${dev.id}:lock_now` ? "…" : t("lockNow")}
                            </button>
                          )}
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
            );
          })}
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
              <div className="card-head card-head-split">
                <div className="card-head-info">
                  <h3>{t("consentTitle")}</h3>
                  <p className="muted-sm">{t("consentSub")}</p>
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm schedule-toggle-btn"
                  onClick={() => setShowConsentModal(true)}
                >
                  {t("consentDetailsBtn")}
                </button>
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
                {!AGENT_HOST_FIXED && (
                  <input
                    className="input"
                    value={serverHost}
                    onChange={(e) => setServerHost(e.target.value)}
                    placeholder={t("serverIpPlaceholder")}
                    title={t("serverIpTitle")}
                  />
                )}
                {consentChecked ? (
                  <a
                    className="btn"
                    href={agentBundleUrl}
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

      <Modal
        open={showConsentModal}
        wide
        title={t("consentModalTitle")}
        closeLabel={t("modalCloseBtn")}
        onClose={() => setShowConsentModal(false)}
        footer={
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setShowConsentModal(false)}
            autoFocus
          >
            {t("modalCloseBtn")}
          </button>
        }
      >
        <p>{t("consentModalIntro")}</p>
        <ul className="consent-summary-list">
          <li>
            <strong>{t("consentPoint1Title")}</strong> {t("consentPoint1Body")}
          </li>
          <li>
            <strong>{t("consentPoint2Title")}</strong> {t("consentPoint2Body")}
          </li>
          <li>
            <strong>{t("consentPoint3Title")}</strong> {t("consentPoint3Body")}
          </li>
          <li>
            <strong>{t("consentPoint4Title")}</strong> {t("consentPoint4Body")}
          </li>
        </ul>
        <div className="consent-legal-box">
          <span className="muted-xs">{t("consentOfficialLabel")}</span>
          <a
            className="consent-legal-link"
            href="https://vanban.chinhphu.vn/?pageid=27160&docid=207759"
            target="_blank"
            rel="noopener noreferrer"
          >
            {t("consentOfficialLinkText")}
          </a>
        </div>
      </Modal>
    </div>
  );
}
