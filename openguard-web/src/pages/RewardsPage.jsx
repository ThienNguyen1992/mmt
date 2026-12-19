import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import { useI18n } from "../i18n.jsx";

export default function RewardsPage({ user, onNotify }) {
  const { t, lang } = useI18n();
  const isParent = user?.role === "parent";
  const [tasks, setTasks] = useState([]);
  const [children, setChildren] = useState([]);
  const [childId, setChildId] = useState(user?.child_id || "");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [rewardMinutes, setRewardMinutes] = useState(15);
  const [noteById, setNoteById] = useState({});
  const [err, setErr] = useState("");
  const [busyId, setBusyId] = useState("");

  const load = useCallback(async () => {
    try {
      const [rw, ov] = await Promise.all([
        api.listRewards(user?.role === "child-view" ? user?.child_id || "" : ""),
        isParent ? api.overview() : Promise.resolve({ children: [] }),
      ]);
      setTasks(rw.items || []);
      if (isParent) {
        const kids = ov.children || [];
        setChildren(kids);
        setChildId((prev) => prev || kids[0]?.id || "");
      }
    } catch (e) {
      setErr(e.message);
    }
  }, [isParent, user?.child_id, user?.role]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleCreate(e) {
    e.preventDefault();
    if (!childId || !title.trim()) return;
    setErr("");
    setBusyId("create");
    try {
      const createdTitle = title.trim();
      await api.createReward({
        child_id: childId,
        title: createdTitle,
        description: description.trim() || null,
        reward_minutes: Number(rewardMinutes) || 15,
      });
      setTitle("");
      setDescription("");
      onNotify?.("success", t("rewardCreatedToast", { title: createdTitle }));
      await load();
    } catch (e2) {
      setErr(e2.message);
    } finally {
      setBusyId("");
    }
  }

  async function handleSubmitTask(task) {
    setBusyId(task.id);
    setErr("");
    try {
      await api.submitReward(task.id, noteById[task.id] || "");
      onNotify?.("success", t("rewardSubmittedToast"));
      await load();
    } catch (e2) {
      setErr(e2.message);
    } finally {
      setBusyId("");
    }
  }

  async function handleReview(task, action) {
    setBusyId(`${task.id}:${action}`);
    setErr("");
    try {
      await api.reviewReward(task.id, action, "");
      onNotify?.(
        action === "approve" ? "success" : "info",
        action === "approve"
          ? t("rewardApprovedToast", { min: task.reward_minutes })
          : t("rewardRejectedToast")
      );
      await load();
    } catch (e2) {
      setErr(e2.message);
    } finally {
      setBusyId("");
    }
  }

  async function handleDelete(task) {
    setBusyId(`${task.id}:del`);
    setErr("");
    try {
      await api.deleteReward(task.id);
      await load();
    } catch (e2) {
      setErr(e2.message);
    } finally {
      setBusyId("");
    }
  }

  function renderStatusBadge(task) {
    if (task.status === "approved") {
      return (
        <span className="badge badge-allow">
          {t("rewardStatusApproved", { min: task.reward_minutes })}
        </span>
      );
    }
    if (task.status === "rejected") {
      return <span className="badge badge-deny">{t("rewardStatusRejected")}</span>;
    }
    if (task.status === "completed_pending") {
      return <span className="badge badge-warn">{t("rewardStatusPending")}</span>;
    }
    return <span className="badge">{t("rewardStatusAssigned")}</span>;
  }

  return (
    <div className="page">
      {err && <div className="alert alert-error">{err}</div>}

      {isParent && (
        <section className="card">
          <div className="card-head">
            <h3>{t("rewardCreateTitle")}</h3>
            <p className="muted-sm">{t("rewardCreateSub")}</p>
          </div>
          <form onSubmit={handleCreate} className="form-grid">
            <label>
              {t("childProfiles")}
              <select
                className="input"
                value={childId}
                onChange={(e) => setChildId(e.target.value)}
                required
              >
                {children.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {t("rewardTitleLabel")}
              <input
                className="input"
                placeholder={t("rewardTitlePh")}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
              />
            </label>
            <label>
              {t("rewardMinutesLabel")}
              <input
                className="input"
                type="number"
                min={1}
                max={120}
                value={rewardMinutes}
                onChange={(e) => setRewardMinutes(e.target.value)}
                required
              />
            </label>
            <label>
              {t("rewardDescLabel")}
              <input
                className="input"
                placeholder={t("rewardDescPh")}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </label>
            <div className="form-actions" style={{ gridColumn: "1 / -1", marginTop: 4 }}>
              {[10, 15, 30, 45].map((m) => (
                <button
                  key={m}
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => setRewardMinutes(m)}
                >
                  +{m}p
                </button>
              ))}
              <button
                className="btn"
                type="submit"
                disabled={busyId === "create" || children.length === 0}
              >
                {t("rewardAssignBtn")}
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="card">
        <div className="card-head">
          <h3>{t("rewardListTitle")}</h3>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>{t("reqDateCol")}</th>
                {isParent && <th>{t("childProfiles")}</th>}
                <th>{t("rewardTitleLabel")}</th>
                <th>{t("minutesCol")}</th>
                <th>{t("statusCol")}</th>
                <th>{t("actionsCol")}</th>
              </tr>
            </thead>
            <tbody>
              {tasks.length === 0 ? (
                <tr>
                  <td colSpan={isParent ? 6 : 5} className="empty-cell">
                    {t("rewardListEmpty")}
                  </td>
                </tr>
              ) : (
                tasks.map((task) => (
                  <tr key={task.id}>
                    <td>
                      {task.created_at
                        ? new Date(task.created_at).toLocaleString(lang === "vi" ? "vi-VN" : "en-US")
                        : "—"}
                    </td>
                    {isParent && <td>{task.child_name || task.child_id}</td>}
                    <td>
                      <strong>{task.title}</strong>
                      {task.description && <div className="muted-xs">{task.description}</div>}
                      {task.child_note && (
                        <div className="muted-xs">💬 {task.child_note}</div>
                      )}
                    </td>
                    <td>+{task.reward_minutes}p</td>
                    <td>{renderStatusBadge(task)}</td>
                    <td>
                      <div className="row-actions" style={{ flexWrap: "wrap" }}>
                        {!isParent && task.status === "assigned" && (
                          <>
                            <input
                              className="input input-xs"
                              style={{ maxWidth: 160, margin: 0 }}
                              placeholder={t("rewardChildNotePh")}
                              value={noteById[task.id] || ""}
                              onChange={(e) =>
                                setNoteById((prev) => ({ ...prev, [task.id]: e.target.value }))
                              }
                            />
                            <button
                              type="button"
                              className="btn btn-sm"
                              disabled={busyId === task.id}
                              onClick={() => handleSubmitTask(task)}
                            >
                              {t("rewardMarkDoneBtn")}
                            </button>
                          </>
                        )}
                        {isParent &&
                          (task.status === "assigned" || task.status === "completed_pending") && (
                            <>
                              <button
                                type="button"
                                className="btn btn-success btn-sm"
                                disabled={busyId === `${task.id}:approve`}
                                onClick={() => handleReview(task, "approve")}
                              >
                                {t("rewardApproveBtn", { min: task.reward_minutes })}
                              </button>
                              <button
                                type="button"
                                className="btn btn-danger btn-sm"
                                disabled={busyId === `${task.id}:reject`}
                                onClick={() => handleReview(task, "reject")}
                              >
                                {t("rewardRejectBtn")}
                              </button>
                            </>
                          )}
                        {isParent && (
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm"
                            disabled={busyId === `${task.id}:del`}
                            onClick={() => handleDelete(task)}
                          >
                            {t("del")}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
