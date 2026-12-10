import { useState } from "react";
import { api } from "../api/client";
import { IconShield } from "../icons";

export default function LoginPage({ onSuccess }) {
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
        setInfo("Đăng ký thành công! Đang tự động đăng nhập...");
      }
      const user = await api.login(email, password);
      onSuccess(user);
    } catch (err) {
      const detail = err.message;
      setError(
        typeof detail === "string" && detail.trim()
          ? detail
          : "Thao tác thất bại, vui lòng thử lại."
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
            <span className="brand-sub">Parent Console</span>
          </span>
        </div>

        <h1 className="auth-title">
          {mode === "login" ? "Đăng nhập phụ huynh" : "Tạo tài khoản phụ huynh"}
        </h1>
        <p className="auth-sub">
          {mode === "login"
            ? "Quản lý thiết bị, thời gian sử dụng và duyệt yêu cầu của trẻ trong một bảng điều khiển duy nhất."
            : "Tạo tài khoản để bắt đầu đồng hành cùng trẻ sử dụng máy tính an toàn."}
        </p>

        {error && <div className="alert alert-error">{error}</div>}
        {info && <div className="alert alert-ok">{info}</div>}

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
            {mode === "register" && (
              <span className="muted-xs">
                Tối thiểu 10 ký tự, gồm chữ hoa, chữ thường và số
              </span>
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
                ? "Đang xử lý..."
                : mode === "login"
                  ? "Đăng nhập"
                  : "Tạo tài khoản"}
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
              {mode === "login"
                ? "Chưa có tài khoản? Đăng ký"
                : "Quay lại đăng nhập"}
            </button>
          </div>
        </form>

        <p className="auth-note">
          Dữ liệu của trẻ được bảo vệ theo Nghị định 13/2023/NĐ-CP.
        </p>
      </div>
    </div>
  );
}
