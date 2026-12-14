import { useState } from "react";
import { api } from "../api/client";
import { useI18n } from "../i18n.jsx";
import { IconShield } from "../icons";

export default function LoginPage({ onSuccess }) {
  const { t } = useI18n();
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("phuhuynh.demo@example.com");
  const [password, setPassword] = useState("DemoPassword123!");
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setInfo("");
    setLoading(true);
    try {
      if (mode === "register") {
        await api.register(email, password);
        setInfo(t("regSuccess"));
      }
      const user = await api.login(email, password);
      onSuccess(user);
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

        <h1 className="auth-title">
          {mode === "login" ? t("parentSignIn") : t("createParentAccount")}
        </h1>
        <p className="auth-sub">
          {mode === "login" ? t("loginSub") : t("registerSub")}
        </p>

        {error && <div className="alert alert-error">{error}</div>}
        {info && <div className="alert alert-ok">{info}</div>}

        <form onSubmit={handleSubmit} className="auth-form">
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
            {mode === "register" && (
              <span className="muted-xs">{t("passwordHint")}</span>
            )}
            <input
              className="input"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </label>
          <div className="auth-actions">
            <button className="btn btn-block" type="submit" disabled={loading}>
              {loading
                ? t("processing")
                : mode === "login"
                  ? t("signIn")
                  : t("createAccount")}
            </button>
            <button
              type="button"
              className="auth-switch"
              onClick={() => {
                const next = mode === "login" ? "register" : "login";
                setMode(next);
                if (next === "register") {
                  setEmail("");
                  setPassword("");
                } else {
                  setEmail("phuhuynh.demo@example.com");
                  setPassword("DemoPassword123!");
                }
                setError("");
                setInfo("");
              }}
            >
              {mode === "login" ? t("noAccountSignup") : t("backToSignIn")}
            </button>
          </div>
        </form>

        <p className="auth-note">{t("privacyFooter")}</p>
      </div>
    </div>
  );
}
