import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useI18n } from "../i18n.jsx";

export default function TotpCard({ onNotify }) {
  const { t } = useI18n();
  const [enabled, setEnabled] = useState(false);
  const [setupData, setSetupData] = useState(null);
  const [otpInput, setOtpInput] = useState("");
  const [backupCodes, setBackupCodes] = useState([]);
  const [disablePw, setDisablePw] = useState("");
  const [disableOtp, setDisableOtp] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    async function loadStatus() {
      try {
        const res = await api.getTotpStatus();
        if (!cancelled) setEnabled(Boolean(res?.totp_enabled));
      } catch {
        // Bỏ qua nếu không tải được trạng thái
      }
    }
    loadStatus();
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleStartSetup() {
    setErr("");
    setBackupCodes([]);
    setBusy(true);
    try {
      const res = await api.setupTotp();
      setSetupData(res);
      setOtpInput("");
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirmEnable(e) {
    e.preventDefault();
    setErr("");
    setBusy(true);
    try {
      const res = await api.enableTotp(otpInput);
      setEnabled(Boolean(res.totp_enabled));
      setBackupCodes(res.backup_codes || []);
      setSetupData(null);
      setOtpInput("");
      onNotify?.("success", t("totpEnabledToast"));
    } catch (e2) {
      setErr(e2.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleDisable(e) {
    e.preventDefault();
    setErr("");
    setBusy(true);
    try {
      await api.disableTotp(disablePw, disableOtp);
      setEnabled(false);
      setDisablePw("");
      setDisableOtp("");
      setBackupCodes([]);
      onNotify?.("info", t("totpDisabledToast"));
    } catch (e2) {
      setErr(e2.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card" style={{ marginTop: 16 }}>
      <div className="card-head card-head-split">
        <div className="card-head-info">
          <h3>{t("totpCardTitle")}</h3>
          <p className="muted-sm">{t("totpCardSub")}</p>
        </div>
        <span className={`badge ${enabled ? "badge-allow" : "badge-warn"}`}>
          {enabled ? t("totpEnabledBadge") : t("totpDisabledBadge")}
        </span>
      </div>

      {err && <div className="alert alert-error">{err}</div>}

      {backupCodes.length > 0 && (
        <div className="alert alert-ok" style={{ display: "block", marginBottom: 12 }}>
          <strong style={{ display: "block", marginBottom: 6 }}>{t("totpBackupWarn")}</strong>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {backupCodes.map((c) => (
              <code className="mono chip" key={c}>
                {c}
              </code>
            ))}
          </div>
        </div>
      )}

      {!enabled && !setupData && (
        <button type="button" className="btn btn-sm" disabled={busy} onClick={handleStartSetup}>
          {t("totpEnableBtn")}
        </button>
      )}

      {!enabled && setupData && (
        <div style={{ display: "grid", gap: 12 }}>
          <p className="muted-sm">{t("totpSetupStep1")}</p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 16, alignItems: "center" }}>
            {setupData.qr_data_url && (
              <img
                src={setupData.qr_data_url}
                alt="TOTP QR Code"
                style={{
                  width: 220,
                  height: 220,
                  background: "#fff",
                  padding: 12,
                  borderRadius: 10,
                }}
              />
            )}
            <div>
              <code className="mono" style={{ fontSize: "0.95rem", wordBreak: "break-all" }}>
                {setupData.secret}
              </code>
            </div>
          </div>

          <form onSubmit={handleConfirmEnable} style={{ display: "grid", gap: 6 }}>
            <label htmlFor="totp-enable-otp" className="muted-xs" style={{ margin: 0 }}>
              {t("totpSetupStep2")}
            </label>
            <div className="form-inline" style={{ alignItems: "flex-end" }}>
              <input
                id="totp-enable-otp"
                className="input mono"
                style={{ flex: "0 1 180px" }}
                placeholder="123456"
                value={otpInput}
                onChange={(e) => setOtpInput(e.target.value)}
                maxLength={6}
                required
              />
              <button type="submit" className="btn btn-sm" disabled={busy}>
                {t("totpConfirmEnableBtn")}
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setSetupData(null)}
              >
                {t("cancel")}
              </button>
            </div>
          </form>
        </div>
      )}

      {enabled && (
        <form onSubmit={handleDisable} className="form-inline" style={{ flexWrap: "wrap" }}>
          <strong className="muted-sm" style={{ width: "100%" }}>
            {t("totpDisableTitle")}
          </strong>
          <input
            className="input"
            type="password"
            placeholder={t("password")}
            value={disablePw}
            onChange={(e) => setDisablePw(e.target.value)}
            required
          />
          <input
            className="input mono"
            placeholder={t("totpCodeLabel")}
            value={disableOtp}
            onChange={(e) => setDisableOtp(e.target.value)}
            maxLength={16}
            required
          />
          <button type="submit" className="btn btn-danger btn-sm" disabled={busy}>
            {t("totpDisableBtn")}
          </button>
        </form>
      )}
    </section>
  );
}
