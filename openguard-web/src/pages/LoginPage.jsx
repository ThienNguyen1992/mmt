import { useState } from "react";
import { api } from "../api/client";
import { useI18n } from "../i18n.jsx";
import { IconShield } from "../icons";

export default function LoginPage({ onSuccess }) {
  const { t } = useI18n();
  const [email, setEmail] = useState("phuhuynh.demo@example.com");
  const [password, setPassword] = useState("DemoPassword123!");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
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

        <h1 className="auth-title">{t("parentSignIn")}</h1>
        <p className="auth-sub">{t("loginSub")}</p>

        {error && <div className="alert alert-error">{error}</div>}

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
              {loading ? t("processing") : t("signIn")}
            </button>
          </div>
        </form>

        <p className="auth-note">{t("privacyFooter")}</p>
      </div>
    </div>
  );
}
