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
  const [error, setError] = useState("");
  const [okMsg, setOkMsg] = useState("");

  const [parentEmail, setParentEmail] = useState("");
  const [parentPassword, setParentPassword] = useState("");
  const [creatingParent, setCreatingParent] = useState(false);

  const [selectedParentId, setSelectedParentId] = useState("");
  const [childName, setChildName] = useState("");
  const [childAgeGroup, setChildAgeGroup] = useState("6-11");
  const [creatingChild, setCreatingChild] = useState(false);
  const [unlockingId, setUnlockingId] = useState("");

  const loadParents = useCallback(async () => {
    try {
      const res = await api.adminListParents();
      const list = res.items || [];
      setParents(list);
      setSelectedParentId((prev) =>
        prev && list.some((p) => p.id === prev) ? prev : list[0]?.id || ""
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadParents();
  }, [loadParents]);

  function resetMessages() {
    setError("");
    setOkMsg("");
  }

  async function handleCreateParent(e) {
    e.preventDefault();
    resetMessages();
    setCreatingParent(true);
    try {
      const created = await api.adminCreateParent(parentEmail.trim(), parentPassword);
      setParentEmail("");
      setParentPassword("");
      setOkMsg(t("adminParentCreated", { email: created.email }));
      await loadParents();
      setSelectedParentId(created.id);
    } catch (err) {
      setError(err.message);
    } finally {
      setCreatingParent(false);
    }
  }

  async function handleCreateChild(e) {
    e.preventDefault();
    if (!selectedParentId) {
      setError(t("adminPickParentFirst"));
      return;
    }
    resetMessages();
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
        t("adminChildCreated", {
          name: created.name,
          age: created.age_group,
          email: owner ? owner.email : created.parent_id,
        })
      );
      await loadParents();
    } catch (err) {
      setError(err.message);
    } finally {
      setCreatingChild(false);
    }
  }

  async function handleUnlock(parent) {
    resetMessages();
    setUnlockingId(parent.id);
    try {
      await api.adminUnlockParent(parent.id);
      setOkMsg(t("adminUnlocked", { email: parent.email }));
      await loadParents();
    } catch (err) {
      setError(err.message);
    } finally {
      setUnlockingId("");
    }
  }

  const totalChildren = parents.reduce((sum, p) => sum + (p.children?.length || 0), 0);
  const lockedCount = parents.filter((p) => p.locked).length;
  const locale = lang === "vi" ? "vi-VN" : "en-US";

  return (
    <div className="page">
      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}
      {okMsg && (
        <div className="alert alert-ok" role="status">
          {okMsg}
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
        <div className="card-head">
          <h3>{t("adminListTitle")}</h3>
          <p className="muted-sm">{t("adminListHint")}</p>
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
                  <th>{t("adminColStatus")}</th>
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
                      <td>
                        {p.locked ? (
                          <div className="row-actions" style={{ gap: 8 }}>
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
                        ) : (
                          <span className="chip chip-accent">{t("adminStatusActive")}</span>
                        )}
                      </td>
                      <td>
                        {!p.children || p.children.length === 0 ? (
                          <span className="muted-xs">{t("adminNoChildren")}</span>
                        ) : (
                          <div className="row-actions" style={{ flexWrap: "wrap", gap: 6 }}>
                            {p.children.map((c) => (
                              <span key={c.id} className="chip chip-violet">
                                {c.name} · {c.age_group} ·{" "}
                                {t("adminDevices", { n: c.device_count || 0 })}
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
