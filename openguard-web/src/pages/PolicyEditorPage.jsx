import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useI18n } from "../i18n.jsx";

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const TIME_OPTIONS = Array.from({ length: 48 }).map((_, idx) => {
  const hh = String(Math.floor(idx / 2)).padStart(2, "0");
  const mm = idx % 2 ? "30" : "00";
  return { idx, label: `${hh}:${mm}` };
});

function slotLabel(idx) {
  if (idx === 48) return "24:00";
  const hh = String(Math.floor(idx / 2)).padStart(2, "0");
  const mm = idx % 2 ? "30" : "00";
  return `${hh}:${mm}`;
}

function summarizeDaySlots(daySlice, t) {
  const ranges = [];
  let i = 0;
  while (i < 48) {
    const ch = daySlice[i] || "A";
    let j = i + 1;
    while (j < 48 && (daySlice[j] || "A") === ch) j++;
    if (ch === "A") ranges.push(`${slotLabel(i)}–${slotLabel(j)}`);
    i = j;
  }
  const allowedCount = daySlice.split("").filter((c) => c === "A").length;
  const hours = (allowedCount * 0.5).toFixed(allowedCount % 2 ? 1 : 0);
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

export default function PolicyEditorPage({ deviceId, onBack, onNotify }) {
  const { t } = useI18n();
  const [deviceName, setDeviceName] = useState("");
  const [version, setVersion] = useState(0);
  const [weekdayMin, setWeekdayMin] = useState(90);
  const [weekendMin, setWeekendMin] = useState(120);
  const [schedule, setSchedule] = useState("A".repeat(7 * 48));
  const [rangeStart, setRangeStart] = useState(44); // 22:00
  const [rangeEnd, setRangeEnd] = useState(12); // 06:00
  const [rangeAction, setRangeAction] = useState("B"); // B = Block, A = Allow
  const [rangeDays, setRangeDays] = useState("all"); // all | weekdays | weekends
  const [showAllDays, setShowAllDays] = useState(false);
  const todayDayIdx = (new Date().getDay() + 6) % 7; // 0=Mon .. 6=Sun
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
  const [advancedAppRules, setAdvancedAppRules] = useState([]);
  const [groupQuotas, setGroupQuotas] = useState({
    study: "",
    game: "",
    entertainment: "",
    other: "",
  });
  const [newAppRule, setNewAppRule] = useState({
    action: "allow",
    match_type: "hash",
    group: "other",
    value: "",
    reason: "",
  });
  const [warnMsg, setWarnMsg] = useState("");
  const [err, setErr] = useState("");
  const [saving, setSaving] = useState(false);
  const [historyPage, setHistoryPage] = useState(1);
  const [historyData, setHistoryData] = useState({
    page: 1,
    pages: 1,
    total: 0,
    items: [],
  });
  const [historyLoading, setHistoryLoading] = useState(false);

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
        const savedMap = loadSavedCatMap(deviceId);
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

        setAppMode(appRulesObj.mode || "blacklist");
        const loadedAdv = [];
        for (const r of appRulesObj.rules || []) {
          if (!((r.match_type || "name") === "name" && r.action === "block")) {
            loadedAdv.push({
              match_type: r.match_type || "name",
              value: String(r.value || ""),
              action: r.action || "allow",
              group: r.group || "other",
              reason: String(r.reason || "").trim(),
            });
          }
        }
        setAdvancedAppRules(loadedAdv);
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
        const seenApps = new Set(customAppSet);
        for (const r of appRulesObj.rules || []) {
          if ((r.match_type || "name") !== "name" || r.action !== "block") continue;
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

  function toggleSlot(idx) {
    const chars = schedule.split("");
    chars[idx] = chars[idx] === "A" ? "B" : "A";
    setSchedule(chars.join(""));
    setDirty(true);
  }

  function applyScheduleRange(startIdx = rangeStart, endIdx = rangeEnd, action = rangeAction, dayScope = rangeDays) {
    const start = Number(startIdx);
    const end = Number(endIdx);
    if (start === end) {
      raiseValidationWarning("Start time and end time cannot be the same.");
      return;
    }
    const chars = schedule.split("");
    const targetDays =
      dayScope === "weekdays"
        ? [0, 1, 2, 3, 4]
        : dayScope === "weekends"
          ? [5, 6]
          : [0, 1, 2, 3, 4, 5, 6];

    for (const dIdx of targetDays) {
      for (let sIdx = 0; sIdx < 48; sIdx++) {
        const inRange = start < end ? sIdx >= start && sIdx < end : sIdx >= start || sIdx < end;
        if (inRange) {
          chars[dIdx * 48 + sIdx] = action;
        }
      }
    }
    setWarnMsg("");
    setSchedule(chars.join(""));
    setDirty(true);
  }

  function resetScheduleAllAllowed() {
    setSchedule("A".repeat(7 * 48));
    setDirty(true);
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

  function handleAddAdvancedAppRule() {
    const matchType = newAppRule.match_type || "name";
    const action = newAppRule.action || "allow";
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

    const dupAdv = advancedAppRules.some(
      (r) => r.match_type === matchType && r.value.toLowerCase() === normVal.toLowerCase()
    );
    const dupCat =
      matchType === "name" &&
      action === "block" &&
      findDuplicateInCategories("app", normVal.toLowerCase());
    if (dupAdv || dupCat) {
      raiseValidationWarning(t("dupAppRuleErr", { type: matchType, val: normVal }));
      return;
    }

    setWarnMsg("");
    setErr("");
    setAdvancedAppRules((prev) => [
      ...prev,
      {
        match_type: matchType,
        value: normVal,
        action,
        group,
        reason: String(newAppRule.reason || "").trim(),
      },
    ]);
    setNewAppRule((prev) => ({ ...prev, value: "", reason: "" }));
    setDirty(true);
  }

  function handleDeleteAdvancedAppRule(idx) {
    setAdvancedAppRules((prev) => prev.filter((_, i) => i !== idx));
    setDirty(true);
  }

  async function handleSave(e) {
    e.preventDefault();
    setErr("");
    setWarnMsg("");

    const blockedDomainsList = [];
    const customBlockReasons = {};
    const seenDom = new Set();
    const uiMap = {};

    const preservedRules = advancedAppRules.map((r) => ({
      match_type: r.match_type || "name",
      value: r.value,
      action: r.action || "allow",
      group: r.group || "other",
      ...(r.reason ? { reason: r.reason } : {}),
    }));
    const seenAppKeys = new Set(
      preservedRules.map((r) => `${r.match_type || "name"}:${String(r.value || "").toLowerCase()}`)
    );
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
      const isEnabled = catMeta.isCustom ? catMeta.enabled : true;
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
          if (seenAppKeys.has(key)) {
            raiseValidationWarning(`Duplicate app "${item.value}" across categories.`);
            return;
          }
          seenAppKeys.add(key);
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
      app_rules: {
        mode: appMode || "blacklist",
        rules: [...preservedRules, ...blockAppRules],
        group_quotas_min: cleanedGroupQuotas,
      },
      domain_rules: {
        age_preset: "custom",
        blocked_categories: blockedCats,
        custom_blocked_domains: blockedDomainsList,
        custom_allowed_domains: allowedDomains,
        custom_block_reasons: customBlockReasons,
        custom_categories: customCategoriesPayload,
        safesearch_enforce: safesearch,
      },
    };
    setSaving(true);
    try {
      const updated = await api.updateDevicePolicy(deviceId, content);
      try {
        localStorage.setItem(`ogk_policy_cat_map_${deviceId}`, JSON.stringify(uiMap));
      } catch {
        // Bỏ qua nếu localStorage bị giới hạn
      }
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

  return (
    <div>
      <div className="page-head">
        <button className="btn btn-secondary btn-sm" onClick={onBack}>
          {t("back")}
        </button>
        <div className="page-head-main">
          <h2>{deviceName || t("deviceFallback")}</h2>
          <span className="chip chip-accent">{t("policyChip", { version })}</span>
          {dirty && <span className="chip chip-warn">{t("unsavedDraft")}</span>}
        </div>
      </div>

      {err && <div className="alert alert-error">{err}</div>}
      {warnMsg && <div className="alert-warn">{warnMsg}</div>}

      <form onSubmit={handleSave}>
        <section className="card">
          <div className="card-head">
            <h3>{t("dailyTimeLimits")}</h3>
            <p className="muted-sm">{t("allowedMinutesPerDay")}</p>
          </div>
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

          <div style={{ marginTop: 18 }}>
            <strong style={{ display: "block", fontSize: "0.9rem" }}>
              {t("groupQuotasTitle")}
            </strong>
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
          </div>
        </section>

        <section className="card">
          <div className="card-head card-head-split">
            <div className="card-head-info">
              <h3>
                {t("dailyActiveHours")} (
                {showAllDays ? t("weekly7x48") : t("todayLabel", { day: DAY_NAMES[todayDayIdx] })})
              </h3>
              <p className="muted-sm">
                {summarizeDaySlots(schedule.slice(todayDayIdx * 48, todayDayIdx * 48 + 48), t)}
              </p>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm schedule-toggle-btn"
              onClick={() => setShowAllDays((v) => !v)}
            >
              {showAllDays ? t("showTodayOnly") : t("showAll7Days")}
            </button>
          </div>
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
                {TIME_OPTIONS.map((tOpt) => (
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
              </select>
            </label>
            <div className="schedule-tool-actions">
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => applyScheduleRange()}
              >
                {t("applyRange")}
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => applyScheduleRange(44, 12, "B", "all")}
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
              {(showAllDays ? DAY_NAMES.map((day, dIdx) => ({ day, dIdx })) : [{ day: DAY_NAMES[todayDayIdx], dIdx: todayDayIdx }]).map(({ day, dIdx }) => (
                <div className="schedule-row" key={day}>
                  <strong style={{ fontSize: "0.8rem" }}>{day}</strong>
                  {Array.from({ length: 48 }).map((_, sIdx) => {
                    const pos = dIdx * 48 + sIdx;
                    const val = schedule[pos] || "A";
                    return (
                      <button
                        key={pos}
                        type="button"
                        title={`${day} ${slotLabel(sIdx)}–${slotLabel(sIdx + 1)} (${val === "A" ? t("allowedWord") : t("blockedWord")})`}
                        className={`slot ${val === "A" ? "slot-a" : "slot-b"} ${sIdx % 2 === 0 ? "slot-hour-start" : ""}`}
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
            <h3>{t("domainFilterTitle")}</h3>
            <p className="muted-sm">{t("domainFilterSub")}</p>
          </div>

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
            <div className="cat-card-head">
              <strong>{t("whitelistTitle")}</strong>
              <span className="muted-xs">{t("whitelistHint")}</span>
            </div>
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

          <div className="allowed-box" style={{ marginTop: 14 }}>
            <div className="cat-card-head">
              <strong>{t("appControlTitle")}</strong>
              <span className="muted-xs">{t("appControlSub")}</span>
            </div>
            <label style={{ maxWidth: 480 }}>
              <span className="muted-xs" style={{ display: "block", marginBottom: 4 }}>
                {t("appModeLabel")}
              </span>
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

            <div className="cat-items">
              {advancedAppRules.length === 0 ? (
                <p className="muted-xs" style={{ margin: "4px 0" }}>
                  {t("noAdvancedAppRules")}
                </p>
              ) : (
                advancedAppRules.map((rule, idx) => (
                  <div
                    className="rule-row"
                    key={`${rule.match_type}-${rule.value}-${idx}`}
                  >
                    <span
                      className={`badge ${rule.action === "allow" ? "badge-app" : "badge-web"}`}
                    >
                      {rule.action === "allow" ? "ALLOW" : "BLOCK"}
                    </span>
                    <span className="badge badge-custom">{rule.match_type.toUpperCase()}</span>
                    <span className="chip">{rule.group}</span>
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
                ))
              )}
            </div>

            <div className="cat-add-row" style={{ flexWrap: "wrap" }}>
              <select
                className="input input-xs"
                value={newAppRule.action}
                onChange={(e) =>
                  setNewAppRule((prev) => ({ ...prev, action: e.target.value }))
                }
              >
                <option value="allow">{t("appActionAllow")}</option>
                <option value="block">{t("appActionBlock")}</option>
              </select>
              <select
                className="input input-xs"
                value={newAppRule.match_type}
                onChange={(e) =>
                  setNewAppRule((prev) => ({ ...prev, match_type: e.target.value }))
                }
              >
                <option value="hash">{t("appMatchHash")}</option>
                <option value="path">{t("appMatchPath")}</option>
                <option value="name">{t("appMatchName")}</option>
              </select>
              <select
                className="input input-xs"
                value={newAppRule.group}
                onChange={(e) =>
                  setNewAppRule((prev) => ({ ...prev, group: e.target.value }))
                }
              >
                <option value="study">{t("groupStudy")}</option>
                <option value="game">{t("groupGame")}</option>
                <option value="entertainment">{t("groupEntertainment")}</option>
                <option value="other">{t("groupOther")}</option>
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
                onChange={(e) =>
                  setNewAppRule((prev) => ({ ...prev, value: e.target.value }))
                }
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
                onChange={(e) =>
                  setNewAppRule((prev) => ({ ...prev, reason: e.target.value }))
                }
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

          <div className="form-actions">
            <button className="btn" type="submit" disabled={saving}>
              {saving ? t("saving") : t("saveAndApply")}
            </button>
            <span className="muted-xs">
              Draft changes take effect only after clicking Save &amp; Apply.
            </span>
          </div>
        </section>
      </form>

      <section className="card policy-history-card">
        <div className="card-head card-head-split">
          <div className="card-head-info">
            <h3>{t("policyHistoryTitle")}</h3>
            <p className="muted-sm">{t("policyHistorySub")}</p>
          </div>
          <span className="chip">{historyData.total}</span>
        </div>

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
      </section>
    </div>
  );
}
