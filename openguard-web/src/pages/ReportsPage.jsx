import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useI18n } from "../i18n.jsx";
import KidRulesCard from "../KidRulesCard";
import KidTodayCard from "../KidTodayCard";
import UsageBarChart from "../UsageBarChart.jsx";

function fmtSlot15(idx) {
  const startMin = idx * 15;
  const endMin = startMin + 15;
  const sh = String(Math.floor(startMin / 60)).padStart(2, "0");
  const sm = String(startMin % 60).padStart(2, "0");
  const eh = String(Math.floor(endMin / 60)).padStart(2, "0");
  const em = String(endMin % 60).padStart(2, "0");
  return `${sh}:${sm}–${eh}:${em}`;
}

function parseLocalDate(iso) {
  const [y, m, d] = String(iso || "").split("-").map(Number);
  return new Date(y, (m || 1) - 1, d || 1);
}

function slotColorClass(slot) {
  let cls = "act-slot ";
  if (!slot.used && slot.minutes <= 0) {
    cls += "act-slot-idle";
  } else if (slot.minutes >= 11) {
    cls += "act-slot-high";
  } else if (slot.minutes >= 6) {
    cls += "act-slot-med";
  } else {
    cls += "act-slot-low";
  }
  if (slot.blocked > 0) cls += " act-slot-blocked";
  return cls;
}

export default function ReportsPage({ childId, childName, user, onBack }) {
  const { t, lang } = useI18n();
  const [daily, setDaily] = useState(null);
  const [weekly, setWeekly] = useState([]);
  const [topApps, setTopApps] = useState([]);
  const [topDomains, setTopDomains] = useState([]);
  const [blocked, setBlocked] = useState([]);
  const [activityDays, setActivityDays] = useState([]);
  const [selectedSlot, setSelectedSlot] = useState(null);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [showDetails, setShowDetails] = useState(false);
  const isKid = user.role === "child-view";

  async function load() {
    try {
      const [d, w, a, dom, blk, act] = await Promise.all([
        api.getDailyReport(childId),
        api.getWeeklyReport(childId),
        api.getTopApps(childId),
        api.getTopDomains(childId),
        api.getBlockedReport(childId),
        api.getActivitySlots(childId, 4, 15),
      ]);
      setDaily(d);
      setWeekly(w.trend || []);
      setTopApps(a.items || []);
      setTopDomains(dom.items || []);
      setBlocked([...(blk.domains || []), ...(blk.apps || [])]);
      setActivityDays(act.days || []);
    } catch (e) {
      setErr(e.message);
    }
  }

  useEffect(() => {
    load();
  }, [childId]);

  async function handleWipe() {
    if (!window.confirm(t("confirmWipe"))) {
      return;
    }
    setErr("");
    setMsg("");
    try {
      await api.wipeChildData(childId);
      setMsg(t("wipedMsg"));
      await load();
    } catch (e) {
      setErr(e.message);
    }
  }

  return (
    <div>
      <div className="page-head">
        {onBack && (
          <button className="btn btn-secondary btn-sm" onClick={onBack}>
            {t("back")}
          </button>
        )}
        <div className="page-head-main">
          <h2>{childName || childId}</h2>
          {daily && <span className="chip">{t("todayDateChip", { date: daily.date })}</span>}
        </div>
        {user.role !== "child-view" && (
          <button className="btn btn-danger btn-sm push" onClick={handleWipe}>
            {t("clearAllData")}
          </button>
        )}
      </div>

      {err && <div className="alert alert-error">{err}</div>}
      {msg && <div className="alert alert-ok">{msg}</div>}

      {isKid && <KidTodayCard daily={daily} domains={topDomains} />}

      {isKid && weekly.length > 0 && (
        <section className="card kid-week">
          <div className="card-head">
            <h3>📊 {t("kidWeekTitle")}</h3>
            <p className="muted-sm">{t("kidWeekSub")}</p>
          </div>
          <UsageBarChart
            ariaLabel={t("kidWeekTitle")}
            unit={t("minUnit")}
            highlightKey={weekly[weekly.length - 1]?.date}
            data={weekly.map((d) => {
              const dt = parseLocalDate(d.date);
              return {
                key: d.date,
                label: dt.toLocaleDateString("vi-VN", { weekday: "short" }),
                title: dt.toLocaleDateString("vi-VN", {
                  weekday: "long",
                  day: "2-digit",
                  month: "2-digit",
                }),
                minutes: d.minutes || 0,
              };
            })}
          />
        </section>
      )}

      {isKid && <KidRulesCard childId={childId} />}

      {isKid && (
        <div className="kid-details-toggle">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            aria-expanded={showDetails}
            onClick={() => setShowDetails((v) => !v)}
          >
            {showDetails ? t("kidHideDetails") : t("kidShowDetails")}
          </button>
          <span className="muted-xs">{t("kidDetailHint")}</span>
        </div>
      )}

      {(!isKid || showDetails) && (
        <>
      {daily && (
        <section className="card">
          <dl className="mini-stats">
            <div className="mini-stat">
              <dt>{t("screenTime")}</dt>
              <dd>
                {daily.total_minutes ?? 0}
                <small> {t("minUnit")}</small>
              </dd>
            </div>
            <div className="mini-stat">
              <dt>{t("blockedCount")}</dt>
              <dd>{daily.blocked_count ?? 0}</dd>
            </div>
            <div className="mini-stat">
              <dt>{t("activeDays7d")}</dt>
              <dd>{weekly.filter((d) => (d.minutes || 0) > 0).length}</dd>
            </div>
            <div className="mini-stat">
              <dt>{t("recentBlocks")}</dt>
              <dd>{blocked.length}</dd>
            </div>
          </dl>
        </section>
      )}

      {(weekly.length > 0 || daily?.hourly?.length > 0) && (
        <div className="chart-grid">
          {weekly.length > 0 && (
            <section className="card">
              <div className="card-head">
                <h3>{t("weeklyUsageTitle")}</h3>
                <p className="muted-sm">{t("weeklyUsageSub")}</p>
              </div>
              <UsageBarChart
                ariaLabel={t("weeklyUsageTitle")}
                unit={t("minUnit")}
                highlightKey={weekly[weekly.length - 1]?.date}
                data={weekly.map((d) => {
                  const dt = parseLocalDate(d.date);
                  const locale = lang === "en" ? "en-US" : "vi-VN";
                  return {
                    key: d.date,
                    label: dt.toLocaleDateString(locale, { weekday: "short" }),
                    title: dt.toLocaleDateString(locale, {
                      weekday: "long",
                      day: "2-digit",
                      month: "2-digit",
                    }),
                    minutes: d.minutes || 0,
                  };
                })}
              />
            </section>
          )}
          {daily?.hourly?.length > 0 && (
            <section className="card">
              <div className="card-head">
                <h3>{t("hourlyUsageTitle")}</h3>
                <p className="muted-sm">{t("hourlyUsageSub")}</p>
              </div>
              <UsageBarChart
                ariaLabel={t("hourlyUsageTitle")}
                unit={t("minUnit")}
                labelEvery={3}
                highlightKey={new Date().getHours()}
                data={daily.hourly.map((h) => ({
                  key: h.hour,
                  label: String(h.hour),
                  title: t("hourRange", {
                    from: String(h.hour).padStart(2, "0"),
                    to: String((h.hour + 1) % 24).padStart(2, "0"),
                  }),
                  minutes: h.minutes || 0,
                }))}
              />
            </section>
          )}
        </div>
      )}

      {activityDays.length > 0 && (
        <section className="card">
          <div className="card-head card-head-split">
            <div className="card-head-info">
              <h3>{t("activityTimelineTitle")}</h3>
              <p className="muted-sm">{t("activityTimelineSub")}</p>
            </div>
          </div>
          <div className="schedule-legend">
            <span>
              <i className="legend-dot act-slot-idle" />
              {t("noActivity")}
            </span>
            <span>
              <i className="legend-dot act-slot-low" />
              {t("active1to5")}
            </span>
            <span>
              <i className="legend-dot act-slot-med" />
              {t("active6to10")}
            </span>
            <span>
              <i className="legend-dot act-slot-high" />
              {t("active11to15")}
            </span>
            <span>
              <i className="legend-dot act-slot-idle act-slot-blocked" />
              {t("blockedAttempt")}
            </span>
          </div>
          <div className="schedule-wrap">
            <div className="activity-grid">
              <div className="activity-hours">
                <span className="schedule-hour-corner">{t("dayCol")}</span>
                {Array.from({ length: 24 }).map((_, h) => (
                  <span key={h} className="activity-hour-lbl">
                    {String(h).padStart(2, "0")}h
                  </span>
                ))}
              </div>
              {activityDays.map((day) => (
                <div className="activity-row" key={day.date}>
                  <span className="activity-day-lbl" title={`${day.total_minutes} ${t("minUnit")}`}>
                    {day.label}
                  </span>
                  {day.slots.map((slot) => {
                    const rangeText = fmtSlot15(slot.idx);
                    const tip = `${day.label} · ${rangeText} — ${
                      slot.used ? t("activeMinText", { min: slot.minutes }) : t("noActivity")
                    }${slot.apps?.length ? ` (${slot.apps.join(", ")})` : ""}${
                      slot.blocked ? ` · ${t("blockedAttemptsText", { count: slot.blocked })}` : ""
                    }`;
                    return (
                      <button
                        key={slot.idx}
                        type="button"
                        title={tip}
                        className={`${slotColorClass(slot)} ${slot.idx % 4 === 0 ? "act-hour-start" : ""}`}
                        onClick={() => setSelectedSlot({ dayLabel: day.label, rangeText, slot })}
                      />
                    );
                  })}
                </div>
              ))}
            </div>
          </div>
          {selectedSlot && (
            <div className="activity-detail-bar">
              <strong>
                {selectedSlot.dayLabel} · {selectedSlot.rangeText}:
              </strong>{" "}
              {selectedSlot.slot.used
                ? t("activeMinText", { min: selectedSlot.slot.minutes })
                : t("noActivityRecorded")}
              {selectedSlot.slot.apps?.length
                ? ` — ${t("appsPrefix", { apps: selectedSlot.slot.apps.join(", ") })}`
                : ""}
              {selectedSlot.slot.blocked > 0
                ? ` · ${t("blockedAttemptsText", { count: selectedSlot.slot.blocked })}`
                : ""}
            </div>
          )}
        </section>
      )}

      <div className="grid-2">
        <section className="card">
          <div className="card-head">
            <h3>{t("topApps")}</h3>
            <p className="muted-sm">{t("usageToday")}</p>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t("application")}</th>
                  <th>{t("minutes")}</th>
                </tr>
              </thead>
              <tbody>
                {topApps.length === 0 ? (
                  <tr>
                    <td colSpan={2} className="empty-cell">
                      {t("noDataYet")}
                    </td>
                  </tr>
                ) : (
                  topApps.map((item, idx) => (
                    <tr key={idx}>
                      <td>{item.display_name || item.app || item.subject}</td>
                      <td>{Math.round(item.minutes ?? (item.duration_sec || 0) / 60)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section className="card">
          <div className="card-head">
            <h3>{t("topDomains")}</h3>
            <p className="muted-sm">{t("visitCountToday")}</p>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t("domain")}</th>
                  <th>{t("visits")}</th>
                </tr>
              </thead>
              <tbody>
                {topDomains.length === 0 ? (
                  <tr>
                    <td colSpan={2} className="empty-cell">
                      {t("noDataYet")}
                    </td>
                  </tr>
                ) : (
                  topDomains.map((item, idx) => (
                    <tr key={idx}>
                      <td>{item.domain || item.subject}</td>
                      <td>{item.count}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      </div>
        </>
      )}
    </div>
  );
}
