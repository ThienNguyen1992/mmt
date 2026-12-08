import { useState } from "react";
import { api } from "../api/client";
import { IconShield } from "../icons";

const DEMO_ACCOUNTS = [
  {
    label: "Quản trị viên (Admin)",
    email: "admin@example.com",
    password: "AdminPassword123!",
  },
  {
    label: "Phụ huynh mẫu",
    email: "phuhuynh.demo@example.com",
    password: "DemoPassword123!",
  },
];

export default function LoginPage({ onSuccess }) {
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
          : "Đăng nhập thất bại, vui lòng kiểm tra email và mật khẩu."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-shell">
      <div className="auth-card">
        <div className="auth-brand">
          <span className="brand-mark">
            <IconShield size={20} />
          </span>
          <span className="brand-text">
            <span className="brand-name">
              OpenGuard <em>Kids</em>
            </span>
            <span className="brand-sub">Family &amp; Admin Console</span>
          </span>
        </div>

        <h1 className="auth-title">Đăng nhập hệ thống</h1>
        <p className="auth-sub">
          Tài khoản Quản trị viên (Admin) tạo tài khoản Phụ huynh và hồ sơ trẻ.
          Phụ huynh đăng nhập để quản lý thiết bị, tải bộ cài và thiết lập luật
          giám sát.
        </p>

        <div className="row-actions" style={{ marginBottom: 14, flexWrap: "wrap" }}>
          {DEMO_ACCOUNTS.map((acc) => (
            <button
              key={acc.email}
              type="button"
              className={`btn btn-sm ${
                email === acc.email ? "btn-outline" : "btn-ghost"
              }`}
              onClick={() => {
                setEmail(acc.email);
                setPassword(acc.password);
                setError("");
              }}
            >
              {acc.label}
            </button>
          ))}
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit} className="auth-form">
          <label>
            Email
            <input
              className="input"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </label>
          <label>
            Mật khẩu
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
              {loading ? "Đang đăng nhập..." : "Đăng nhập"}
            </button>
          </div>
        </form>

        <p className="auth-note">
          Tài khoản Phụ huynh mới do Quản trị viên cấp. Dữ liệu của trẻ được bảo
          vệ theo Nghị định 13/2023/NĐ-CP.
        </p>
      </div>
    </div>
  );
}
