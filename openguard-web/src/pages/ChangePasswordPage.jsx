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
  const [fieldErrors, setFieldErrors] = useState({ current: "", next: "", confirm: "" });
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    const nextErrors = { current: "", next: "", confirm: "" };
    if (!current) {
      nextErrors.current = t("errPasswordRequired");
    }
    if (!next) {
      nextErrors.next = t("errPasswordRequired");
    } else if (next.length < 10) {
      nextErrors.next = t("errPasswordTooShort", { n: next.length });
    } else if (next === current) {
      nextErrors.next = t("changePwSame");
    }
    if (!confirm) {
      nextErrors.confirm = t("errPasswordRequired");
    } else if (next !== confirm) {
      nextErrors.confirm = t("changePwMismatch");
    }
    if (nextErrors.current || nextErrors.next || nextErrors.confirm) {
      setFieldErrors(nextErrors);
      return;
    }
    setFieldErrors({ current: "", next: "", confirm: "" });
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

        <form onSubmit={handleSubmit} className="auth-form" noValidate>
          <label>
            {t("changePwCurrent")}
            <input
              className={`input${fieldErrors.current ? " input-error" : ""}`}
              type="password"
              autoComplete="current-password"
              value={current}
              onChange={(e) => {
                setCurrent(e.target.value);
                if (fieldErrors.current) setFieldErrors((p) => ({ ...p, current: "" }));
              }}
              autoFocus
            />
            {fieldErrors.current && (
              <span className="field-error" role="alert">
                {fieldErrors.current}
              </span>
            )}
          </label>
          <label>
            {t("changePwNew")}
            <input
              className={`input${fieldErrors.next ? " input-error" : ""}`}
              type="password"
              autoComplete="new-password"
              value={next}
              onChange={(e) => {
                setNext(e.target.value);
                if (fieldErrors.next) setFieldErrors((p) => ({ ...p, next: "" }));
              }}
            />
            {fieldErrors.next && (
              <span className="field-error" role="alert">
                {fieldErrors.next}
              </span>
            )}
          </label>
          <label>
            {t("changePwConfirm")}
            <input
              className={`input${fieldErrors.confirm ? " input-error" : ""}`}
              type="password"
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => {
                setConfirm(e.target.value);
                if (fieldErrors.confirm) setFieldErrors((p) => ({ ...p, confirm: "" }));
              }}
            />
            {fieldErrors.confirm && (
              <span className="field-error" role="alert">
                {fieldErrors.confirm}
              </span>
            )}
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
