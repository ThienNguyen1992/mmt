import { useEffect, useState } from "react";
import { api } from "../api/client";

const TYPE_LABELS = {
  extra_time: "Xin thêm giờ",
  unblock: "Báo chặn nhầm",
  unblock_site: "Báo chặn nhầm",
};

const STATUS_MAP = {
  pending: { label: "Chờ duyệt", cls: "badge-pending" },
  approved: { label: "Đã duyệt", cls: "badge-ok" },
  denied: { label: "Từ chối", cls: "badge-deny" },
};

export default function RequestsPage() {
  const [items, setItems] = useState([]);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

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
      setMsg(`Đã ${action === "approve" ? "duyệt" : "từ chối"} yêu cầu.`);
      await load();
    } catch (e) {
      setErr(e.message);
    }
  }

  const pendingCount = items.filter((r) => r.status === "pending").length;

  return (
    <div className="card">
      <div className="card-head">
        <h3>Yêu cầu gần đây</h3>
        <p className="muted-sm">
          Trẻ xin thêm giờ hoặc báo chặn nhầm (NT3) · {items.length} yêu cầu ·{" "}
          {pendingCount} chờ duyệt
        </p>
      </div>

      {err && <div className="alert alert-error">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Loại</th>
              <th>Nội dung / Tên miền</th>
              <th>Số phút</th>
              <th>Trạng thái</th>
              <th>Hành động</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 ? (
              <tr>
                <td colSpan={5} className="empty-cell">
                  Chưa có yêu cầu nào.
                </td>
              </tr>
            ) : (
              items.map((r) => {
                const status = STATUS_MAP[r.status] || {
                  label: r.status,
                  cls: "badge-offline",
                };
                return (
                  <tr key={r.id}>
                    <td>{TYPE_LABELS[r.request_type] || r.request_type}</td>
                    <td>{r.subject || "—"}</td>
                    <td>{r.requested_minutes || "—"}</td>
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
                            Duyệt
                          </button>
                          <button
                            className="btn btn-danger btn-sm"
                            onClick={() => handleRespond(r.id, "deny")}
                          >
                            Từ chối
                          </button>
                        </div>
                      ) : (
                        <span className="muted-xs">Đã xử lý</span>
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
