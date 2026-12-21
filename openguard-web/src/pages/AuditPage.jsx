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

// Trạng thái nhiệm vụ thưởng giờ bằng lời dễ hiểu (khớp nhãn trên trang Nhiệm vụ và Tray)
const TASK_STATUS_TEXT = {
  assigned: "Mới giao, chờ trẻ nhận",
  in_progress: "Trẻ đang làm",
  declined: "Trẻ từ chối / bỏ qua",
  completed_pending: "Trẻ báo xong, chờ bố mẹ duyệt",
  approved: "Bố mẹ đã duyệt và thưởng giờ",
  rejected: "Bố mẹ không duyệt",
  cancelled: "Bố mẹ đã hủy",
};

const REWARD_ACTIONS = new Set([
  "create_reward_task",
  "submit_reward_task",
  "approve_reward_task",
  "reject_reward_task",
  "delete_reward_task",
]);

export function isRewardAction(action) {
  const a = String(action || "");
  return REWARD_ACTIONS.has(a) || a.startsWith("reward_task_");
}

function quoteTitle(obj) {
  return obj && obj.title ? `"${obj.title}"` : "Nhiệm vụ";
}

export function humanizeAuditValue(log, rawValue, side, t) {
  if (!rawValue) return null;
  const text = String(rawValue).trim();

  if (log.action === "update_policy" || log.action === "create_initial_policy") {
    if (side === "old") {
      return prettyValue(text).startsWith("{") ? "Phiên bản luật trước đó" : text;
    }
    const changes = buildChanges(log.old_value, log.new_value, t);
    if (changes.length > 0) {
      return changes.map((c) => `${c.icon} ${c.text}`).join(" · ");
    }
    if (prettyValue(text).startsWith("{")) {
      return "Cập nhật cấu hình chính sách";
    }
  }

  if (text === "session_role=child-view") {
    return "Đã mở phiên Chế độ Trẻ em (chỉ đọc)";
  }
  if (text === "must_change_password=true") return "Dùng mật khẩu tạm lần đầu";
  if (text === "must_change_password=false") return "Đã đổi sang mật khẩu riêng";
  if (text === "totp_enabled=false") return "Chưa bật bảo mật 2 lớp (2FA)";
  if (text === "totp_enabled=true") return "Đã bật bảo mật 2 lớp (2FA)";
  if (isRewardAction(log.action) && TASK_STATUS_TEXT[text]) return TASK_STATUS_TEXT[text];
  if (text === "pending") return "Đang chờ phụ huynh duyệt";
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
    if (log.action === "approve_reward_task") {
      return `Đã duyệt ${quoteTitle(obj)} và thưởng +${obj.reward_minutes || 0} phút`;
    }
    if (log.action === "reject_reward_task") {
      return `Không duyệt ${quoteTitle(obj)} (không cộng giờ)`;
    }
    if (log.action === "delete_reward_task") {
      return `Đã hủy ${quoteTitle(obj)} khi trẻ chưa nhận làm`;
    }
    if (isRewardAction(log.action) && obj.status) {
      const status = TASK_STATUS_TEXT[obj.status] || obj.status;
      return `${quoteTitle(obj)} → ${status}`;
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

  // Dữ liệu kỹ thuật (JSON gốc) để trong khối thu gọn, không làm vỡ bố cục
  function renderTech(rawValue, friendly) {
    const rawPretty = prettyValue(rawValue);
    if (!rawPretty || rawPretty === friendly) return null;
    return (
      <details className="json-cell">
        <summary className="muted-xs">{t("auditTechDetails")}</summary>
        <pre>{rawPretty}</pre>
      </details>
    );
  }

  function renderValue(log, rawValue, side) {
    if (!rawValue) return null;
    const isPolicy = log.action === "update_policy" || log.action === "create_initial_policy";
    if (isPolicy && side === "new") {
      const changes = buildChanges(log.old_value, log.new_value, t);
      if (changes.length > 0) {
        return (
          <>
            <ul className="audit-changes">
              {changes.map((c, i) => (
                <li key={i}>
                  <span className="audit-change-icon" aria-hidden="true">
                    {c.icon}
                  </span>
                  <span>{c.text}</span>
                </li>
              ))}
            </ul>
            {renderTech(rawValue, null)}
          </>
        );
      }
    }
    const friendly = humanizeAuditValue(log, rawValue, side, t);
    return (
      <>
        <div className="audit-text">{friendly}</div>
        {renderTech(rawValue, friendly)}
      </>
    );
  }

  function renderEntry(l) {
    const isPolicy = l.action === "update_policy" || l.action === "create_initial_policy";
    // Với thay đổi luật, "giá trị cũ" chỉ là bản luật trước đó: phần khác biệt đã nằm ở danh sách thay đổi
    const showOld = Boolean(l.old_value) && !isPolicy;
    const roleText =
      l.actor_role === "agent" && isRewardAction(l.action)
        ? t("roleChildOnDevice")
        : roleLabels[l.actor_role] || l.actor_role;
    return (
      <li key={l.id} className="audit-item">
        <div className="audit-item-head">
          <span className="audit-action" title={l.action}>
            {formatActionLabel(l.action)}
          </span>
          <span className="audit-meta">
            <span className="audit-role">{roleText}</span>
            <span className="audit-dot" aria-hidden="true">
              ·
            </span>
            <time dateTime={l.created_at}>
              {new Date(l.created_at).toLocaleString(lang === "vi" ? "vi-VN" : "en-US")}
            </time>
            {l.ip_address && (
              <>
                <span className="audit-dot" aria-hidden="true">
                  ·
                </span>
                <span className="audit-ip">
                  {t("ipCol")} <code className="mono">{l.ip_address}</code>
                </span>
              </>
            )}
          </span>
        </div>
        {(showOld || l.new_value) && (
          <div className={`audit-values ${showOld && l.new_value ? "has-both" : ""}`}>
            {showOld && (
              <div className="audit-val audit-val-old">
                <span className="audit-val-label">{t("oldValueCol")}</span>
                {renderValue(l, l.old_value, "old")}
              </div>
            )}
            {l.new_value && (
              <div className="audit-val audit-val-new">
                {showOld && <span className="audit-val-label">{t("newValueCol")}</span>}
                {renderValue(l, l.new_value, "new")}
              </div>
            )}
          </div>
        )}
      </li>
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

      {visibleLogs.length === 0 ? (
        <div className="empty-cell">{t("noAuditRecords")}</div>
      ) : (
        <ul className="audit-list">{visibleLogs.map(renderEntry)}</ul>
      )}
    </div>
  );
}
