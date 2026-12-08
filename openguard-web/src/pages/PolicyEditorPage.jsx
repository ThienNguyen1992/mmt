import { useEffect, useState } from "react";
import { api } from "../api/client";

const DAY_NAMES = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"];
const CATEGORIES = ["social_media", "gaming", "inappropriate", "entertainment"];
const CATEGORY_LABELS = {
  social_media: "Mạng xã hội",
  gaming: "Trò chơi",
  inappropriate: "Nội dung không phù hợp",
  entertainment: "Giải trí",
};

export default function PolicyEditorPage({ deviceId, onBack }) {
  const [deviceName, setDeviceName] = useState("");
  const [version, setVersion] = useState(0);
  const [weekdayMin, setWeekdayMin] = useState(90);
  const [weekendMin, setWeekendMin] = useState(120);
  const [schedule, setSchedule] = useState("A".repeat(7 * 48));
  const [blockedCats, setBlockedCats] = useState([]);
  const [customBlocked, setCustomBlocked] = useState("");
  const [customAllowed, setCustomAllowed] = useState("");
  const [safesearch, setSafesearch] = useState(true);
  const [rawAppRules, setRawAppRules] = useState({ mode: "blacklist", rules: [], group_quotas_min: {} });
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => {
    async function load() {
      try {
        const res = await api.getDevicePolicy(deviceId);
        setDeviceName(res.device_name);
        setVersion(res.version);
        const c = res.content || {};
        setWeekdayMin(c.quota_weekday_min ?? 90);
        setWeekendMin(c.quota_weekend_min ?? 120);
        setSchedule(c.weekly_schedule || "A".repeat(7 * 48));
        const dr = c.domain_rules || {};
        setBlockedCats(dr.blocked_categories || []);
        setCustomBlocked((dr.custom_blocked_domains || []).join(", "));
        setCustomAllowed((dr.custom_allowed_domains || []).join(", "));
        setSafesearch(dr.safesearch_enforce ?? true);
        if (c.app_rules) {
          setRawAppRules(c.app_rules);
        }
      } catch (e) {
        setErr(e.message);
      }
    }
    load();
  }, [deviceId]);

  function toggleSlot(idx) {
    const chars = schedule.split("");
    chars[idx] = chars[idx] === "A" ? "B" : "A";
    setSchedule(chars.join(""));
  }

  function toggleCategory(cat) {
    setBlockedCats((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
    );
  }

  async function handleSave(e) {
    e.preventDefault();
    setErr("");
    setMsg("");
    const splitList = (str) =>
      str
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
    const content = {
      quota_weekday_min: Number(weekdayMin),
      quota_weekend_min: Number(weekendMin),
      weekly_schedule: schedule,
      app_rules: rawAppRules,
      domain_rules: {
        age_preset: "custom",
        blocked_categories: blockedCats,
        custom_blocked_domains: splitList(customBlocked),
        custom_allowed_domains: splitList(customAllowed),
        safesearch_enforce: safesearch,
      },
    };
    try {
      const updated = await api.updateDevicePolicy(deviceId, content);
      setVersion(updated.version);
      setMsg(`Đã lưu & ký Ed25519 Policy v${updated.version} thành công!`);
    } catch (e2) {
      setErr(e2.message);
    }
  }

  return (
    <div>
      <div className="page-head">
        <button className="btn btn-secondary btn-sm" onClick={onBack}>
          ← Quay lại
        </button>
        <div className="page-head-main">
          <h2>{deviceName || "Thiết bị"}</h2>
          <span className="chip chip-accent">Policy v{version}</span>
        </div>
      </div>

      {err && <div className="alert alert-error">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}

      <form onSubmit={handleSave}>
        <section className="card">
          <div className="card-head">
            <h3>Hạn mức thời gian</h3>
            <p className="muted-sm">Số phút được sử dụng mỗi ngày</p>
          </div>
          <div className="form-grid">
            <label>
              Ngày thường (phút)
              <input
                className="input"
                type="number"
                min={0}
                max={1440}
                value={weekdayMin}
                onChange={(e) => setWeekdayMin(e.target.value)}
              />
            </label>
            <label>
              Cuối tuần (phút)
              <input
                className="input"
                type="number"
                min={0}
                max={1440}
                value={weekendMin}
                onChange={(e) => setWeekendMin(e.target.value)}
              />
            </label>
          </div>
        </section>

        <section className="card">
          <div className="card-head">
            <h3>Lịch tuần 7×48</h3>
            <p className="muted-sm">Bấm vào từng ô 30 phút để đổi trạng thái</p>
          </div>
          <div className="schedule-legend">
            <span>
              <i className="legend-dot slot-a" />
              Cho phép (A)
            </span>
            <span>
              <i className="legend-dot slot-b" />
              Khóa ngoài giờ (B)
            </span>
          </div>
          <div className="schedule-wrap">
            <div className="schedule-grid">
              {DAY_NAMES.map((day, dIdx) => (
                <div className="schedule-row" key={day}>
                  <strong style={{ fontSize: "0.8rem" }}>{day}</strong>
                  {Array.from({ length: 48 }).map((_, sIdx) => {
                    const pos = dIdx * 48 + sIdx;
                    const val = schedule[pos] || "A";
                    return (
                      <button
                        key={pos}
                        type="button"
                        title={`${day} ${String(Math.floor(sIdx / 2)).padStart(2, "0")}:${sIdx % 2 ? "30" : "00"} (${val})`}
                        className={`slot ${val === "A" ? "slot-a" : "slot-b"}`}
                        onClick={() => toggleSlot(pos)}
                      />
                    );
                  })}
                </div>
              ))}
            </div>
          </div>
        </section>

        <section className="card">
          <div className="card-head">
            <h3>Lọc tên miền &amp; SafeSearch</h3>
            <p className="muted-sm">
              Nhóm nội dung bị chặn và danh sách tên miền tuỳ chỉnh
            </p>
          </div>

          <div className="cat-toggles">
            {CATEGORIES.map((cat) => (
              <label key={cat} className="cat-toggle">
                <input
                  type="checkbox"
                  checked={blockedCats.includes(cat)}
                  onChange={() => toggleCategory(cat)}
                />
                {CATEGORY_LABELS[cat] || cat}
              </label>
            ))}
          </div>

          <div className="form-grid">
            <label>
              Tên miền chặn thêm
              <input
                className="input"
                placeholder="cách nhau dấu phẩy"
                value={customBlocked}
                onChange={(e) => setCustomBlocked(e.target.value)}
              />
            </label>
            <label>
              Tên miền luôn cho phép
              <input
                className="input"
                placeholder="cách nhau dấu phẩy"
                value={customAllowed}
                onChange={(e) => setCustomAllowed(e.target.value)}
              />
            </label>
          </div>

          <label className="check-row" style={{ marginTop: 14 }}>
            <input
              type="checkbox"
              checked={safesearch}
              onChange={(e) => setSafesearch(e.target.checked)}
            />
            <span>Ép SafeSearch (Google, YouTube, Bing, DuckDuckGo)</span>
          </label>

          <div className="form-actions">
            <button className="btn" type="submit">
              Lưu &amp; ký Ed25519
            </button>
            <span className="muted-xs">
              Policy mới được ký và đẩy xuống thiết bị ngay khi lưu.
            </span>
          </div>
        </section>
      </form>
    </div>
  );
}
