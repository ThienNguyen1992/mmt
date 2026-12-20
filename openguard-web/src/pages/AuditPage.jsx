import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useI18n } from "../i18n.jsx";
import { buildChanges } from "../KidRulesCard.jsx";

function prettyValue(value) {
  if (!value) return "";
  try {
    return JSON.stringify(JSON.parse(value), null, 2);
  } catch {
    return value;
  }
}

function parseJsonSafe(value) {
  if (!value) return null;
  try {
    const parsed = JSON.parse(value);
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch {
    return null;
  }
}

function parseKeyValues(raw) {
  const result = {};
  for (const part of String(raw || "").split(",")) {
    const idx = part.indexOf("=");
    if (idx > 0) {
      result[part.slice(0, idx).trim()] = part.slice(idx + 1).trim();
    }
  }
  return result;
}

function humanizeAuditValue(log, rawValue, side, t) {
  if (!rawValue) return null;
  const text = String(rawValue).trim();

  if (log.action === "update_policy") {
    if (side === "old") {
      return prettyValue(text).startsWith("{") ? "Phiên bản luật trước đó" : text;
    }
    const changes = buildChanges(log.old_value, log.new_value, t);
    if (changes.length > 0) {
      return changes.map((c) => `${c.icon} ${c.text}`).join(" · ");
    }
  }

  if (text === "session_role=child-view") {
    return "Đã mở phiên Chế độ Trẻ em (chỉ đọc)";
  }
  if (text === "must_change_password=true") return "Dùng mật khẩu tạm lần đầu";
  if (text === "must_change_password=false") return "Đã đổi sang mật khẩu riêng";
  if (text === "totp_enabled=false") return "Chưa bật bảo mật 2 lớp (2FA)";
  if (text === "totp_enabled=true") return "Đã bật bảo mật 2 lớp (2FA)";
  if (text === "pending") return "Đang chờ phụ huynh duyệt";
  if (text === "assigned") return "Đang giao cho trẻ";
  if (text === "completed_pending") return "Trẻ đã báo hoàn thành";
  if (text === "service_manager_stop") return "Dịch vụ bảo vệ bị dừng từ Service Manager";
  if (text === "max_restarts_exceeded") return "Dịch vụ bị dừng quá 3 lần tự khởi động lại";

  const obj = parseJsonSafe(text);
  if (obj) {
    if (log.action === "send_emergency_command") {
      if (obj.type === "lock_now") return "Lệnh: Khóa màn hình ngay";
      if (obj.type === "unlock") return "Lệnh: Mở khóa màn hình";
      if (obj.type === "add_minutes") return `Lệnh: Thưởng thêm +${obj.minutes || 0} phút`;
      if (obj.type === "sync_policy") return "Lệnh: Đồng bộ lại luật ngay";
      if (obj.type === "wipe_local_cache") return "Lệnh: Xóa cache trên máy trẻ";
    }
    if (log.action === "respond_child_request") {
      const verdict = obj.status === "approved" ? "Đồng ý" : "Từ chối";
      const kind = obj.type === "extra_time" ? "Xin thêm giờ" : "Báo trang bị chặn nhầm";
      const extra = obj.subject ? ` (${obj.subject})` : "";
      return `${verdict}: ${kind}${extra}`;
    }
    if (log.action === "create_reward_task") {
      return `Giao việc "${obj.title || ""}" (+${obj.reward_minutes || 0} phút)`;
    }
    if (log.action === "submit_reward_task") {
      return "Trẻ đã báo hoàn thành nhiệm vụ";
    }
    if (log.action === "approve_reward_task") {
      return `Đã duyệt "${obj.title || ""}" (+${obj.reward_minutes || 0} phút)`;
    }
    if (log.action === "reject_reward_task") {
      return `Từ chối nhiệm vụ "${obj.title || ""}"`;
    }
    if (log.action === "delete_reward_task") {
      return `Nhiệm vụ bị xóa: "${obj.title || ""}"`;
    }
  }

  const kv = parseKeyValues(text);
  if (kv.age_group) return `Nhóm độ tuổi: ${kv.age_group}`;
  if (kv.email) return `Tài khoản: ${kv.email}`;
  if (kv.code) return `Mã ghép đôi: ${kv.code}`;
  if (kv.device_id) return `Đã thu hồi quyền thiết bị`;
  if (kv.expires_at) return "Mã dùng 1 lần (hiệu lực 10 phút)";
  if ("locked" in kv) {
    return kv.locked === "True"
      ? `Đang bị khóa (sai mật khẩu ${kv.failed_login_count || 0} lần)`
      : "Đã mở khóa & đặt lại bộ đếm lỗi = 0";
  }
  if ("deleted_events" in kv) {
    return `Đã xóa ${kv.deleted_events} nhật ký dùng máy và ${kv.deleted_requests || 0} yêu cầu cũ`;
  }

  return text;
}

export default function AuditPage({ childId = "" }) {
  const { t, lang } = useI18n();
  const [logs, setLogs] = useState([]);
  const [err, setErr] = useState("");
  const [onlyPolicy, setOnlyPolicy] = useState(false);

  const roleLabels = {
    parent: t("roleParent"),
    child: t("roleChild"),
    "child-view": t("roleChildView"),
    child_view: t("roleChildView"),
    agent: t("roleDevice"),
    admin: t("roleAdmin"),
  };

  function formatActionLabel(action) {
    if (!action) return "—";
    if (String(action).startsWith("agent_disconnect:")) {
      return t("act_agent_disconnect");
    }
    const key = `act_${action}`;
    const translated = t(key);
    if (translated !== key) return translated;
    return String(action)
      .replace(/_/g, " ")
      .replace(/\b\w/g, (ch) => ch.toUpperCase());
  }

  function renderCell(log, rawValue, side) {
    if (!rawValue) return <span className="muted-xs">—</span>;
    const friendly = humanizeAuditValue(log, rawValue, side, t);
    const rawPretty = prettyValue(rawValue);
    const showTech = rawPretty && rawPretty !== friendly;
    return (
      <div>
        <div>{friendly}</div>
        {showTech && (
          <details className="json-cell" style={{ marginTop: 4 }}>
            <summary className="muted-xs">{t("auditTechDetails")}</summary>
            <pre>{rawPretty}</pre>
          </details>
        )}
      </div>
    );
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
                  <td>{renderCell(l, l.old_value, "old")}</td>
                  <td>{renderCell(l, l.new_value, "new")}</td>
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
