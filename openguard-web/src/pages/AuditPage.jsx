import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useI18n } from "../i18n.jsx";

function prettyValue(value) {
  if (!value) return "";
  try {
    return JSON.stringify(JSON.parse(value), null, 2);
  } catch {
    return value;
  }
}

export default function AuditPage({ childId = "" }) {
  const { t, lang } = useI18n();
  const [logs, setLogs] = useState([]);
  const [err, setErr] = useState("");
  const [onlyPolicy, setOnlyPolicy] = useState(false);

  const roleLabels = {
    parent: t("roleParent"),
    child: t("roleChild"),
    child_view: t("roleChildView"),
    agent: t("roleDevice"),
    admin: t("roleAdmin"),
  };

  function formatActionLabel(action) {
    if (!action) return "—";
    const key = `act_${action}`;
    const translated = t(key);
    if (translated !== key) return translated;
    return String(action)
      .replace(/_/g, " ")
      .replace(/\b\w/g, (ch) => ch.toUpperCase());
  }

  useEffect(() => {
    async function load() {
      try {
        const res = await api.listAudit(childId);
        setLogs(res.items || []);
      } catch (e) {
        setErr(e.message);
      }
    }
    load();
  }, [childId]);

  const policyCount = logs.filter((l) => l.action === "update_policy").length;
  const visibleLogs = onlyPolicy ? logs.filter((l) => l.action === "update_policy") : logs;

  return (
    <div className="card">
      <div className="card-head card-head-split">
        <div className="card-head-info">
          <h3>{t("auditLog")}</h3>
          <p className="muted-sm">{t("auditReadOnly")}</p>
        </div>
        <div className="audit-filter" role="group" aria-label={t("auditFilterLabel")}>
          <button
            type="button"
            className={`btn btn-sm ${onlyPolicy ? "btn-ghost" : "btn-secondary"}`}
            aria-pressed={!onlyPolicy}
            onClick={() => setOnlyPolicy(false)}
          >
            {t("auditFilterAll")}
          </button>
          <button
            type="button"
            className={`btn btn-sm ${onlyPolicy ? "btn-secondary" : "btn-ghost"}`}
            aria-pressed={onlyPolicy}
            onClick={() => setOnlyPolicy(true)}
          >
            {t("auditFilterPolicy", { n: policyCount })}
          </button>
        </div>
      </div>

      {err && <div className="alert alert-error">{err}</div>}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{t("timeCol")}</th>
              <th>{t("roleCol")}</th>
              <th>{t("actionCol")}</th>
              <th>{t("oldValueCol")}</th>
              <th>{t("newValueCol")}</th>
              <th>{t("ipCol")}</th>
            </tr>
          </thead>
          <tbody>
            {visibleLogs.length === 0 ? (
              <tr>
                <td colSpan={6} className="empty-cell">
                  {t("noAuditRecords")}
                </td>
              </tr>
            ) : (
              visibleLogs.map((l) => (
                <tr key={l.id}>
                  <td>{new Date(l.created_at).toLocaleString(lang === "vi" ? "vi-VN" : "en-US")}</td>
                  <td>{roleLabels[l.actor_role] || l.actor_role}</td>
                  <td title={l.action}>{formatActionLabel(l.action)}</td>
                  <td>
                    {l.old_value ? (
                      <details className="json-cell">
                        <summary>{t("viewDetails")}</summary>
                        <pre>{prettyValue(l.old_value)}</pre>
                      </details>
                    ) : (
                      <span className="muted-xs">—</span>
                    )}
                  </td>
                  <td>
                    {l.new_value ? (
                      <details className="json-cell">
                        <summary>{t("viewDetails")}</summary>
                        <pre>{prettyValue(l.new_value)}</pre>
                      </details>
                    ) : (
                      <span className="muted-xs">—</span>
                    )}
                  </td>
                  <td>
                    <code className="mono">{l.ip_address}</code>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
