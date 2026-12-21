import { useEffect, useState } from "react";
import { api } from "../api/client";
import ConfirmModal from "../components/ConfirmModal.jsx";
import { useI18n } from "../i18n.jsx";

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const DEFAULT_WEEKLY_SCHEDULE = ("B".repeat(12) + "A".repeat(32) + "B".repeat(4)).repeat(7);
const DEFAULT_RANGE_CONFIG = { start: 44, end: 12, action: "B", days: "all" };
const TIME_OPTIONS = Array.from({ length: 48 }).map((_, idx) => {
  const hh = String(Math.floor(idx / 2)).padStart(2, "0");
  const mm = idx % 2 ? "30" : "00";
  return { idx, label: `${hh}:${mm}` };
});
const TO_OPTIONS = [...TIME_OPTIONS, { idx: 48, label: "24:00" }];

function isValidScheduleStr(s) {
  return typeof s === "string" && s.length === 336 && /^[AB]+$/.test(s);
}

function normalizeRangeConfig(raw) {
  if (!raw || typeof raw !== "object") return null;
  const start = Number(raw.start);
  const end = Number(raw.end);
  const action = raw.action === "A" ? "A" : "B";
  const days = ["all", "weekdays", "weekends", "today"].includes(raw.days) ? raw.days : "all";
  if (!Number.isInteger(start) || start < 0 || start > 47) return null;
  if (!Number.isInteger(end) || end < 0 || end > 48 || start === end) return null;
  return { start, end, action, days };
}

function loadSchedulePrefs(deviceId) {
  try {
    const raw = localStorage.getItem(`ogk_policy_schedule_prefs_${deviceId}`);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function saveSchedulePrefs(deviceId, prefs) {
  try {
    localStorage.setItem(`ogk_policy_schedule_prefs_${deviceId}`, JSON.stringify(prefs));
  } catch {
    // Bỏ qua nếu localStorage bị giới hạn
  }
}

function inferRangeFromSchedule(sched, todayDayIdx) {
  if (!isValidScheduleStr(sched)) return { ...DEFAULT_RANGE_CONFIG };
  const daysArr = Array.from({ length: 7 }, (_, d) => sched.slice(d * 48, d * 48 + 48));
  const allSame = daysArr.every((d) => d === daysArr[0]);
  const wdSame = [1, 2, 3, 4].every((d) => daysArr[d] === daysArr[0]);
  const weSame = daysArr[5] === daysArr[6];
  const fullA = "A".repeat(48);

  let daysScope = "all";
  let sampleDay = daysArr[0];
  if (allSame) {
    daysScope = "all";
    sampleDay = daysArr[0];
  } else if (wdSame && weSame && daysArr[5] === fullA && daysArr[0] !== fullA) {
    daysScope = "weekdays";
    sampleDay = daysArr[0];
  } else if (wdSame && weSame && daysArr[0] === fullA && daysArr[5] !== fullA) {
    daysScope = "weekends";
    sampleDay = daysArr[5];
  } else if (daysArr[todayDayIdx] !== fullA) {
    daysScope = "today";
    sampleDay = daysArr[todayDayIdx];
  }

  const segs = getDaySegments(sampleDay);
  if (segs.length === 1) {
    return segs[0].char === "B"
      ? { start: 0, end: 48, action: "B", days: daysScope }
      : { ...DEFAULT_RANGE_CONFIG, days: daysScope };
  }
  if (segs.length === 2) {
    const bSeg = segs.find((s) => s.char === "B");
    if (bSeg) return { start: bSeg.start, end: bSeg.end, action: "B", days: daysScope };
  }
  if (segs.length === 3 && segs[0].char === segs[2].char) {
    if (segs[0].char === "B") {
      return { start: segs[2].start, end: segs[0].end, action: "B", days: daysScope };
    }
    return { start: segs[1].start, end: segs[1].end, action: "B", days: daysScope };
  }
  const firstB = segs.find((s) => s.char === "B");
  if (firstB) return { start: firstB.start, end: firstB.end, action: "B", days: daysScope };
  return { ...DEFAULT_RANGE_CONFIG };
}

function SectionToggleHeader({ title, subtitle, badge, open, onToggle, compact = false }) {
  return (
    <button
      type="button"
      className="collapsible-head"
      aria-expanded={open}
      onClick={onToggle}
    >
      <span className="collapsible-head-main">
        {compact ? (
          <strong className="collapsible-title" style={{ display: "block" }}>
            {title}
          </strong>
        ) : (
          <h3 className="collapsible-title">{title}</h3>
        )}
        {subtitle && (
          <span className={compact ? "muted-xs" : "muted-sm"}>{subtitle}</span>
        )}
      </span>
      <span className="collapsible-head-meta">
        {badge !== undefined && badge !== null && badge !== "" && (
          <span className="chip">{badge}</span>
        )}
        <span className="collapsible-chevron" aria-hidden="true">
          ▾
        </span>
      </span>
    </button>
  );
}

function slotLabel(idx) {
  if (idx === 48) return "24:00";
  const hh = String(Math.floor(idx / 2)).padStart(2, "0");
  const mm = idx % 2 ? "30" : "00";
  return `${hh}:${mm}`;
}

function getDaySegments(daySlice) {
  const segments = [];
  let i = 0;
  while (i < 48) {
    const ch = daySlice[i] || "A";
    let j = i + 1;
    while (j < 48 && (daySlice[j] || "A") === ch) j++;
    segments.push({ start: i, end: j, char: ch });
    i = j;
  }
  return segments;
}

function formatHoursCount(slotCount) {
  return (slotCount * 0.5).toFixed(slotCount % 2 ? 1 : 0);
}

function isSlotInRange(sIdx, start, end) {
  if (start === end) return false;
  return start < end ? sIdx >= start && sIdx < end : sIdx >= start || sIdx < end;
}

function summarizeDaySlots(daySlice, t) {
  const segments = getDaySegments(daySlice);
  const ranges = segments
    .filter((s) => s.char === "A")
    .map((s) => `${slotLabel(s.start)}–${slotLabel(s.end)}`);
  const allowedCount = daySlice.split("").filter((c) => c === "A").length;
  const hours = formatHoursCount(allowedCount);
  if (allowedCount === 48) return t("allowed247");
  if (allowedCount === 0) return t("blockedAllDay");
  return t("allowedRangesSummary", { ranges: ranges.join(", "), hours });
}
const CATEGORIES = ["social_media", "gaming", "entertainment", "inappropriate"];
const CATEGORY_META = {
  social_media: { label: "Social Media", appGroup: "other", hint: "e.g. tiktok.com, discord.exe" },
  gaming: { label: "Gaming", appGroup: "game", hint: "e.g. roblox.com, dota.exe" },
  entertainment: {
    label: "Entertainment",
    appGroup: "entertainment",
    hint: "e.g. youtube.com, spotify.exe",
  },
  inappropriate: {
    label: "Inappropriate Content",
    appGroup: "other",
    hint: "e.g. badsite.com",
  },
};
const APP_GROUP_TO_CAT = {
  game: "gaming",
  entertainment: "entertainment",
  other: "social_media",
  study: "entertainment",
};

function normalizeEntry(kind, raw) {
  const trimmed = String(raw || "").trim();
  if (!trimmed) return "";
  if (kind === "app") {
    const lower = trimmed.toLowerCase();
    return lower.endsWith(".exe") ? lower : `${lower}.exe`;
  }
  return trimmed.replace(/^https?:\/\//i, "").split("/")[0].trim().toLowerCase();
}

const APP_GROUPS = ["study", "game", "entertainment", "other"];

// Chuyển danh sách mục đã lưu của một thẻ về dạng hiển thị, chuẩn hóa và bỏ trùng.
function toCatItems(list) {
  const out = [];
  const seen = new Set();
  for (const it of list || []) {
    const kind = it && it.kind === "app" ? "app" : "domain";
    const value = normalizeEntry(kind, it && it.value);
    if (!value || seen.has(`${kind}:${value}`)) continue;
    seen.add(`${kind}:${value}`);
    out.push({ kind, value, reason: String((it && it.reason) || "").trim() });
  }
  return out;
}

// Một dòng của danh sách Blacklist/Whitelist ở dạng hiển thị.
function toAppEntry(r) {
  return {
    match_type: (r && r.match_type) || "name",
    value: String((r && r.value) || ""),
    group: APP_GROUPS.includes(r && r.group) ? r.group : "other",
    reason: String((r && r.reason) || "").trim(),
  };
}

function emptyCatDraft() {
  return {
    social_media: [],
    gaming: [],
    entertainment: [],
    inappropriate: [],
  };
}

function slugifyCategoryId(label) {
  const base = String(label || "")
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  return `custom_${base || Date.now()}`;
}

function loadSavedCatMap(deviceId) {
  try {
    const raw = localStorage.getItem(`ogk_policy_cat_map_${deviceId}`);
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

// Luật "tên .exe + Block" thêm từ ô Nâng cao: nhớ lại để lần mở sau vẫn hiện ở ô này,
// thay vì bị chuyển sang các thẻ danh mục (Social Media, Gaming...).
function loadSavedAdvNames(deviceId) {
  try {
    const raw = localStorage.getItem(`ogk_policy_adv_names_${deviceId}`);
    const arr = raw ? JSON.parse(raw) : [];
    return new Set(Array.isArray(arr) ? arr : []);
  } catch {
    return new Set();
  }
}

export default function PolicyEditorPage({ deviceId, onBack, onNotify }) {
  const { t } = useI18n();
  const [deviceName, setDeviceName] = useState("");
  const [version, setVersion] = useState(0);
  const [weekdayMin, setWeekdayMin] = useState(90);
  const [weekendMin, setWeekendMin] = useState(120);
  const [serverSchedule, setServerSchedule] = useState(DEFAULT_WEEKLY_SCHEDULE);
  const [rangeSchedule, setRangeSchedule] = useState(DEFAULT_WEEKLY_SCHEDULE);
  const [slotsSchedule, setSlotsSchedule] = useState(DEFAULT_WEEKLY_SCHEDULE);
  const [scheduleMode, setScheduleMode] = useState("range"); // "range" | "slots"
  const [dragPaint, setDragPaint] = useState(null); // null | "A" | "B"
  const [rangeStart, setRangeStart] = useState(DEFAULT_RANGE_CONFIG.start); // 22:00
  const [rangeEnd, setRangeEnd] = useState(DEFAULT_RANGE_CONFIG.end); // 06:00
  const [rangeAction, setRangeAction] = useState(DEFAULT_RANGE_CONFIG.action); // B = Block, A = Allow
  const [rangeDays, setRangeDays] = useState(DEFAULT_RANGE_CONFIG.days); // all | weekdays | weekends | today
  const [showAllDays, setShowAllDays] = useState(false);
  const todayDayIdx = (new Date().getDay() + 6) % 7; // 0=Mon .. 6=Sun
  const schedule = scheduleMode === "range" ? rangeSchedule : slotsSchedule;
  const setSchedule = scheduleMode === "range" ? setRangeSchedule : setSlotsSchedule;
  const [blockedCats, setBlockedCats] = useState([]);
  const [customCats, setCustomCats] = useState([]); // [{ id, label, enabled }]
  const [catItems, setCatItems] = useState(emptyCatDraft);
  const [newCatName, setNewCatName] = useState("");
  const [allowedDomains, setAllowedDomains] = useState([]);
  const [newEntry, setNewEntry] = useState({});
  const [newAllowed, setNewAllowed] = useState("");
  const [editing, setEditing] = useState(null); // { cat, idx, kind, value }
  const [dirty, setDirty] = useState(false);
  const [safesearch, setSafesearch] = useState(true);
  const [appMode, setAppMode] = useState("blacklist");
  // Hai danh sách lưu riêng; chỉ danh sách của chế độ đang chọn được áp dụng
  const [appLists, setAppLists] = useState({ blacklist: [], whitelist: [] });
  const [groupQuotas, setGroupQuotas] = useState({
    study: "",
    game: "",
    entertainment: "",
    other: "",
  });
  const [newAppRule, setNewAppRule] = useState({
    match_type: "name",
    group: "other",
    value: "",
    reason: "",
  });
  const [warnMsg, setWarnMsg] = useState("");
  const [err, setErr] = useState("");
  const [saving, setSaving] = useState(false);
  const [confirmResetMode, setConfirmResetMode] = useState(null); // null | "blacklist" | "whitelist"
  const [historyPage, setHistoryPage] = useState(1);
  const [historyData, setHistoryData] = useState({
    page: 1,
    pages: 1,
    total: 0,
    items: [],
  });
  const [historyLoading, setHistoryLoading] = useState(false);
  const [openSections, setOpenSections] = useState({
    limits: false,
    schedule: false,
    filtering: false,
    whitelist: false,
    appControl: false,
    history: false,
  });

  const toggleSection = (key) =>
    setOpenSections((prev) => ({ ...prev, [key]: !prev[key] }));
  const allSectionsOpen = Object.values(openSections).every(Boolean);
  const setAllSections = (nextOpen) =>
    setOpenSections({
      limits: nextOpen,
      schedule: nextOpen,
      filtering: nextOpen,
      whitelist: nextOpen,
      appControl: nextOpen,
      history: nextOpen,
    });

  useEffect(() => {
    async function load() {
      try {
        const res = await api.getDevicePolicy(deviceId);
        setDeviceName(res.device_name);
        setVersion(res.version);
        const c = res.content || {};
        setWeekdayMin(c.quota_weekday_min ?? 90);
        setWeekendMin(c.quota_weekend_min ?? 120);
        const serverSched = isValidScheduleStr(c.weekly_schedule)
          ? c.weekly_schedule
          : DEFAULT_WEEKLY_SCHEDULE;
        setServerSchedule(serverSched);
        const dbUi = c.schedule_ui && typeof c.schedule_ui === "object" ? c.schedule_ui : null;
        const prefs = loadSchedulePrefs(deviceId);
        const sameLocalVer = Boolean(prefs && prefs.version === res.version);
        const nextMode =
          dbUi && (dbUi.mode === "range" || dbUi.mode === "slots")
            ? dbUi.mode
            : prefs?.mode === "slots"
              ? "slots"
              : "range";
        const savedRangeSched = isValidScheduleStr(dbUi?.range_schedule)
          ? dbUi.range_schedule
          : sameLocalVer && isValidScheduleStr(prefs?.rangeSchedule)
            ? prefs.rangeSchedule
            : DEFAULT_WEEKLY_SCHEDULE;
        const savedSlotsSched = isValidScheduleStr(dbUi?.slots_schedule)
          ? dbUi.slots_schedule
          : sameLocalVer && isValidScheduleStr(prefs?.slotsSchedule)
            ? prefs.slotsSchedule
            : serverSched;
        setScheduleMode(nextMode);
        setRangeSchedule(nextMode === "range" ? serverSched : savedRangeSched);
        setSlotsSchedule(nextMode === "slots" ? serverSched : savedSlotsSched);
        const dbRangeCfg = normalizeRangeConfig(dbUi?.range_config);
        const savedRangeCfg = sameLocalVer ? normalizeRangeConfig(prefs?.rangeConfig) : null;
        const rangeForInfer = nextMode === "range" ? serverSched : savedRangeSched;
        const inferredRange = inferRangeFromSchedule(rangeForInfer, todayDayIdx);
        const activeRangeCfg = dbRangeCfg || savedRangeCfg || inferredRange;
        setRangeStart(activeRangeCfg.start);
        setRangeEnd(activeRangeCfg.end);
        setRangeAction(activeRangeCfg.action);
        setRangeDays(activeRangeCfg.days);
        const dr = c.domain_rules || {};
        setBlockedCats(dr.blocked_categories || []);
        const savedMap = loadSavedCatMap(deviceId);
        const savedAdvNames = loadSavedAdvNames(deviceId);
        const draft = emptyCatDraft();
        const customReasonMap = dr.custom_block_reasons || {};
        const appRulesObj = c.app_rules || { mode: "blacklist", rules: [], group_quotas_min: {} };
        const appReasonMap = {};
        for (const r of appRulesObj.rules || []) {
          if ((r.match_type || "name") === "name" && r.action === "block" && r.reason) {
            const normApp = normalizeEntry("app", r.value);
            if (normApp) appReasonMap[normApp] = String(r.reason).trim();
          }
        }
        // Bản mới lưu nội dung từng thẻ (kể cả thẻ đang tắt) trong category_items
        const storedItems =
          dr.category_items &&
          typeof dr.category_items === "object" &&
          Object.keys(dr.category_items).length > 0
            ? dr.category_items
            : null;

        const loadedCustomCats = [];
        const customDomainSet = new Set();
        const customAppSet = new Set();

        for (const cc of dr.custom_categories || []) {
          const cid = String(cc.id || slugifyCategoryId(cc.label));
          const cLabel = String(cc.label || cid);
          loadedCustomCats.push({
            id: cid,
            label: cLabel,
            enabled: cc.enabled !== false,
          });
          if (storedItems && Array.isArray(storedItems[cid])) {
            draft[cid] = toCatItems(storedItems[cid]);
            for (const it of draft[cid]) (it.kind === "app" ? customAppSet : customDomainSet).add(it.value);
            continue;
          }
          const items = [];
          for (const d of cc.domains || []) {
            const norm = normalizeEntry("domain", d);
            if (norm && !customDomainSet.has(norm)) {
              customDomainSet.add(norm);
              items.push({ kind: "domain", value: norm, reason: String(customReasonMap[norm] || "").trim() });
            }
          }
          for (const a of cc.apps || []) {
            const norm = normalizeEntry("app", a);
            if (norm && !customAppSet.has(norm)) {
              customAppSet.add(norm);
              items.push({ kind: "app", value: norm, reason: appReasonMap[norm] || "" });
            }
          }
          draft[cid] = items;
        }
        setCustomCats(loadedCustomCats);

        // Danh sách Blacklist / Whitelist: bản mới đọc thẳng, policy cũ thì tách từ luật đang áp dụng
        const lists = {
          blacklist: (appRulesObj.blacklist_rules || []).map(toAppEntry),
          whitelist: (appRulesObj.whitelist_rules || []).map(toAppEntry),
        };
        const hasLists = lists.blacklist.length > 0 || lists.whitelist.length > 0;
        const legacyCategoryApps = [];
        for (const r of appRulesObj.rules || []) {
          const isNameBlock = (r.match_type || "name") === "name" && r.action === "block";
          if (isNameBlock) {
            const keepAdvanced =
              !hasLists &&
              savedAdvNames.has(String(r.value || "").trim().toLowerCase()) &&
              !customAppSet.has(normalizeEntry("app", r.value));
            if (keepAdvanced) lists.blacklist.push(toAppEntry(r));
            else legacyCategoryApps.push(r);
          } else if (!hasLists) {
            if (r.action === "allow" && !r.daily_limit_min) lists.whitelist.push(toAppEntry(r));
            else lists.blacklist.push(toAppEntry(r));
          }
        }
        setAppMode(appRulesObj.mode || "blacklist");
        setAppLists(lists);
        const gq = appRulesObj.group_quotas_min || {};
        setGroupQuotas({
          study: gq.study !== undefined && gq.study !== null ? String(gq.study) : "",
          game: gq.game !== undefined && gq.game !== null ? String(gq.game) : "",
          entertainment:
            gq.entertainment !== undefined && gq.entertainment !== null
              ? String(gq.entertainment)
              : "",
          other: gq.other !== undefined && gq.other !== null ? String(gq.other) : "",
        });

        if (storedItems) {
          for (const cid of CATEGORIES) {
            if (Array.isArray(storedItems[cid])) draft[cid] = toCatItems(storedItems[cid]);
          }
        } else {
          // Policy cũ: tên miền/ứng dụng đang chặn được xếp lại vào thẻ theo bản đồ đã lưu
          const seenDomains = new Set(customDomainSet);
          for (const dom of dr.custom_blocked_domains || []) {
            const norm = normalizeEntry("domain", dom);
            if (!norm || seenDomains.has(norm)) continue;
            seenDomains.add(norm);
            const mapped = savedMap[`domain:${norm}`];
            const targetCat = CATEGORIES.includes(mapped) ? mapped : "social_media";
            draft[targetCat].push({
              kind: "domain",
              value: norm,
              reason: String(customReasonMap[norm] || "").trim(),
            });
          }
          const seenApps = new Set(customAppSet);
          for (const r of legacyCategoryApps) {
            const norm = normalizeEntry("app", r.value);
            if (!norm || seenApps.has(norm)) continue;
            seenApps.add(norm);
            const mappedCat = savedMap[`app:${norm}`];
            const targetCat = CATEGORIES.includes(mappedCat)
              ? mappedCat
              : APP_GROUP_TO_CAT[r.group] || "gaming";
            draft[targetCat].push({
              kind: "app",
              value: norm,
              reason: String(r.reason || "").trim(),
            });
          }
        }

        setCatItems(draft);
        setAllowedDomains(
          Array.from(
            new Set((dr.custom_allowed_domains || []).map((d) => normalizeEntry("domain", d)).filter(Boolean))
          )
        );
        setSafesearch(dr.safesearch_enforce ?? true);
        setDirty(false);
      } catch (e) {
        setErr(e.message);
      }
    }
    load();
  }, [deviceId]);

  useEffect(() => {
    if (!dragPaint) return undefined;
    const stopDrag = () => setDragPaint(null);
    window.addEventListener("mouseup", stopDrag);
    return () => window.removeEventListener("mouseup", stopDrag);
  }, [dragPaint]);

  function toggleSlot(idx, forcedVal = null) {
    setSchedule((prev) => {
      const chars = prev.split("");
      const nextVal = forcedVal || (chars[idx] === "A" ? "B" : "A");
      if (chars[idx] === nextVal) return prev;
      chars[idx] = nextVal;
      return chars.join("");
    });
  }

  function resolveTargetDays(dayScope) {
    if (dayScope === "weekdays") return [0, 1, 2, 3, 4];
    if (dayScope === "weekends") return [5, 6];
    if (dayScope === "today") return [todayDayIdx];
    return [0, 1, 2, 3, 4, 5, 6];
  }

  function applyScheduleRange(
    startIdx = rangeStart,
    endIdx = rangeEnd,
    action = rangeAction,
    dayScope = rangeDays,
    replaceDay = false
  ) {
    const start = Number(startIdx);
    const end = Number(endIdx);
    if (start === end) {
      raiseValidationWarning(t("sameTimeErr"));
      return;
    }
    const otherAction = action === "B" ? "A" : "B";
    const chars = schedule.split("");
    const targetDays = resolveTargetDays(dayScope);

    for (const dIdx of targetDays) {
      for (let sIdx = 0; sIdx < 48; sIdx++) {
        const inRange = isSlotInRange(sIdx, start, end);
        if (inRange) {
          chars[dIdx * 48 + sIdx] = action;
        } else if (replaceDay) {
          chars[dIdx * 48 + sIdx] = otherAction;
        }
      }
    }
    setWarnMsg("");
    setSchedule(chars.join(""));
  }

  function flipDayRange(dIdx, start, end, nextChar) {
    setSchedule((prev) => {
      const chars = prev.split("");
      for (let s = start; s < end; s++) {
        chars[dIdx * 48 + s] = nextChar;
      }
      return chars.join("");
    });
  }

  function blockNightResetAll() {
    setWarnMsg("");
    setSchedule(DEFAULT_WEEKLY_SCHEDULE);
    if (scheduleMode === "range") {
      setRangeStart(DEFAULT_RANGE_CONFIG.start);
      setRangeEnd(DEFAULT_RANGE_CONFIG.end);
      setRangeAction(DEFAULT_RANGE_CONFIG.action);
      setRangeDays(DEFAULT_RANGE_CONFIG.days);
    }
  }

  function resetScheduleAllAllowed() {
    setWarnMsg("");
    setSchedule("A".repeat(7 * 48));
  }

  const catLabelMap = {
    social_media: t("catSocial"),
    gaming: t("catGaming"),
    entertainment: t("catEntertainment"),
    inappropriate: t("catInappropriate"),
  };

  const allCategories = [
    ...CATEGORIES.map((id) => ({
      id,
      label: catLabelMap[id] || CATEGORY_META[id].label,
      hint: CATEGORY_META[id].hint,
      appGroup: CATEGORY_META[id].appGroup,
      isCustom: false,
    })),
    ...customCats.map((cc) => ({
      id: cc.id,
      label: cc.label,
      hint: "e.g. site.com, app.exe",
      appGroup: "other",
      isCustom: true,
      enabled: cc.enabled,
    })),
  ];

  useEffect(() => {
    setHistoryPage(1);
  }, [deviceId]);

  useEffect(() => {
    let cancelled = false;
    async function loadHistory() {
      setHistoryLoading(true);
      try {
        const res = await api.getPolicyHistory(deviceId, historyPage, 10);
        if (!cancelled) {
          setHistoryData(res);
        }
      } catch {
        // Không làm gián đoạn trình chỉnh sửa nếu lịch sử lỗi tạm thời
      } finally {
        if (!cancelled) setHistoryLoading(false);
      }
    }
    loadHistory();
    return () => {
      cancelled = true;
    };
  }, [deviceId, historyPage, version]);

  function raiseValidationWarning(message) {
    setWarnMsg(message);
    setErr("");
    onNotify?.("warning", message);
  }

  function toggleCategory(catId, isCustom) {
    setDirty(true);
    if (isCustom) {
      setCustomCats((prev) =>
        prev.map((c) => (c.id === catId ? { ...c, enabled: !c.enabled } : c))
      );
      return;
    }
    setBlockedCats((prev) =>
      prev.includes(catId) ? prev.filter((c) => c !== catId) : [...prev, catId]
    );
  }

  function handleAddCategory() {
    const clean = newCatName.trim();
    if (!clean) {
      raiseValidationWarning("Please enter a category name.");
      return;
    }
    const key = clean.toLowerCase();
    const reserved = new Set([
      ...CATEGORIES,
      ...CATEGORIES.map((c) => CATEGORY_META[c].label.toLowerCase()),
      "education",
      "uncategorized",
      ...customCats.map((c) => c.label.trim().toLowerCase()),
      ...customCats.map((c) => c.id.trim().toLowerCase()),
    ]);
    if (reserved.has(key)) {
      raiseValidationWarning(`Category name "${clean}" already exists.`);
      return;
    }
    let cid = slugifyCategoryId(clean);
    while (catItems[cid] || reserved.has(cid)) {
      cid = `${cid}_${Math.floor(Math.random() * 1000)}`;
    }
    setWarnMsg("");
    setErr("");
    setCustomCats((prev) => [...prev, { id: cid, label: clean, enabled: true }]);
    setCatItems((prev) => ({ ...prev, [cid]: [] }));
    setNewCatName("");
    setDirty(true);
  }

  function handleDeleteCustomCategory(catId) {
    setCustomCats((prev) => prev.filter((c) => c.id !== catId));
    setCatItems((prev) => {
      const next = { ...prev };
      delete next[catId];
      return next;
    });
    if (editing && editing.cat === catId) {
      setEditing(null);
    }
    setDirty(true);
  }

  function findDuplicateInCategories(kind, norm, ignoreCat = null, ignoreIdx = -1) {
    for (const c of allCategories) {
      const list = catItems[c.id] || [];
      for (let i = 0; i < list.length; i++) {
        if (c.id === ignoreCat && i === ignoreIdx) continue;
        if (list[i].kind === kind && list[i].value === norm) {
          return c.label;
        }
      }
    }
    return null;
  }

  function handleAddCatItem(catId) {
    const cur = newEntry[catId] || { kind: "domain", value: "", reason: "" };
    const norm = normalizeEntry(cur.kind, cur.value);
    if (!norm) {
      raiseValidationWarning("Vui lòng nhập tên miền hoặc tên ứng dụng trước khi thêm.");
      return;
    }
    const dupCat = findDuplicateInCategories(cur.kind, norm);
    if (dupCat) {
      raiseValidationWarning(`"${norm}" already exists in "${dupCat}".`);
      return;
    }
    const cleanReason = String(cur.reason || "").trim();
    if (!cleanReason) {
      raiseValidationWarning(t("blockReasonRequired"));
      return;
    }
    setWarnMsg("");
    setErr("");
    setCatItems((prev) => ({
      ...prev,
      [catId]: [...(prev[catId] || []), { kind: cur.kind, value: norm, reason: cleanReason }],
    }));
    setNewEntry((prev) => ({ ...prev, [catId]: { kind: cur.kind, value: "", reason: "" } }));
    setDirty(true);
  }

  function handleDeleteCatItem(cat, idx) {
    setCatItems((prev) => ({
      ...prev,
      [cat]: (prev[cat] || []).filter((_, i) => i !== idx),
    }));
    if (editing && editing.cat === cat && editing.idx === idx) {
      setEditing(null);
    }
    setDirty(true);
  }

  function handleSaveEditCatItem() {
    if (!editing || !editing.cat) return;
    const norm = normalizeEntry(editing.kind, editing.value);
    if (!norm) {
      raiseValidationWarning("Domain or app name cannot be empty.");
      return;
    }
    const dupCat = findDuplicateInCategories(editing.kind, norm, editing.cat, editing.idx);
    if (dupCat) {
      raiseValidationWarning(`"${norm}" already exists in "${dupCat}".`);
      return;
    }
    const cleanReason = String(editing.reason || "").trim();
    if (!cleanReason) {
      raiseValidationWarning(t("blockReasonRequired"));
      return;
    }
    setWarnMsg("");
    setErr("");
    setCatItems((prev) => ({
      ...prev,
      [editing.cat]: (prev[editing.cat] || []).map((item, i) =>
        i === editing.idx ? { kind: editing.kind, value: norm, reason: cleanReason } : item
      ),
    }));
    setEditing(null);
    setDirty(true);
  }

  function handleAddAllowed() {
    const norm = normalizeEntry("domain", newAllowed);
    if (!norm) return;
    if (allowedDomains.includes(norm)) {
      raiseValidationWarning(`"${norm}" is already in the Whitelist.`);
      return;
    }
    setWarnMsg("");
    setAllowedDomains((prev) => [...prev, norm]);
    setDirty(true);
    setNewAllowed("");
  }

  const groupLabel = (g) =>
    ({
      study: t("groupStudy"),
      game: t("groupGame"),
      entertainment: t("groupEntertainment"),
      other: t("groupOther"),
    })[g] || g;
  const modeName = (m) => (m === "whitelist" ? t("modeWhitelistName") : t("modeBlacklistName"));

  // Thẻ nhóm nội dung ĐANG BẬT có chứa ứng dụng `normApp` (trả về nhãn thẻ) hay không
  function findEnabledCategoryWithApp(normApp) {
    for (const c of allCategories) {
      const enabled = c.isCustom ? c.enabled : blockedCats.includes(c.id);
      if (!enabled) continue;
      if ((catItems[c.id] || []).some((it) => it.kind === "app" && it.value === normApp)) {
        return c.label;
      }
    }
    return null;
  }

  function handleAddAdvancedAppRule() {
    const matchType = newAppRule.match_type || "name";
    const group = newAppRule.group || "other";
    const rawVal = String(newAppRule.value || "").trim();
    if (!rawVal) {
      raiseValidationWarning(t("emptyAppRuleErr"));
      return;
    }
    let normVal = rawVal;
    if (matchType === "hash") {
      normVal = rawVal.toLowerCase();
      if (!/^[a-f0-9]{64}$/.test(normVal)) {
        raiseValidationWarning(t("invalidSha256Err"));
        return;
      }
    } else if (matchType === "name") {
      normVal = normalizeEntry("app", rawVal);
    }

    const list = appLists[appMode] || [];
    if (list.some((r) => r.match_type === matchType && r.value.toLowerCase() === normVal.toLowerCase())) {
      raiseValidationWarning(t("dupAppRuleErr", { type: matchType, val: normVal }));
      return;
    }
    if (matchType === "name") {
      const cat = findEnabledCategoryWithApp(normVal);
      if (cat) {
        raiseValidationWarning(t("appCategoryConflictErr", { val: normVal, mode: modeName(appMode), cat }));
        return;
      }
    }

    setWarnMsg("");
    setErr("");
    setAppLists((prev) => ({
      ...prev,
      [appMode]: [
        ...(prev[appMode] || []),
        {
          match_type: matchType,
          value: normVal,
          group,
          reason: String(newAppRule.reason || "").trim(),
        },
      ],
    }));
    setNewAppRule((prev) => ({ ...prev, value: "", reason: "" }));
    setDirty(true);
  }

  function handleDeleteAdvancedAppRule(idx) {
    setAppLists((prev) => ({
      ...prev,
      [appMode]: (prev[appMode] || []).filter((_, i) => i !== idx),
    }));
    setDirty(true);
  }

  function handleResetAppList() {
    const list = appLists[appMode] || [];
    if (list.length === 0) return;
    setConfirmResetMode(appMode);
  }

  function handleConfirmResetAppList() {
    if (!confirmResetMode) return;
    setAppLists((prev) => ({ ...prev, [confirmResetMode]: [] }));
    setDirty(true);
    setConfirmResetMode(null);
  }

  async function handleSave(e) {
    e.preventDefault();
    setErr("");
    setWarnMsg("");

    const blockedDomainsList = [];
    const customBlockReasons = {};
    const seenDom = new Set();
    const uiMap = {};

    // Luật đang áp dụng = danh sách của chế độ đang chọn
    const toListPayload = (r) => ({
      match_type: r.match_type || "name",
      value: r.value,
      group: r.group || "other",
      ...(r.reason ? { reason: r.reason } : {}),
    });
    const blacklistPayload = (appLists.blacklist || []).map(toListPayload);
    const whitelistPayload = (appLists.whitelist || []).map(toListPayload);
    const activePayload = appMode === "whitelist" ? whitelistPayload : blacklistPayload;
    const preservedRules = activePayload.map((r) => ({
      ...r,
      action: appMode === "whitelist" ? "allow" : "block",
    }));
    const activeAppKeys = new Set(
      preservedRules.map((r) => `${r.match_type || "name"}:${String(r.value || "").toLowerCase()}`)
    );
    const seenCatApps = new Set();
    const categoryItemsPayload = {};
    const blockAppRules = [];

    const cleanedGroupQuotas = {};
    for (const grp of ["study", "game", "entertainment", "other"]) {
      const raw = String(groupQuotas[grp] ?? "").trim();
      if (raw !== "") {
        const num = Number(raw);
        if (!Number.isFinite(num) || num < 0) {
          raiseValidationWarning(`Ngân sách nhóm "${grp}" phải là số nguyên không âm.`);
          return;
        }
        cleanedGroupQuotas[grp] = Math.floor(num);
      }
    }

    for (const catMeta of allCategories) {
      const cat = catMeta.id;
      // Thẻ chỉ có hiệu lực khi được tick; bỏ tick vẫn giữ dữ liệu trong category_items
      const isEnabled = catMeta.isCustom ? catMeta.enabled : blockedCats.includes(cat);
      categoryItemsPayload[cat] = (catItems[cat] || []).map((it) => ({
        kind: it.kind,
        value: it.value,
        ...(it.reason ? { reason: it.reason } : {}),
      }));
      for (const item of catItems[cat] || []) {
        if (item.kind === "domain") {
          if (seenDom.has(item.value)) {
            raiseValidationWarning(`Duplicate domain "${item.value}" across categories.`);
            return;
          }
          seenDom.add(item.value);
          if (isEnabled) {
            blockedDomainsList.push(item.value);
            if (item.reason) {
              customBlockReasons[item.value] = item.reason;
            }
          }
          if (!catMeta.isCustom) {
            uiMap[`domain:${item.value}`] = cat;
          }
        } else {
          const key = `name:${item.value.toLowerCase()}`;
          if (seenCatApps.has(key)) {
            raiseValidationWarning(`Duplicate app "${item.value}" across categories.`);
            return;
          }
          seenCatApps.add(key);
          if (isEnabled && activeAppKeys.has(key)) {
            raiseValidationWarning(
              t("appCategoryConflictErr", { val: item.value, mode: modeName(appMode), cat: catMeta.label })
            );
            return;
          }
          if (isEnabled) {
            blockAppRules.push({
              match_type: "name",
              value: item.value,
              action: "block",
              group: catMeta.appGroup || "other",
              ...(item.reason ? { reason: item.reason } : {}),
            });
          }
          if (!catMeta.isCustom) {
            uiMap[`app:${item.value}`] = cat;
          }
        }
      }
    }

    const customCategoriesPayload = customCats.map((cc) => {
      const list = catItems[cc.id] || [];
      return {
        id: cc.id,
        label: cc.label,
        enabled: cc.enabled,
        domains: list.filter((x) => x.kind === "domain").map((x) => x.value),
        apps: list.filter((x) => x.kind === "app").map((x) => x.value),
      };
    });

    const content = {
      quota_weekday_min: Number(weekdayMin),
      quota_weekend_min: Number(weekendMin),
      weekly_schedule: schedule,
      schedule_ui: {
        mode: scheduleMode,
        range_config: {
          start: Number(rangeStart),
          end: Number(rangeEnd),
          action: rangeAction === "A" ? "A" : "B",
          days: ["all", "weekdays", "weekends", "today"].includes(rangeDays) ? rangeDays : "all",
        },
        range_schedule: rangeSchedule,
        slots_schedule: slotsSchedule,
      },
      app_rules: {
        mode: appMode || "blacklist",
        rules: [...preservedRules, ...blockAppRules],
        group_quotas_min: cleanedGroupQuotas,
        blacklist_rules: blacklistPayload,
        whitelist_rules: whitelistPayload,
      },
      domain_rules: {
        age_preset: "custom",
        blocked_categories: blockedCats,
        custom_blocked_domains: blockedDomainsList,
        custom_allowed_domains: allowedDomains,
        custom_block_reasons: customBlockReasons,
        custom_categories: customCategoriesPayload,
        category_items: categoryItemsPayload,
        safesearch_enforce: safesearch,
      },
    };
    setSaving(true);
    try {
      const updated = await api.updateDevicePolicy(deviceId, content);
      try {
        localStorage.setItem(`ogk_policy_cat_map_${deviceId}`, JSON.stringify(uiMap));
        localStorage.removeItem(`ogk_policy_adv_names_${deviceId}`);
      } catch {
        // Bỏ qua nếu localStorage bị giới hạn
      }
      saveSchedulePrefs(deviceId, {
        mode: scheduleMode,
        version: updated.version,
        rangeSchedule,
        rangeConfig: {
          start: rangeStart,
          end: rangeEnd,
          action: rangeAction,
          days: rangeDays,
        },
        slotsSchedule,
      });
      setServerSchedule(schedule);
      setVersion(updated.version);
      setDirty(false);
      onNotify?.("success", t("savedPolicyToast", { version: updated.version }));
      onBack?.();
    } catch (e2) {
      const errMsg = e2?.message || t("saveFailed");
      setErr(errMsg);
      onNotify?.("error", errMsg);
    } finally {
      setSaving(false);
    }
  }

  const hasUnsavedChanges = dirty || schedule !== serverSchedule;
  const enabledCategoriesCount = allCategories.filter((c) =>
    c.isCustom ? c.enabled : blockedCats.includes(c.id)
  ).length;

  return (
    <div>
      <div className="page-head">
        <button className="btn btn-secondary btn-sm" onClick={onBack}>
          {t("back")}
        </button>
        <div className="page-head-main">
          <h2>{deviceName || t("deviceFallback")}</h2>
          <span className="chip chip-accent">{t("policyChip", { version })}</span>
          {hasUnsavedChanges && <span className="chip chip-warn">{t("unsavedDraft")}</span>}
        </div>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => setAllSections(!allSectionsOpen)}
        >
          {allSectionsOpen ? t("collapseAllSections") : t("expandAllSections")}
        </button>
      </div>

      {err && <div className="alert alert-error">{err}</div>}
      {warnMsg && <div className="alert-warn">{warnMsg}</div>}

      <form onSubmit={handleSave}>
        <section className="card">
          <SectionToggleHeader
            title={t("dailyTimeLimits")}
            subtitle={t("allowedMinutesPerDay")}
            badge={t("limitsSummaryBadge", { wd: weekdayMin, we: weekendMin })}
            open={openSections.limits}
            onToggle={() => toggleSection("limits")}
          />
          {openSections.limits && (
            <div className="collapsible-body">
              <div className="form-grid">
                <label>
                  {t("weekdaysMin")}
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
                  {t("weekendsMin")}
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

              <details style={{ marginTop: 18 }}>
                <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: "0.9rem" }}>
                  {t("groupQuotasTitle")}
                </summary>
                <p className="muted-xs" style={{ margin: "4px 0 10px" }}>
                  {t("groupQuotasSub")}
                </p>
                <div className="form-grid">
                  {[
                    { key: "study", label: t("groupStudy") },
                    { key: "game", label: t("groupGame") },
                    { key: "entertainment", label: t("groupEntertainment") },
                    { key: "other", label: t("groupOther") },
                  ].map((g) => (
                    <label key={g.key}>
                      {g.label}
                      <input
                        className="input"
                        type="number"
                        min={0}
                        max={1440}
                        placeholder={t("groupQuotaPh")}
                        value={groupQuotas[g.key]}
                        onChange={(e) => {
                          setGroupQuotas((prev) => ({ ...prev, [g.key]: e.target.value }));
                          setDirty(true);
                        }}
                      />
                    </label>
                  ))}
                </div>
              </details>
            </div>
          )}
        </section>

        <section className="card">
          <SectionToggleHeader
            title={`${t("dailyActiveHours")} (${
              showAllDays ? t("weekly7x48") : t("todayLabel", { day: DAY_NAMES[todayDayIdx] })
            })`}
            subtitle={summarizeDaySlots(schedule.slice(todayDayIdx * 48, todayDayIdx * 48 + 48), t)}
            open={openSections.schedule}
            onToggle={() => toggleSection("schedule")}
          />
          {openSections.schedule && (
            <div className="collapsible-body">
              <div className="schedule-controls-bar">
                <div className="mode-switch" role="tablist" aria-label={t("dailyActiveHours")}>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={scheduleMode === "range"}
                    className={`mode-tab ${scheduleMode === "range" ? "active" : ""}`}
                    onClick={() => setScheduleMode("range")}
                  >
                    {t("scheduleModeRange")}
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={scheduleMode === "slots"}
                    className={`mode-tab ${scheduleMode === "slots" ? "active" : ""}`}
                    onClick={() => setScheduleMode("slots")}
                  >
                    {t("scheduleModeSlots")}
                  </button>
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm schedule-toggle-btn"
                  onClick={() => setShowAllDays((v) => !v)}
                >
                  {showAllDays ? t("showTodayOnly") : t("showAll7Days")}
                </button>
              </div>

          {scheduleMode === "range" ? (
            <>
              <div className="schedule-toolbar">
                <label className="schedule-tool-field">
                  <span>{t("from")}</span>
                  <select
                    className="input input-xs"
                    value={rangeStart}
                    onChange={(e) => setRangeStart(Number(e.target.value))}
                  >
                    {TIME_OPTIONS.map((tOpt) => (
                      <option key={tOpt.idx} value={tOpt.idx}>
                        {tOpt.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="schedule-tool-field">
                  <span>{t("to")}</span>
                  <select
                    className="input input-xs"
                    value={rangeEnd}
                    onChange={(e) => setRangeEnd(Number(e.target.value))}
                  >
                    {TO_OPTIONS.map((tOpt) => (
                      <option key={tOpt.idx} value={tOpt.idx}>
                        {tOpt.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="schedule-tool-field">
                  <span>{t("action")}</span>
                  <select
                    className="input input-xs"
                    value={rangeAction}
                    onChange={(e) => setRangeAction(e.target.value)}
                  >
                    <option value="B">{t("blockB")}</option>
                    <option value="A">{t("allowA")}</option>
                  </select>
                </label>
                <label className="schedule-tool-field">
                  <span>{t("days")}</span>
                  <select
                    className="input input-xs"
                    value={rangeDays}
                    onChange={(e) => setRangeDays(e.target.value)}
                  >
                    <option value="all">{t("all7Days")}</option>
                    <option value="weekdays">{t("monFri")}</option>
                    <option value="weekends">{t("satSun")}</option>
                    <option value="today">
                      {t("todayOnlyOption", { day: DAY_NAMES[todayDayIdx] })}
                    </option>
                  </select>
                </label>
                <div className="schedule-tool-actions">
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => applyScheduleRange(rangeStart, rangeEnd, rangeAction, rangeDays, true)}
                  >
                    {t("applyRangeReplace")}
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => applyScheduleRange(rangeStart, rangeEnd, rangeAction, rangeDays, false)}
                  >
                    {t("applyRangeAdd")}
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={blockNightResetAll}
                  >
                    {t("blockNight")}
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    onClick={resetScheduleAllAllowed}
                  >
                    {t("allowAll247")}
                  </button>
                </div>
              </div>

              <div className="schedule-range-preview-row">
                <span className="muted-xs">{t("scheduleModeRangeHint")}</span>
                {rangeStart !== rangeEnd && (
                  <span className={`schedule-preview-pill ${rangeAction === "A" ? "is-a" : "is-b"}`}>
                    {t("schedulePreviewLabel", {
                      from: slotLabel(rangeStart),
                      to: slotLabel(rangeEnd),
                      action: rangeAction === "A" ? t("allowA") : t("blockB"),
                      scope:
                        rangeDays === "weekdays"
                          ? t("monFri")
                          : rangeDays === "weekends"
                            ? t("satSun")
                            : rangeDays === "today"
                              ? DAY_NAMES[todayDayIdx]
                              : t("all7Days"),
                    })}
                  </span>
                )}
              </div>
            </>
          ) : (
            <div className="schedule-slots-bar">
              <span className="muted-xs">{t("scheduleModeSlotsHint")}</span>
              <div className="schedule-tool-actions">
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={blockNightResetAll}
                >
                  {t("blockNight")}
                </button>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={resetScheduleAllAllowed}
                >
                  {t("allowAll247")}
                </button>
              </div>
            </div>
          )}

          <div className="schedule-legend">
            <span>
              <i className="legend-dot slot-a" />
              {t("allowedA")}
            </span>
            <span>
              <i className="legend-dot slot-b" />
              {t("blockedB")}
            </span>
          </div>

          <div className="schedule-wrap">
            <div className="schedule-grid">
              <div className="schedule-hours">
                <span className="schedule-hour-corner">{t("hourCol")}</span>
                {Array.from({ length: 24 }).map((_, h) => (
                  <span key={h} className="schedule-hour-lbl">
                    {String(h).padStart(2, "0")}h
                  </span>
                ))}
              </div>
              {(showAllDays
                ? DAY_NAMES.map((day, dIdx) => ({ day, dIdx }))
                : [{ day: DAY_NAMES[todayDayIdx], dIdx: todayDayIdx }]
              ).map(({ day, dIdx }) => (
                <div className="schedule-row" key={day}>
                  <strong style={{ fontSize: "0.8rem" }}>{day}</strong>
                  {Array.from({ length: 48 }).map((_, sIdx) => {
                    const pos = dIdx * 48 + sIdx;
                    const val = schedule[pos] || "A";
                    return (
                      <button
                        key={pos}
                        type="button"
                        disabled={scheduleMode === "range"}
                        title={`${day} ${slotLabel(sIdx)}–${slotLabel(sIdx + 1)} (${val === "A" ? t("allowedWord") : t("blockedWord")})`}
                        className={`slot ${val === "A" ? "slot-a" : "slot-b"} ${sIdx % 2 === 0 ? "slot-hour-start" : ""}`}
                        onMouseDown={
                          scheduleMode === "slots"
                            ? (e) => {
                                e.preventDefault();
                                const nextVal = val === "A" ? "B" : "A";
                                setDragPaint(nextVal);
                                toggleSlot(pos, nextVal);
                              }
                            : undefined
                        }
                        onMouseEnter={
                          scheduleMode === "slots"
                            ? () => {
                                if (dragPaint) toggleSlot(pos, dragPaint);
                              }
                            : undefined
                        }
                        onKeyDown={
                          scheduleMode === "slots"
                            ? (e) => {
                                if (e.key === "Enter" || e.key === " ") {
                                  e.preventDefault();
                                  toggleSlot(pos);
                                }
                              }
                            : undefined
                        }
                      />
                    );
                  })}
                </div>
              ))}
            </div>
          </div>

          <div className="schedule-selection-box">
            <div className="schedule-selection-head">
              <strong>{t("currentSelectionTitle")}</strong>
              <span className="muted-xs">
                {showAllDays ? t("weekly7x48") : t("todayLabel", { day: DAY_NAMES[todayDayIdx] })}
              </span>
            </div>
            <div className="schedule-selection-days">
              {(showAllDays
                ? DAY_NAMES.map((day, dIdx) => ({ day, dIdx }))
                : [{ day: DAY_NAMES[todayDayIdx], dIdx: todayDayIdx }]
              ).map(({ day, dIdx }) => {
                const daySlice = schedule.slice(dIdx * 48, dIdx * 48 + 48);
                const segments = getDaySegments(daySlice);
                const allowedSegs = segments.filter((s) => s.char === "A");
                const blockedSegs = segments.filter((s) => s.char === "B");
                const allowedHours = formatHoursCount(
                  allowedSegs.reduce((acc, s) => acc + (s.end - s.start), 0)
                );
                const blockedHours = formatHoursCount(
                  blockedSegs.reduce((acc, s) => acc + (s.end - s.start), 0)
                );
                return (
                  <div className="schedule-selection-day" key={`sel-${day}`}>
                    <span className="schedule-selection-day-lbl">{day}</span>
                    <div className="schedule-selection-groups">
                      <div className="schedule-selection-group">
                        <span className="schedule-group-tag is-a">
                          {t("allowedWord")} ({allowedHours}h)
                        </span>
                        {allowedSegs.length === 0 ? (
                          <span className="muted-xs">{t("currentSelectionEmpty")}</span>
                        ) : (
                          allowedSegs.map((seg) => (
                            <button
                              key={`a-${seg.start}`}
                              type="button"
                              className="range-chip is-a"
                              title={t("removeAllowRangeTitle", {
                                from: slotLabel(seg.start),
                                to: slotLabel(seg.end),
                              })}
                              onClick={() => flipDayRange(dIdx, seg.start, seg.end, "B")}
                            >
                              <span>
                                {slotLabel(seg.start)}–{slotLabel(seg.end)}
                              </span>
                            </button>
                          ))
                        )}
                      </div>
                      <div className="schedule-selection-group">
                        <span className="schedule-group-tag is-b">
                          {t("blockedWord")} ({blockedHours}h)
                        </span>
                        {blockedSegs.length === 0 ? (
                          <span className="muted-xs">{t("currentSelectionEmpty")}</span>
                        ) : (
                          blockedSegs.map((seg) => (
                            <button
                              key={`b-${seg.start}`}
                              type="button"
                              className="range-chip is-b"
                              title={t("removeBlockRangeTitle", {
                                from: slotLabel(seg.start),
                                to: slotLabel(seg.end),
                              })}
                              onClick={() => flipDayRange(dIdx, seg.start, seg.end, "A")}
                            >
                              <span>
                                {slotLabel(seg.start)}–{slotLabel(seg.end)}
                              </span>
                              <span className="range-chip-x" aria-hidden="true">
                                ×
                              </span>
                            </button>
                          ))
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
            </div>
          )}
        </section>

        <section className="card">
          <SectionToggleHeader
            title={t("domainFilterTitle")}
            subtitle={t("domainFilterSub")}
            badge={t("filteringSummaryBadge", {
              cats: enabledCategoriesCount,
              whitelist: allowedDomains.length,
              apps: (appLists[appMode] || []).length,
            })}
            open={openSections.filtering}
            onToggle={() => toggleSection("filtering")}
          />
          {openSections.filtering && (
            <div className="collapsible-body">

          <label className="check-row" style={{ marginBottom: 16 }}>
            <input
              type="checkbox"
              checked={safesearch}
              onChange={(e) => {
                setSafesearch(e.target.checked);
                setDirty(true);
              }}
            />
            <span>{t("enforceSafesearch")}</span>
          </label>

          <div className="add-cat-bar">
            <input
              className="input input-xs"
              placeholder={t("newCatPlaceholder")}
              value={newCatName}
              onChange={(e) => setNewCatName(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  handleAddCategory();
                }
              }}
            />
            <button
              type="button"
              className="btn btn-sm"
              onClick={handleAddCategory}
            >
              {t("addCategoryBtn")}
            </button>
          </div>

          <p className="muted-xs" style={{ margin: "0 0 10px" }}>
            {t("catTickHint")}
          </p>

          <div className="cat-grid">
            {allCategories.map((catMeta) => {
              const cat = catMeta.id;
              const items = catItems[cat] || [];
              const draft = newEntry[cat] || { kind: "domain", value: "" };
              const checked = catMeta.isCustom ? catMeta.enabled : blockedCats.includes(cat);
              return (
                <div className={`cat-card ${checked ? "cat-card-active" : ""}`} key={cat}>
                  <div className="cat-card-head">
                    <label className="cat-toggle" style={{ margin: 0 }}>
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleCategory(cat, catMeta.isCustom)}
                      />
                      {catMeta.label}
                    </label>
                    <div className="row-actions">
                      {catMeta.isCustom && <span className="badge badge-custom">{t("customBadge")}</span>}
                      <span className="muted-xs">{t("itemsCount", { count: items.length })}</span>
                      {catMeta.isCustom && (
                        <button
                          type="button"
                          className="btn btn-ghost btn-xs"
                          title={t("deleteCategoryTitle")}
                          onClick={() => handleDeleteCustomCategory(cat)}
                        >
                          ✕
                        </button>
                      )}
                    </div>
                  </div>

                  <div className="cat-items">
                    {items.length === 0 ? (
                      <p className="muted-xs" style={{ margin: "6px 0" }}>
                        {t("noCustomItems")}
                      </p>
                    ) : (
                      items.map((item, idx) => {
                        const isEdit = editing && editing.cat === cat && editing.idx === idx;
                        return (
                          <div className="rule-row" key={`${item.kind}-${item.value}`}>
                            {isEdit ? (
                              <>
                                <select
                                  className="input input-xs"
                                  value={editing.kind}
                                  onChange={(e) =>
                                    setEditing({ ...editing, kind: e.target.value })
                                  }
                                >
                                  <option value="domain">{t("domainOption")}</option>
                                  <option value="app">{t("appOption")}</option>
                                </select>
                                <input
                                  className="input input-xs"
                                  value={editing.value}
                                  onChange={(e) =>
                                    setEditing({ ...editing, value: e.target.value })
                                  }
                                  onKeyDown={(e) => {
                                    if (e.key === "Enter") {
                                      e.preventDefault();
                                      handleSaveEditCatItem();
                                    }
                                  }}
                                />
                                <input
                                  className="input input-xs"
                                  placeholder={t("blockReasonPlaceholder")}
                                  value={editing.reason || ""}
                                  onChange={(e) =>
                                    setEditing({ ...editing, reason: e.target.value })
                                  }
                                  onKeyDown={(e) => {
                                    if (e.key === "Enter") {
                                      e.preventDefault();
                                      handleSaveEditCatItem();
                                    }
                                  }}
                                />
                                <button
                                  type="button"
                                  className="btn btn-sm"
                                  onClick={handleSaveEditCatItem}
                                >
                                  {t("ok")}
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-ghost btn-sm"
                                  onClick={() => setEditing(null)}
                                >
                                  {t("cancel")}
                                </button>
                              </>
                            ) : (
                              <>
                                <span
                                  className={`badge ${item.kind === "app" ? "badge-app" : "badge-web"}`}
                                >
                                  {item.kind === "app" ? t("appOption") : t("domainOption")}
                                </span>
                                <span className="rule-val">{item.value}</span>
                                {item.reason && (
                                  <span className="muted-xs" title={item.reason}>
                                    — {item.reason}
                                  </span>
                                )}
                                <button
                                  type="button"
                                  className="btn btn-ghost btn-xs"
                                  title={t("edit")}
                                  onClick={() =>
                                    setEditing({
                                      cat,
                                      idx,
                                      kind: item.kind,
                                      value: item.value,
                                      reason: item.reason || "",
                                    })
                                  }
                                >
                                  ✎
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-ghost btn-xs"
                                  title={t("del")}
                                  onClick={() => handleDeleteCatItem(cat, idx)}
                                >
                                  ✕
                                </button>
                              </>
                            )}
                          </div>
                        );
                      })
                    )}
                  </div>

                  <div className="cat-add-row cat-add-row-editor">
                    <select
                      className="input input-xs"
                      value={draft.kind}
                      onChange={(e) =>
                        setNewEntry((prev) => ({
                          ...prev,
                          [cat]: { ...draft, kind: e.target.value },
                        }))
                      }
                    >
                      <option value="domain">{t("domainOption")}</option>
                      <option value="app">{t("appOption")}</option>
                    </select>
                    <input
                      className="input input-xs"
                      placeholder={catMeta.hint}
                      value={draft.value}
                      onChange={(e) =>
                        setNewEntry((prev) => ({
                          ...prev,
                          [cat]: { ...draft, value: e.target.value },
                        }))
                      }
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          e.preventDefault();
                          handleAddCatItem(cat);
                        }
                      }}
                    />
                    <input
                      className="input input-xs"
                      placeholder={t("blockReasonPlaceholder")}
                      value={draft.reason || ""}
                      onChange={(e) =>
                        setNewEntry((prev) => ({
                          ...prev,
                          [cat]: { ...draft, reason: e.target.value },
                        }))
                      }
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          e.preventDefault();
                          handleAddCatItem(cat);
                        }
                      }}
                    />
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => handleAddCatItem(cat)}
                    >
                      {t("addBtn")}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="allowed-box">
            <SectionToggleHeader
              compact
              title={t("whitelistTitle")}
              subtitle={t("whitelistHint")}
              badge={t("itemsCount", { count: allowedDomains.length })}
              open={openSections.whitelist}
              onToggle={() => toggleSection("whitelist")}
            />
            {openSections.whitelist && (
              <div className="collapsible-body-compact">
                <div className="cat-items">
                  {allowedDomains.length === 0 ? (
                    <p className="muted-xs" style={{ margin: "4px 0" }}>
                      {t("noWhitelist")}
                    </p>
                  ) : (
                    allowedDomains.map((dom, idx) => (
                      <div className="rule-row" key={dom}>
                        <span className="badge badge-app">{t("allowA")}</span>
                        <span className="rule-val">{dom}</span>
                        <button
                          type="button"
                          className="btn btn-ghost btn-xs"
                          title={t("del")}
                          onClick={() => {
                            setAllowedDomains((prev) => prev.filter((_, i) => i !== idx));
                            setDirty(true);
                          }}
                        >
                          ✕
                        </button>
                      </div>
                    ))
                  )}
                </div>
                <div className="cat-add-row">
                  <input
                    className="input input-xs"
                    placeholder={t("whitelistPlaceholder")}
                    value={newAllowed}
                    onChange={(e) => setNewAllowed(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        handleAddAllowed();
                      }
                    }}
                  />
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={handleAddAllowed}
                  >
                    {t("addBtn")}
                  </button>
                </div>
              </div>
            )}
          </div>

          <div className="allowed-box" style={{ marginTop: 14 }}>
            <SectionToggleHeader
              compact
              title={t("appControlTitle")}
              subtitle={t("appControlSub")}
              badge={t("appControlSummaryBadge", {
                mode: modeName(appMode),
                count: (appLists[appMode] || []).length,
              })}
              open={openSections.appControl}
              onToggle={() => toggleSection("appControl")}
            />
            {openSections.appControl && (
              <div className="collapsible-body-compact">
            <div className="app-mode-row">
              <label className="app-mode-field">
                <span className="app-mode-label">{t("appModeLabel")}</span>
                <select
                  className="input input-xs"
                  value={appMode}
                  onChange={(e) => {
                    setAppMode(e.target.value);
                    setDirty(true);
                  }}
                >
                  <option value="blacklist">{t("appModeBlacklist")}</option>
                  <option value="whitelist">{t("appModeWhitelist")}</option>
                </select>
              </label>
              <button
                type="button"
                className="btn btn-danger btn-sm app-reset-btn"
                onClick={handleResetAppList}
                disabled={(appLists[appMode] || []).length === 0}
              >
                {t("appResetList", { mode: modeName(appMode) })}
              </button>
            </div>
            <p className="muted-xs" style={{ margin: "8px 0" }}>
              {appMode === "blacklist" ? t("appBlacklistHelp") : t("appWhitelistHelp")}{" "}
              {t("appOtherListKept", {
                mode: modeName(appMode === "whitelist" ? "blacklist" : "whitelist"),
                count: (appLists[appMode === "whitelist" ? "blacklist" : "whitelist"] || []).length,
              })}
            </p>

            <div className="cat-items">
              {(appLists[appMode] || []).length === 0 ? (
                <p className="muted-xs" style={{ margin: "4px 0" }}>
                  {t("noAppListItems", { mode: modeName(appMode) })}
                </p>
              ) : (
                (appLists[appMode] || []).map((rule, idx) => {
                  const blocked = appMode === "blacklist";
                  return (
                    <div className="rule-row" key={`${appMode}-${rule.match_type}-${rule.value}-${idx}`}>
                      <span className={`badge ${blocked ? "badge-web" : "badge-app"}`}>
                        {blocked ? t("appBlockBadge") : t("appAllowBadge")}
                      </span>
                      <span className="badge badge-custom">{rule.match_type.toUpperCase()}</span>
                      <span className="chip">{groupLabel(rule.group)}</span>
                      <span className="rule-val" title={rule.value}>
                        {rule.value}
                      </span>
                      {rule.reason && (
                        <span className="muted-xs" title={rule.reason}>
                          — {rule.reason}
                        </span>
                      )}
                      <button
                        type="button"
                        className="btn btn-ghost btn-xs"
                        title={t("del")}
                        onClick={() => handleDeleteAdvancedAppRule(idx)}
                      >
                        ✕
                      </button>
                    </div>
                  );
                })
              )}
            </div>

            <div className="cat-add-row" style={{ flexWrap: "wrap" }}>
              <select
                className="input input-xs"
                value={newAppRule.match_type}
                onChange={(e) =>
                  setNewAppRule((prev) => ({
                    ...prev,
                    match_type: e.target.value,
                  }))
                }
              >
                <option value="name">{t("appMatchName")}</option>
                <option value="path">{t("appMatchPath")}</option>
                <option value="hash">{t("appMatchHash")}</option>
              </select>
              <select
                className="input input-xs"
                value={newAppRule.group}
                onChange={(e) => setNewAppRule((prev) => ({ ...prev, group: e.target.value }))}
              >
                {APP_GROUPS.map((g) => (
                  <option key={g} value={g}>
                    {groupLabel(g)}
                  </option>
                ))}
              </select>
              <input
                className="input input-xs"
                style={{ flex: "1 1 220px" }}
                placeholder={
                  newAppRule.match_type === "hash"
                    ? t("appPhHash")
                    : newAppRule.match_type === "path"
                      ? t("appPhPath")
                      : t("appPhName")
                }
                value={newAppRule.value}
                onChange={(e) => setNewAppRule((prev) => ({ ...prev, value: e.target.value }))}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    handleAddAdvancedAppRule();
                  }
                }}
              />
              <input
                className="input input-xs"
                style={{ flex: "1 1 160px" }}
                placeholder={t("appReasonPh")}
                value={newAppRule.reason}
                onChange={(e) => setNewAppRule((prev) => ({ ...prev, reason: e.target.value }))}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    handleAddAdvancedAppRule();
                  }
                }}
              />
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={handleAddAdvancedAppRule}
              >
                {t("addBtn")}
              </button>
            </div>
              </div>
            )}
          </div>
            </div>
          )}
        </section>

        <div className="card policy-save-card">
          <div className="form-actions" style={{ marginTop: 0 }}>
            <button className="btn" type="submit" disabled={saving}>
              {saving ? t("saving") : t("saveAndApply")}
            </button>
            <span className="muted-xs">{t("draftApplyHint")}</span>
          </div>
        </div>
      </form>

      <section className="card policy-history-card">
        <SectionToggleHeader
          title={t("policyHistoryTitle")}
          subtitle={t("policyHistorySub")}
          badge={t("itemsCount", { count: historyData.total })}
          open={openSections.history}
          onToggle={() => toggleSection("history")}
        />
        {openSections.history && (
          <div className="collapsible-body">

        {historyLoading && historyData.items.length === 0 ? (
          <p className="muted-sm">{t("loading")}</p>
        ) : historyData.items.length === 0 ? (
          <p className="muted-sm">{t("policyHistoryEmpty")}</p>
        ) : (
          <ul className="policy-history-list">
            {historyData.items.map((entry) => (
              <li className="policy-history-item" key={entry.policy_id}>
                <div className="policy-history-head">
                  <span className="chip chip-accent">
                    {t("policyHistoryVersion", { version: entry.version })}
                  </span>
                  <span className="muted-xs">
                    {new Date(entry.created_at).toLocaleString("vi-VN")}
                  </span>
                </div>
                <ul className="policy-history-changes">
                  {entry.changes.map((ch, idx) => (
                    <li key={idx}>
                      <span aria-hidden="true">{ch.icon}</span>
                      <span>{ch.text}</span>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        )}

        {historyData.pages > 1 && (
          <div className="pager-bar">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={historyData.page <= 1 || historyLoading}
              onClick={() => setHistoryPage((p) => Math.max(1, p - 1))}
            >
              {t("pagerPrev")}
            </button>
            <span className="muted-xs">
              {t("pagerPageOf", { page: historyData.page, pages: historyData.pages })}
            </span>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={historyData.page >= historyData.pages || historyLoading}
              onClick={() => setHistoryPage((p) => Math.min(historyData.pages, p + 1))}
            >
              {t("pagerNext")}
            </button>
          </div>
        )}
          </div>
        )}
      </section>

      <ConfirmModal
        open={Boolean(confirmResetMode)}
        title={t("appResetConfirmTitle", { mode: modeName(confirmResetMode || "blacklist") })}
        message={t("appResetConfirm", {
          count: (appLists[confirmResetMode] || []).length,
          mode: modeName(confirmResetMode || "blacklist"),
          other: modeName(confirmResetMode === "whitelist" ? "blacklist" : "whitelist"),
        })}
        confirmLabel={t("appResetConfirmBtn")}
        cancelLabel={t("cancel")}
        onConfirm={handleConfirmResetAppList}
        onCancel={() => setConfirmResetMode(null)}
      />
    </div>
  );
}
