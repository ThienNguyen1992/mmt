import { useState } from "react";
import { api } from "../api/client";
import { useI18n } from "../i18n.jsx";
import { IconShield } from "../icons";

export default function LoginPage({ onSuccess }) {
  const { t } = useI18n();
  const [mode, setMode] = useState("parent"); // "parent" | "child"
  const [email, setEmail] = useState("phuhuynh.demo@example.com");
  const [password, setPassword] = useState("DemoPassword123!");
  const [childCode, setChildCode] = useState("");
  const [totpChallenge, setTotpChallenge] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      if (totpChallenge) {
        const user = await api.verifyTotpLogin(totpChallenge, otpCode);
        onSuccess(user);
        return;
      }
      if (mode === "child") {
        const user = await api.childLogin(childCode.trim().toUpperCase());
        onSuccess(user);
        return;
      }
      const res = await api.login(email, password);
      if (res?.requires_totp && res?.challenge_token) {
        setTotpChallenge(res.challenge_token);
        setOtpCode("");
        return;
      }
      onSuccess(res);
    } catch (err) {
      const detail = err.message;
      setError(
        typeof detail === "string" && detail.trim()
          ? detail
          : t("actionFailed")
      );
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
              <span className="brand-sub">{t("parentConsole")}</span>
            </span>
          </div>
        </div>

        {!totpChallenge && (
          <div className="audit-filter" role="group" style={{ marginBottom: 14 }}>
            <button
              type="button"
              className={`btn btn-sm ${mode === "parent" ? "btn-secondary" : "btn-ghost"}`}
              onClick={() => {
                setMode("parent");
                setError("");
              }}
            >
              {t("loginModeParent")}
            </button>
            <button
              type="button"
              className={`btn btn-sm ${mode === "child" ? "btn-secondary" : "btn-ghost"}`}
              onClick={() => {
                setMode("child");
                setError("");
              }}
            >
              {t("loginModeChild")}
            </button>
          </div>
        )}

        <h1 className="auth-title">
          {totpChallenge
            ? t("totpLoginTitle")
            : mode === "child"
              ? t("childLoginTitle")
              : t("parentSignIn")}
        </h1>
        <p className="auth-sub">
          {totpChallenge
            ? t("totpLoginSub")
            : mode === "child"
              ? t("childLoginSub")
              : t("loginSub")}
        </p>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit} className="auth-form">
          {totpChallenge ? (
            <label>
              {t("totpCodeLabel")}
              <input
                className="input mono"
                type="text"
                placeholder="123456"
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value)}
                maxLength={16}
                autoFocus
                required
              />
            </label>
          ) : mode === "child" ? (
            <label>
              {t("childCodeLabel")}
              <input
                className="input mono"
                type="text"
                placeholder={t("childCodePlaceholder")}
                value={childCode}
                onChange={(e) => setChildCode(e.target.value.toUpperCase())}
                maxLength={16}
                required
              />
            </label>
          ) : (
            <>
              <label>
                {t("email")}
                <input
                  className="input"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </label>
              <label>
                {t("password")}
                <input
                  className="input"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </label>
            </>
          )}
          <div className="auth-actions" style={{ display: "grid", gap: 8 }}>
            <button className="btn btn-block" type="submit" disabled={loading}>
              {loading
                ? t("processing")
                : totpChallenge
                  ? t("totpVerifyBtn")
                  : mode === "child"
                    ? t("childSignIn")
                    : t("signIn")}
            </button>
            {totpChallenge && (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => {
                  setTotpChallenge("");
                  setOtpCode("");
                  setError("");
                }}
              >
                {t("totpBackLogin")}
              </button>
            )}
          </div>
        </form>

        <p className="auth-note">{t("privacyFooter")}</p>
      </div>
    </div>
  );
}
