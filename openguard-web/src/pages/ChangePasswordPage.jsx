import { useState } from "react";
import { api } from "../api/client";
import { useI18n } from "../i18n.jsx";
import { IconShield } from "../icons";

// Màn hình bắt buộc đổi mật khẩu ở lần đăng nhập đầu tiên (mật khẩu tạm do quản trị viên đặt).
export default function ChangePasswordPage({ email, onDone, onSignOut }) {
  const { t } = useI18n();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    if (next !== confirm) {
      setError(t("changePwMismatch"));
      return;
    }
    if (next === current) {
      setError(t("changePwSame"));
      return;
    }
    setLoading(true);
    try {
      await api.changePassword(current, next);
      await onDone();
    } catch (err) {
      const detail = err.message;
      setError(typeof detail === "string" && detail.trim() ? detail : t("actionFailed"));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-shell">
      <div className="auth-card">
        <div className="auth-top-row">
          <div className="auth-brand">
            <span className="brand-mark">
              <IconShield size={20} />
            </span>
            <span className="brand-text">
              <span className="brand-name">
                OpenGuard <em>Kids</em>
              </span>
              <span className="brand-sub">{email}</span>
            </span>
          </div>
        </div>

        <h1 className="auth-title">{t("changePwTitle")}</h1>
        <p className="auth-sub">{t("changePwSub")}</p>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit} className="auth-form">
          <label>
            {t("changePwCurrent")}
            <input
              className="input"
              type="password"
              autoComplete="current-password"
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
              autoFocus
              required
            />
          </label>
          <label>
            {t("changePwNew")}
            <input
              className="input"
              type="password"
              autoComplete="new-password"
              minLength={10}
              value={next}
              onChange={(e) => setNext(e.target.value)}
              required
            />
          </label>
          <label>
            {t("changePwConfirm")}
            <input
              className="input"
              type="password"
              autoComplete="new-password"
              minLength={10}
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              required
            />
          </label>
          <div className="auth-actions" style={{ display: "grid", gap: 8 }}>
            <button className="btn btn-block" type="submit" disabled={loading}>
              {loading ? t("processing") : t("changePwBtn")}
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={onSignOut}>
              {t("signOut")}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
