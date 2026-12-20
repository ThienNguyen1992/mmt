import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import { useI18n } from "../i18n.jsx";
import { IconShield, IconUsers } from "../icons";

function initialsOf(value) {
  const parts = String(value || "")
    .replace(/@.*$/, "")
    .split(/[\s._-]+/)
    .filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 1).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
}

// Trang quản trị: chỉ quản lý tài khoản (tạo/mở khóa phụ huynh, tạo hồ sơ trẻ).
// Không có báo cáo, quy tắc hay thiết bị — server trả 403 cho admin ở các API đó.
export default function AdminPage() {
  const { t, lang } = useI18n();
  const [parents, setParents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [toast, setToast] = useState(null);

  const [parentEmail, setParentEmail] = useState("");
  const [parentPassword, setParentPassword] = useState("");
  const [creatingParent, setCreatingParent] = useState(false);

  const [selectedParentId, setSelectedParentId] = useState("");
  const [childName, setChildName] = useState("");
  const [childAgeGroup, setChildAgeGroup] = useState("6-11");
  const [creatingChild, setCreatingChild] = useState(false);
  const [unlockingId, setUnlockingId] = useState("");
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [total, setTotal] = useState(0);

  const loadParents = useCallback(async (targetPage = page) => {
    try {
      const res = await api.adminListParents(targetPage, 10);
      const list = res.items || [];
      setParents(list);
      setPage(res.page || 1);
      setPages(res.pages || 1);
      setTotal(res.total ?? list.length);
      setSelectedParentId((prev) =>
        prev && list.some((p) => p.id === prev) ? prev : list[0]?.id || ""
      );
    } catch (err) {
      setToast({ kind: "error", text: err.message });
    } finally {
      setLoading(false);
    }
  }, [page]);

  useEffect(() => {
    loadParents();
  }, [loadParents]);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 3500);
    return () => clearTimeout(timer);
  }, [toast]);

  async function handleCreateParent(e) {
    e.preventDefault();
    setCreatingParent(true);
    try {
      const created = await api.adminCreateParent(parentEmail.trim(), parentPassword);
      setParentEmail("");
      setParentPassword("");
      setToast({ kind: "ok", text: t("adminParentCreated", { email: created.email }) });
      await loadParents();
      setSelectedParentId(created.id);
    } catch (err) {
      setToast({ kind: "error", text: err.message });
    } finally {
      setCreatingParent(false);
    }
  }

  async function handleCreateChild(e) {
    e.preventDefault();
    if (!selectedParentId) {
      setToast({ kind: "error", text: t("adminPickParentFirst") });
      return;
    }
    setCreatingChild(true);
    try {
      const created = await api.adminCreateChild(
        selectedParentId,
        childName.trim(),
        childAgeGroup
      );
      setChildName("");
      const owner = parents.find((p) => p.id === selectedParentId);
      setToast({
        kind: "ok",
        text: t("adminChildCreated", {
          name: created.name,
          age: created.age_group,
          email: owner ? owner.email : created.parent_id,
        }),
      });
      await loadParents();
    } catch (err) {
      setToast({ kind: "error", text: err.message });
    } finally {
      setCreatingChild(false);
    }
  }

  async function handleUnlock(parent) {
    setUnlockingId(parent.id);
    try {
      await api.adminUnlockParent(parent.id);
      setToast({ kind: "ok", text: t("adminUnlocked", { email: parent.email }) });
      await loadParents();
    } catch (err) {
      setToast({ kind: "error", text: err.message });
    } finally {
      setUnlockingId("");
    }
  }

  const totalChildren = parents.reduce((sum, p) => sum + (p.children?.length || 0), 0);
  const lockedCount = parents.filter((p) => p.locked).length;
  const locale = lang === "vi" ? "vi-VN" : "en-US";

  return (
    <div className="page">
      {toast && (
        <div
          className={`toast-float ${toast.kind === "error" ? "toast-error" : "toast-ok"}`}
          role={toast.kind === "error" ? "alert" : "status"}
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

      <section className="stat-grid">
        <article className="stat" style={{ "--stat-accent": "#34d399" }}>
          <span className="stat-icon">
            <IconUsers />
          </span>
          <p className="stat-label">{t("adminParents")}</p>
          <p className="stat-value">{parents.length}</p>
          <p className="stat-foot">{t("adminParentsFoot")}</p>
        </article>
        <article className="stat" style={{ "--stat-accent": "#8b5cf6" }}>
          <span className="stat-icon">
            <IconUsers />
          </span>
          <p className="stat-label">{t("adminChildren")}</p>
          <p className="stat-value">{totalChildren}</p>
          <p className="stat-foot">{t("adminChildrenFoot")}</p>
        </article>
        <article className="stat" style={{ "--stat-accent": "#f59e0b" }}>
          <span className="stat-icon">
            <IconShield />
          </span>
          <p className="stat-label">{t("adminLocked")}</p>
          <p className="stat-value">{lockedCount}</p>
          <p className="stat-foot">{t("adminLockedFoot")}</p>
        </article>
      </section>

      <div className="grid-2" style={{ marginBottom: 20 }}>
        <section className="card">
          <div className="card-head">
            <h3>{t("adminCreateParent")}</h3>
            <p className="muted-sm">{t("adminCreateParentHint")}</p>
          </div>
          <form onSubmit={handleCreateParent} className="auth-form">
            <label>
              {t("adminParentEmail")}
              <input
                className="input"
                type="email"
                autoComplete="off"
                placeholder="phuhuynh.moi@example.com"
                value={parentEmail}
                onChange={(e) => setParentEmail(e.target.value)}
                required
              />
            </label>
            <label>
              {t("adminInitialPassword")}
              <input
                className="input"
                type="password"
                autoComplete="new-password"
                minLength={10}
                value={parentPassword}
                onChange={(e) => setParentPassword(e.target.value)}
                required
              />
            </label>
            <button className="btn" type="submit" disabled={creatingParent}>
              {creatingParent ? t("adminCreating") : t("adminCreateParentBtn")}
            </button>
          </form>
        </section>

        <section className="card">
          <div className="card-head">
            <h3>{t("adminCreateChild")}</h3>
            <p className="muted-sm">{t("adminCreateChildHint")}</p>
          </div>
          <form onSubmit={handleCreateChild} className="auth-form">
            <label>
              {t("adminPickParent")}
              <select
                className="input"
                value={selectedParentId}
                onChange={(e) => setSelectedParentId(e.target.value)}
                required
              >
                {parents.length === 0 ? (
                  <option value="">{t("adminNoParents")}</option>
                ) : (
                  parents.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.email} ({p.children?.length || 0})
                    </option>
                  ))
                )}
              </select>
            </label>
            <label>
              {t("adminChildName")}
              <input
                className="input"
                placeholder={t("adminChildNamePh")}
                maxLength={100}
                value={childName}
                onChange={(e) => setChildName(e.target.value)}
                required
              />
            </label>
            <label>
              {t("adminAgeGroup")}
              <select
                className="input"
                value={childAgeGroup}
                onChange={(e) => setChildAgeGroup(e.target.value)}
              >
                <option value="6-11">{t("adminAge611")}</option>
                <option value="12-15">{t("adminAge1215")}</option>
              </select>
            </label>
            <button
              className="btn"
              type="submit"
              disabled={creatingChild || parents.length === 0}
            >
              {creatingChild ? t("adminCreating") : t("adminCreateChildBtn")}
            </button>
          </form>
        </section>
      </div>

      <section className="card">
        <div className="card-head card-head-split">
          <div className="card-head-info">
            <h3>{t("adminListTitle")}</h3>
            <p className="muted-sm">{t("adminListHint")}</p>
          </div>
          <span className="chip">{total}</span>
        </div>
        {loading ? (
          <p className="muted-sm">{t("adminLoading")}</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t("adminColParent")}</th>
                  <th>{t("adminColCreated")}</th>
                  <th className="col-status">{t("adminColStatus")}</th>
                  <th>{t("adminColChildren")}</th>
                </tr>
              </thead>
              <tbody>
                {parents.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="empty-cell">
                      {t("adminEmpty")}
                    </td>
                  </tr>
                ) : (
                  parents.map((p) => (
                    <tr key={p.id}>
                      <td>
                        <div className="child-id">
                          <span className="avatar avatar-sm" aria-hidden="true">
                            {initialsOf(p.email)}
                          </span>
                          <strong>{p.email}</strong>
                        </div>
                      </td>
                      <td>{new Date(p.created_at).toLocaleDateString(locale)}</td>
                      <td className="col-status">
                        {p.locked ? (
                          <div className="row-actions col-status-actions">
                            <span className="badge badge-deny">{t("adminStatusLocked")}</span>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              disabled={unlockingId === p.id}
                              onClick={() => handleUnlock(p)}
                            >
                              {t("adminUnlock")}
                            </button>
                          </div>
                        ) : p.must_change_password ? (
                          <span className="chip chip-amber">{t("adminStatusMustChange")}</span>
                        ) : (
                          <span className="chip chip-accent">{t("adminStatusActive")}</span>
                        )}
                      </td>
                      <td>
                        {!p.children || p.children.length === 0 ? (
                          <span className="muted-xs">{t("adminNoChildren")}</span>
                        ) : (
                          <div className="admin-children-wrap">
                            {p.children.map((c) => {
                              const devCount = c.device_count || 0;
                              return (
                                <span key={c.id} className="admin-child-pill">
                                  <span className="admin-child-name">{c.name}</span>
                                  <span className="admin-child-age">{c.age_group}</span>
                                  <span
                                    className={`admin-child-dev ${
                                      devCount > 0 ? "has-dev" : "no-dev"
                                    }`}
                                  >
                                    {t("adminDevices", { n: devCount })}
                                  </span>
                                </span>
                              );
                            })}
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
        {pages > 1 && (
          <div className="pager-bar">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={page <= 1 || loading}
              onClick={() => loadParents(Math.max(1, page - 1))}
            >
              {t("pagerPrev")}
            </button>
            <span className="muted-xs">
              {t("pagerPageOf", { page, pages })}
            </span>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={page >= pages || loading}
              onClick={() => loadParents(Math.min(pages, page + 1))}
            >
              {t("pagerNext")}
            </button>
          </div>
        )}
      </section>
    </div>
  );
}
