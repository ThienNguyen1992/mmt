import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import ConfirmModal from "../components/ConfirmModal.jsx";
import { useI18n } from "../i18n.jsx";

const REWARD_STATUS_BADGES = {
  assigned: { cls: "badge-info", key: "rewardStatusAssigned" },
  in_progress: { cls: "badge-progress", key: "rewardStatusInProgress" },
  completed_pending: { cls: "badge-warn", key: "rewardStatusPending" },
  approved: { cls: "badge-allow", key: "rewardStatusApproved" },
  rejected: { cls: "badge-deny", key: "rewardStatusRejected" },
  declined: { cls: "badge-orange", key: "rewardStatusDeclined" },
  cancelled: { cls: "badge-muted", key: "rewardStatusCancelled" },
};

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
  const [approveMinById, setApproveMinById] = useState({});
  const [err, setErr] = useState("");
  const [busyId, setBusyId] = useState("");
  const [confirmState, setConfirmState] = useState(null); // null | { kind: "delete" | "decline" | "skip", task }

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

  async function executeChildAction(task, action) {
    setBusyId(`${task.id}:${action}`);
    setErr("");
    try {
      await api.childRewardAction(
        task.id,
        action,
        action === "complete" ? noteById[task.id] || "" : ""
      );
      const toast = {
        accept: t("rewardAcceptedToast"),
        decline: t("rewardDeclinedToast"),
        skip: t("rewardDeclinedToast"),
        complete: t("rewardSubmittedToast"),
      }[action];
      onNotify?.("success", toast);
      await load();
    } catch (e2) {
      setErr(e2.message);
    } finally {
      setBusyId("");
    }
  }

  function handleChildAction(task, action) {
    if (action === "decline" || action === "skip") {
      setConfirmState({ kind: action, task });
      return;
    }
    executeChildAction(task, action);
  }

  async function handleReview(task, action) {
    const minutes = Number(approveMinById[task.id] ?? task.reward_minutes);
    if (action === "approve" && !(Number.isInteger(minutes) && minutes >= 1 && minutes <= 240)) {
      setErr(t("rewardApproveMinErr"));
      return;
    }
    setBusyId(`${task.id}:${action}`);
    setErr("");
    try {
      await api.reviewReward(task.id, action, "", action === "approve" ? minutes : null);
      onNotify?.(
        action === "approve" ? "success" : "info",
        action === "approve"
          ? t("rewardApprovedToast", { min: minutes })
          : t("rewardRejectedToast")
      );
      await load();
    } catch (e2) {
      setErr(e2.message);
    } finally {
      setBusyId("");
    }
  }

  async function executeDelete(task) {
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

  function handleDelete(task) {
    setConfirmState({ kind: "delete", task });
  }

  const confirmMeta = confirmState
    ? {
        delete: {
          title: t("rewardDeleteConfirmTitle"),
          message: t("rewardDeleteConfirm", { title: confirmState.task.title }),
          confirmLabel: t("rewardDeleteConfirmBtn"),
        },
        decline: {
          title: t("rewardDeclineConfirmTitle"),
          message: t("rewardDeclineConfirm", { title: confirmState.task.title }),
          confirmLabel: t("rewardDeclineConfirmBtn"),
        },
        skip: {
          title: t("rewardSkipConfirmTitle"),
          message: t("rewardSkipConfirm", { title: confirmState.task.title }),
          confirmLabel: t("rewardSkipConfirmBtn"),
        },
      }[confirmState.kind]
    : null;

  const isConfirmBusy = Boolean(
    confirmState &&
      busyId === `${confirmState.task.id}:${confirmState.kind === "delete" ? "del" : confirmState.kind}`
  );

  async function handleConfirmModal() {
    if (!confirmState) return;
    const { kind, task } = confirmState;
    try {
      if (kind === "delete") {
        await executeDelete(task);
      } else {
        await executeChildAction(task, kind);
      }
    } finally {
      setConfirmState(null);
    }
  }

  function renderStatusBadge(task) {
    const meta = REWARD_STATUS_BADGES[task.status] || REWARD_STATUS_BADGES.assigned;
    return (
      <span className={`badge badge-nowrap ${meta.cls}`}>
        {t(meta.key, { min: task.reward_minutes })}
      </span>
    );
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
          <form onSubmit={handleCreate} className="form-grid reward-form-grid">
            <label className="reward-field-child">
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
            <label className="reward-field-title">
              {t("rewardTitleLabel")}
              <input
                className="input"
                placeholder={t("rewardTitlePh")}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
              />
            </label>
            <label className="reward-field-min">
              {t("rewardMinutesLabel")}
              <input
                className="input"
                type="number"
                min={1}
                max={240}
                value={rewardMinutes}
                onChange={(e) => setRewardMinutes(e.target.value)}
                required
              />
            </label>
            <label className="reward-field-desc">
              {t("rewardDescLabel")}
              <input
                className="input"
                placeholder={t("rewardDescPh")}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </label>
            <div className="form-actions reward-form-actions">
              {[10, 15, 30, 45].map((m) => (
                <button
                  key={m}
                  type="button"
                  className={`btn btn-sm ${Number(rewardMinutes) === m ? "btn-success" : "btn-secondary"}`}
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
        <div className="card-head" style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
          <div>
            <h3>{t("rewardListTitle")}</h3>
            <p className="muted-sm">{t("rewardFlowHint")}</p>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={load}>
            {t("rewardRefreshBtn")}
          </button>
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
                        {!isParent && task.status === "assigned" && !task.deleted && (
                          <>
                            <button
                              type="button"
                              className="btn btn-sm"
                              disabled={busyId === `${task.id}:accept`}
                              onClick={() => handleChildAction(task, "accept")}
                            >
                              {t("rewardAcceptBtn")}
                            </button>
                            <button
                              type="button"
                              className="btn btn-ghost btn-sm"
                              disabled={busyId === `${task.id}:decline`}
                              onClick={() => handleChildAction(task, "decline")}
                            >
                              {t("rewardDeclineBtn")}
                            </button>
                          </>
                        )}
                        {!isParent && task.status === "in_progress" && (
                          <>
                            <input
                              className="input input-xs"
                              style={{ flex: "1 1 220px", minWidth: 180, maxWidth: 320, margin: 0 }}
                              placeholder={t("rewardChildNotePh")}
                              value={noteById[task.id] || ""}
                              onChange={(e) =>
                                setNoteById((prev) => ({ ...prev, [task.id]: e.target.value }))
                              }
                            />
                            <button
                              type="button"
                              className="btn btn-sm"
                              disabled={busyId === `${task.id}:complete`}
                              onClick={() => handleChildAction(task, "complete")}
                            >
                              {t("rewardMarkDoneBtn")}
                            </button>
                            <button
                              type="button"
                              className="btn btn-ghost btn-sm"
                              disabled={busyId === `${task.id}:skip`}
                              onClick={() => handleChildAction(task, "skip")}
                            >
                              {t("rewardSkipBtn")}
                            </button>
                          </>
                        )}
                        {isParent && task.status === "completed_pending" && (
                            <>
                              <input
                                className="input input-xs"
                                type="number"
                                min={1}
                                max={240}
                                title={t("rewardApproveMinLabel")}
                                aria-label={t("rewardApproveMinLabel")}
                                style={{ width: 80, margin: 0 }}
                                value={approveMinById[task.id] ?? task.reward_minutes}
                                onChange={(e) =>
                                  setApproveMinById((prev) => ({ ...prev, [task.id]: e.target.value }))
                                }
                              />
                              <button
                                type="button"
                                className="btn btn-success btn-sm"
                                disabled={busyId === `${task.id}:approve`}
                                onClick={() => handleReview(task, "approve")}
                              >
                                {t("rewardApproveBtn")}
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
                        {isParent && task.status === "assigned" && (
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm"
                            disabled={busyId === `${task.id}:del`}
                            onClick={() => handleDelete(task)}
                          >
                            {t("del")}
                          </button>
                        )}
                        {isParent && (task.status === "in_progress" || task.status === "declined") && (
                          <span className="muted-xs">{t("rewardDeleteLockedHint")}</span>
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

      <ConfirmModal
        open={Boolean(confirmState && confirmMeta)}
        title={confirmMeta?.title || ""}
        message={confirmMeta?.message || ""}
        confirmLabel={isConfirmBusy ? t("processing") : confirmMeta?.confirmLabel || ""}
        cancelLabel={t("cancel")}
        busy={isConfirmBusy}
        onConfirm={handleConfirmModal}
        onCancel={() => setConfirmState(null)}
      />
    </div>
  );
}
