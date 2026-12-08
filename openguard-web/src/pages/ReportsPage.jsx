import { useEffect, useState } from "react";
import { api } from "../api/client";

export default function ReportsPage({ childId, childName, user, onBack }) {
  const [daily, setDaily] = useState(null);
  const [weekly, setWeekly] = useState([]);
  const [topApps, setTopApps] = useState([]);
  const [topDomains, setTopDomains] = useState([]);
  const [blocked, setBlocked] = useState([]);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  async function load() {
    try {
      const [d, w, a, dom, blk] = await Promise.all([
        api.getDailyReport(childId),
        api.getWeeklyReport(childId),
        api.getTopApps(childId),
        api.getTopDomains(childId),
        api.getBlockedReport(childId),
      ]);
      setDaily(d);
      setWeekly(w.days || w.items || []);
      setTopApps(a.items || []);
      setTopDomains(dom.items || []);
      setBlocked(blk.items || []);
    } catch (e) {
      setErr(e.message);
    }
  }

  useEffect(() => {
    load();
  }, [childId]);

  async function handleWipe() {
    if (!window.confirm("Xác nhận xóa TOÀN BỘ lịch sử sử dụng & yêu cầu của trẻ?")) {
      return;
    }
    setErr("");
    setMsg("");
    try {
      await api.wipeChildData(childId);
      setMsg(
        "Đã xóa sạch toàn bộ Event & ChildRequest trên Server và gửi lệnh wipe xuống Agent."
      );
      await load();
    } catch (e) {
      setErr(e.message);
    }
  }

  return (
    <div>
      <div className="page-head">
        <button className="btn btn-secondary btn-sm" onClick={onBack}>
          ← Quay lại
        </button>
        <div className="page-head-main">
          <h2>{childName || childId}</h2>
          {daily && <span className="chip">Hôm nay {daily.date}</span>}
        </div>
        {user.role !== "child-view" && (
          <button className="btn btn-danger btn-sm push" onClick={handleWipe}>
            Xóa toàn bộ dữ liệu
          </button>
        )}
      </div>

      {err && <div className="alert alert-error">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}

      {daily && (
        <section className="card">
          <dl className="mini-stats">
            <div className="mini-stat">
              <dt>Thời gian sử dụng</dt>
              <dd>
                {daily.total_minutes ?? 0}
                <small> phút</small>
              </dd>
            </div>
            <div className="mini-stat">
              <dt>Số lần bị chặn</dt>
              <dd>{daily.blocked_count ?? 0}</dd>
            </div>
            <div className="mini-stat">
              <dt>Ngày có log (7 ngày)</dt>
              <dd>{weekly.length}</dd>
            </div>
            <div className="mini-stat">
              <dt>Sự kiện chặn gần đây</dt>
              <dd>{blocked.length}</dd>
            </div>
          </dl>
        </section>
      )}

      <div className="grid-2">
        <section className="card">
          <div className="card-head">
            <h3>Top ứng dụng</h3>
            <p className="muted-sm">Thời lượng sử dụng trong ngày</p>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Ứng dụng</th>
                  <th>Phút</th>
                </tr>
              </thead>
              <tbody>
                {topApps.length === 0 ? (
                  <tr>
                    <td colSpan={2} className="empty-cell">
                      Chưa có dữ liệu
                    </td>
                  </tr>
                ) : (
                  topApps.map((item, idx) => (
                    <tr key={idx}>
                      <td>{item.subject}</td>
                      <td>{Math.round((item.total_sec || 0) / 60)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section className="card">
          <div className="card-head">
            <h3>Top tên miền (eTLD+1)</h3>
            <p className="muted-sm">Số lượt truy cập trong ngày</p>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Tên miền</th>
                  <th>Lượt truy cập</th>
                </tr>
              </thead>
              <tbody>
                {topDomains.length === 0 ? (
                  <tr>
                    <td colSpan={2} className="empty-cell">
                      Chưa có dữ liệu
                    </td>
                  </tr>
                ) : (
                  topDomains.map((item, idx) => (
                    <tr key={idx}>
                      <td>{item.subject}</td>
                      <td>{item.count}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
}
