import { useI18n } from "./i18n.jsx";

// Biểu tượng theo nhóm ứng dụng — cùng bảng với Tray (agent/tray/kid_text.py)
const APP_GROUP_EMOJI = [
  ["🎮", ["solitaire", "minecraft", "roblox", "steam", "dota", "valorant", "league", "riot",
    "epicgames", "genshin", "fortnite", "game", "xbox", "candy", "pubg"]],
  ["🌐", ["chrome", "msedge", "firefox", "opera", "brave", "browser", "iexplore", "coccoc"]],
  ["🎬", ["vlc", "netflix", "youtube", "wmplayer", "video", "movies", "tiktok", "spotify"]],
  ["💬", ["zalo", "discord", "messenger", "telegram", "skype", "whatsapp", "facebook"]],
  ["🎨", ["mspaint", "paint", "photoshop", "krita", "canva"]],
  ["📚", ["winword", "excel", "powerpnt", "onenote", "teams", "zoom", "notepad", "calc",
    "acrobat", "geogebra", "scratch", "code"]],
];

export function appEmoji(processName) {
  const low = String(processName || "").toLowerCase();
  for (const [emoji, keys] of APP_GROUP_EMOJI) {
    if (keys.some((k) => low.includes(k))) return emoji;
  }
  return "🧩";
}

function formatMinutes(t, minutes) {
  const total = Math.round(Math.max(0, Number(minutes) || 0));
  if (total === 0) return minutes > 0 ? t("kidUnderOneMin") : t("kidMinutes", { n: 0 });
  const h = Math.floor(total / 60);
  const m = total % 60;
  if (h && m) return t("kidHoursMinutes", { h, m });
  if (h) return t("kidHours", { h });
  return t("kidMinutes", { n: m });
}

// Thẻ "Hôm nay em đã dùng gì?" cho chế độ xem của trẻ: cùng số liệu với báo cáo của
// phụ huynh, nói bằng câu ngắn và có hình minh họa (đề bài F3).
export default function KidTodayCard({ daily, domains }) {
  const { t } = useI18n();
  if (!daily) return null;
  const apps = (daily.apps || []).filter((a) => (a.minutes || 0) > 0).slice(0, 5);
  const longest = Math.max(1, ...apps.map((a) => a.minutes || 0));
  const total = daily.total_minutes || 0;
  const blocked = daily.blocked_count || 0;
  const sites = (domains || []).slice(0, 4);

  return (
    <section className="card kid-card" aria-labelledby="kid-card-title">
      <header className="kid-head">
        <span className="kid-mascot" aria-hidden="true">
          🦉
        </span>
        <div>
          <h3 id="kid-card-title">{t("kidTitle")}</h3>
          <p className="kid-say">
            {total > 0
              ? t("kidUsedToday", { time: formatMinutes(t, total) })
              : t("kidNothingYet")}
          </p>
        </div>
      </header>

      {apps.length > 0 && (
        <ul className="kid-apps">
          {apps.map((a) => (
            <li key={a.app} className="kid-app">
              <span className="kid-ico" aria-hidden="true">
                {appEmoji(a.app)}
              </span>
              <span className="kid-app-main">
                <span className="kid-app-name" title={a.app}>
                  {a.display_name || a.app}
                </span>
                <span className="kid-track" aria-hidden="true">
                  <span
                    className="kid-fill"
                    style={{ width: `${Math.max(4, (100 * a.minutes) / longest)}%` }}
                  />
                </span>
              </span>
              <span className="kid-mins">{formatMinutes(t, a.minutes)}</span>
            </li>
          ))}
        </ul>
      )}

      {sites.length > 0 && (
        <p className="kid-line">
          <span aria-hidden="true">🌐 </span>
          {t("kidSites", {
            names: sites.map((d) => d.domain || d.subject).join(", "),
          })}
        </p>
      )}
      <p className={`kid-line ${blocked ? "kid-warn" : "kid-good"}`}>
        <span aria-hidden="true">{blocked ? "🛡️ " : "🌟 "}</span>
        {blocked ? t("kidBlocked", { n: blocked }) : t("kidNoBlocks")}
      </p>
      <p className="kid-note">
        <span aria-hidden="true">🔒 </span>
        {t("kidPrivacy")}
      </p>
    </section>
  );
}
