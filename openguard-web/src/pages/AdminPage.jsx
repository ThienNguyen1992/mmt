import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import { IconUsers } from "../icons";

function initialsOf(value) {
  const parts = String(value || "")
    .replace(/@.*$/, "")
    .split(/[\s._-]+/)
    .filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 1).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
}

export default function AdminPage() {
  const [parents, setParents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [okMsg, setOkMsg] = useState("");

  // Form 1: Tạo tài khoản Phụ huynh
  const [parentEmail, setParentEmail] = useState("");
  const [parentPassword, setParentPassword] = useState("");
  const [creatingParent, setCreatingParent] = useState(false);

  // Form 2: Tạo hồ sơ bé cho Phụ huynh
  const [selectedParentId, setSelectedParentId] = useState("");
  const [childName, setChildName] = useState("");
  const [childAgeGroup, setChildAgeGroup] = useState("6-11");
  const [creatingChild, setCreatingChild] = useState(false);

  const loadParents = useCallback(async () => {
    try {
      const res = await api.adminListParents();
      const list = res.items || [];
      setParents(list);
      setSelectedParentId((prev) => {
        if (prev && list.some((p) => p.id === prev)) return prev;
        return list.length > 0 ? list[0].id : "";
      });
    } catch (err) {
      setError(err.message || "Không tải được danh sách phụ huynh.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadParents();
  }, [loadParents]);

  async function handleCreateParent(e) {
    e.preventDefault();
    setError("");
    setOkMsg("");
    setCreatingParent(true);
    try {
      const created = await api.adminCreateParent(parentEmail.trim(), parentPassword);
      setParentEmail("");
      setParentPassword("");
      setOkMsg(`Đã tạo tài khoản phụ huynh: ${created.email}`);
      await loadParents();
      setSelectedParentId(created.id);
    } catch (err) {
      setError(err.message || "Không thể tạo tài khoản phụ huynh.");
    } finally {
      setCreatingParent(false);
    }
  }

  async function handleCreateChild(e) {
    e.preventDefault();
    if (!selectedParentId) {
      setError("Vui lòng chọn tài khoản phụ huynh trước.");
      return;
    }
    setError("");
    setOkMsg("");
    setCreatingChild(true);
    try {
      const created = await api.adminCreateChild(
        selectedParentId,
        childName.trim(),
        childAgeGroup
      );
      setChildName("");
      const owner = parents.find((p) => p.id === selectedParentId);
      setOkMsg(
        `Đã tạo hồ sơ "${created.name}" (${created.age_group}) cho phụ huynh ${
          owner ? owner.email : created.parent_id
        }.`
      );
      await loadParents();
    } catch (err) {
      setError(err.message || "Không thể tạo hồ sơ trẻ.");
    } finally {
      setCreatingChild(false);
    }
  }

  const totalChildren = parents.reduce(
    (sum, p) => sum + (p.children ? p.children.length : 0),
    0
  );

  return (
    <div className="page">
      {error && <div className="alert alert-error">{error}</div>}
      {okMsg && <div className="alert alert-ok">{okMsg}</div>}

      <section className="stat-grid">
        <article className="stat" style={{ "--stat-accent": "#34d399" }}>
          <span className="stat-icon">
            <IconUsers />
          </span>
          <p className="stat-label">Tài khoản Phụ huynh</p>
          <p className="stat-value">{parents.length}</p>
          <p className="stat-foot">Do Quản trị viên cấp phép</p>
        </article>

        <article className="stat" style={{ "--stat-accent": "#8b5cf6" }}>
          <span className="stat-icon">
            <IconUsers />
          </span>
          <p className="stat-label">Hồ sơ trẻ đã gán</p>
          <p className="stat-value">{totalChildren}</p>
          <p className="stat-foot">Phụ huynh tự ghép thiết bị &amp; tải bộ cài</p>
        </article>
      </section>

      <div className="grid-2" style={{ marginBottom: 20 }}>
        <section className="card">
          <div className="card-head">
            <h3>1. Tạo tài khoản Phụ huynh</h3>
            <p className="muted-sm">
              Mật khẩu tối thiểu 10 ký tự, gồm chữ hoa, chữ thường và số.
            </p>
          </div>
          <form onSubmit={handleCreateParent} className="auth-form">
            <label>
              Email phụ huynh
              <input
                className="input"
                type="email"
                placeholder="phuhuynh.moi@example.com"
                value={parentEmail}
                onChange={(e) => setParentEmail(e.target.value)}
                required
              />
            </label>
            <label>
              Mật khẩu khởi tạo
              <input
                className="input"
                type="password"
                placeholder="ParentPass123!"
                value={parentPassword}
                onChange={(e) => setParentPassword(e.target.value)}
                required
              />
            </label>
            <button className="btn" type="submit" disabled={creatingParent}>
              {creatingParent ? "Đang tạo..." : "Tạo tài khoản Phụ huynh"}
            </button>
          </form>
        </section>

        <section className="card">
          <div className="card-head">
            <h3>2. Tạo hồ sơ trẻ cho Phụ huynh</h3>
            <p className="muted-sm">
              Admin chỉ tạo thông tin bé; việc ghép mã và tải Agent do Phụ huynh
              đăng nhập thực hiện.
            </p>
          </div>
          <form onSubmit={handleCreateChild} className="auth-form">
            <label>
              Chọn tài khoản Phụ huynh
              <select
                className="input"
                value={selectedParentId}
                onChange={(e) => setSelectedParentId(e.target.value)}
                required
              >
                {parents.length === 0 ? (
                  <option value="">-- Chưa có phụ huynh nào --</option>
                ) : (
                  parents.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.email} ({p.children?.length || 0} bé)
                    </option>
                  ))
                )}
              </select>
            </label>
            <label>
              Tên bé
              <input
                className="input"
                placeholder="Ví dụ: Bé Bông"
                value={childName}
                onChange={(e) => setChildName(e.target.value)}
                required
              />
            </label>
            <label>
              Nhóm tuổi
              <select
                className="input"
                value={childAgeGroup}
                onChange={(e) => setChildAgeGroup(e.target.value)}
              >
                <option value="6-11">6-11 tuổi</option>
                <option value="12-15">12-15 tuổi</option>
              </select>
            </label>
            <button
              className="btn"
              type="submit"
              disabled={creatingChild || parents.length === 0}
            >
              {creatingChild ? "Đang tạo..." : "Tạo hồ sơ trẻ"}
            </button>
          </form>
        </section>
      </div>

      <section className="card">
        <div className="card-head">
          <h3>Danh sách Phụ huynh &amp; Hồ sơ trẻ</h3>
          <p className="muted-sm">
            Phạm vi quyền Admin: chỉ quản lý danh sách tạo tài khoản Phụ huynh và
            hồ sơ trẻ, không can thiệp thiết bị hay bộ cài.
          </p>
        </div>

        {loading ? (
          <p className="muted-sm">Đang tải danh sách...</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Phụ huynh</th>
                  <th>Ngày tạo</th>
                  <th>Danh sách bé</th>
                </tr>
              </thead>
              <tbody>
                {parents.length === 0 ? (
                  <tr>
                    <td colSpan={3} className="empty-cell">
                      Chưa có tài khoản phụ huynh nào.
                    </td>
                  </tr>
                ) : (
                  parents.map((p) => (
                    <tr key={p.id}>
                      <td>
                        <div className="child-id">
                          <span className="avatar avatar-sm">
                            {initialsOf(p.email)}
                          </span>
                          <span>
                            <strong>{p.email}</strong>
                            <br />
                            <code className="mono">{p.id.slice(0, 8)}…</code>
                          </span>
                        </div>
                      </td>
                      <td>{new Date(p.created_at).toLocaleString("vi-VN")}</td>
                      <td>
                        {!p.children || p.children.length === 0 ? (
                          <span className="muted-xs">Chưa có hồ sơ trẻ</span>
                        ) : (
                          <div
                            className="row-actions"
                            style={{ flexWrap: "wrap", gap: 6 }}
                          >
                            {p.children.map((c) => (
                              <span key={c.id} className="chip chip-accent">
                                {c.name} ({c.age_group})
                              </span>
                            ))}
                          </div>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
