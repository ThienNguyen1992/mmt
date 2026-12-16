import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useI18n } from "../i18n.jsx";

function formatRequestSubject(req, t) {
  const raw = String(req?.subject || "").trim();
  const match = raw.match(/^extra_time_(\d+)min$/i);
  if (match) {
    return t("reqPlusMin", { min: match[1] });
  }
  if (req?.request_type === "extra_time") {
    const mins = req?.requested_minutes;
    return mins ? t("reqPlusMin", { min: mins }) : t("reqExtraTime");
  }
  if (raw.startsWith("wrong_block:")) {
    return raw.slice("wrong_block:".length) || "—";
  }
  return raw || "—";
}

export default function RequestsPage() {
  const { t, lang } = useI18n();
  const [items, setItems] = useState([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const typeLabels = {
    extra_time: t("typeExtraTime"),
    wrong_block: t("typeWrongBlock"),
    unblock: t("typeWrongBlock"),
    unblock_site: t("typeWrongBlock"),
  };

  const statusMap = {
    pending: { label: t("statusPending"), cls: "badge-pending" },
    approved: { label: t("statusApproved"), cls: "badge-ok" },
    rejected: { label: t("statusRejected"), cls: "badge-deny" },
    expired: { label: t("statusExpired"), cls: "badge-offline" },
    denied: { label: t("statusDenied"), cls: "badge-deny" },
  };

  async function load() {
    try {
      const res = await api.listRequests();
      setItems(res.items || []);
    } catch (e) {
      setErr(e.message);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function handleRespond(id, action) {
    setErr("");
    setMsg("");
    try {
      await api.respondRequest(id, action);
      setMsg(action === "approve" ? t("reqActionApproved") : t("reqActionDenied"));
      await load();
    } catch (e) {
      setErr(e.message);
    }
  }

  const pendingCount = items.filter((r) => r.status === "pending").length;
  const visibleItems =
    statusFilter === "all" ? items : items.filter((r) => r.status === statusFilter);

  return (
    <div className="card">
      <div className="card-head card-head-split">
        <div className="card-head-info">
          <h3>{t("recentRequests")}</h3>
          <p className="muted-sm">
            {t("requestsSummary", { total: items.length, pending: pendingCount })}
          </p>
        </div>
        <div className="audit-filter" role="group">
          {[
            ["all", t("reqFilterAll")],
            ["pending", t("statusPending")],
            ["approved", t("statusApproved")],
            ["rejected", t("statusRejected")],
            ["expired", t("statusExpired")],
          ].map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`btn btn-sm ${statusFilter === key ? "btn-secondary" : "btn-ghost"}`}
              aria-pressed={statusFilter === key}
              onClick={() => setStatusFilter(key)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {err && <div className="alert alert-error">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{t("typeCol")}</th>
              <th>{t("subjectDomainCol")}</th>
              <th>{t("minutesCol")}</th>
              <th>{t("reqDateCol")}</th>
              <th>{t("statusCol")}</th>
              <th>{t("actionsCol")}</th>
            </tr>
          </thead>
          <tbody>
            {visibleItems.length === 0 ? (
              <tr>
                <td colSpan={6} className="empty-cell">
                  {t("noRequestsYet")}
                </td>
              </tr>
            ) : (
              visibleItems.map((r) => {
                const status = statusMap[r.status] || {
                  label: r.status,
                  cls: "badge-offline",
                };
                return (
                  <tr key={r.id}>
                    <td>{typeLabels[r.request_type] || r.request_type}</td>
                    <td>{formatRequestSubject(r, t)}</td>
                    <td>
                      {r.requested_minutes
                        ? `${r.requested_minutes} ${t("minUnit")}`
                        : "—"}
                    </td>
                    <td>
                      {r.created_at
                        ? new Date(r.created_at).toLocaleString(
                            lang === "vi" ? "vi-VN" : "en-US"
                          )
                        : "—"}
                    </td>
                    <td>
                      <span className={`badge ${status.cls}`}>{status.label}</span>
                    </td>
                    <td>
                      {r.status === "pending" ? (
                        <div className="row-actions">
                          <button
                            className="btn btn-success btn-sm"
                            onClick={() => handleRespond(r.id, "approve")}
                          >
                            {t("approve")}
                          </button>
                          <button
                            className="btn btn-danger btn-sm"
                            onClick={() => handleRespond(r.id, "reject")}
                          >
                            {t("deny")}
                          </button>
                        </div>
                      ) : (
                        <span className="muted-xs">{t("resolved")}</span>
                      )}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
