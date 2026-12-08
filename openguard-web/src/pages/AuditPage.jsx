import { useEffect, useState } from "react";
import { api } from "../api/client";

const ROLE_LABELS = {
  parent: "Phụ huynh",
  child: "Trẻ",
  child_view: "Chế độ trẻ",
  agent: "Thiết bị",
  admin: "Quản trị",
};

function prettyValue(value) {
  if (!value) return "";
  try {
    return JSON.stringify(JSON.parse(value), null, 2);
  } catch {
    return value;
  }
}

export default function AuditPage({ childId = "" }) {
  const [logs, setLogs] = useState([]);
  const [err, setErr] = useState("");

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

  return (
    <div className="card">
      <div className="card-head">
        <h3>Nhật ký thao tác</h3>
        <p className="muted-sm">
          Chỉ đọc — mọi lệnh gửi tới thiết bị đều được ghi lại để bảo đảm minh
          bạch (NT5).
        </p>
      </div>

      {err && <div className="alert alert-error">{err}</div>}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Thời gian</th>
              <th>Vai trò</th>
              <th>Hành động</th>
              <th>Giá trị mới</th>
              <th>IP</th>
            </tr>
          </thead>
          <tbody>
            {logs.length === 0 ? (
              <tr>
                <td colSpan={5} className="empty-cell">
                  Chưa có bản ghi Audit nào.
                </td>
              </tr>
            ) : (
              logs.map((l) => (
                <tr key={l.id}>
                  <td>{new Date(l.created_at).toLocaleString("vi-VN")}</td>
                  <td>{ROLE_LABELS[l.actor_role] || l.actor_role}</td>
                  <td>
                    <code className="mono">{l.action}</code>
                  </td>
                  <td>
                    {l.new_value ? (
                      <details className="json-cell">
                        <summary>Xem chi tiết</summary>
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
