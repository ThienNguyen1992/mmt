import { useEffect, useState } from "react";
import { api } from "./api/client";
import { useI18n } from "./i18n.jsx";

// Nhãn nhóm nội dung hiển thị cho trẻ (khớp với PolicyEditorPage).
const CATEGORY_LABELS = {
  social_media: "Mạng xã hội",
  gaming: "Trò chơi",
  entertainment: "Giải trí",
  inappropriate: "Nội dung không phù hợp",
  education: "Học tập",
  uncategorized: "Chưa phân loại",
};

function readPolicy(raw) {
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function prettyNames(list, t) {
  const names = (list || []).filter(Boolean);
  if (names.length <= 3) return names.join(", ");
  return `${names.slice(0, 3).join(", ")} ${t("kidRulesMore", { n: names.length - 3 })}`;
}

function allowedHours(schedule) {
  if (typeof schedule !== "string") return null;
  const allowed = [...schedule].filter((c) => c === "A").length;
  return Math.round(allowed / 2);
}

function appRuleMap(policy) {
  const map = new Map();
  for (const rule of policy?.app_rules?.rules || []) {
    map.set(`${rule.match_type}:${String(rule.value).toLowerCase()}`, rule);
  }
  return map;
}

function categorySet(policy) {
  return new Set(policy?.domain_rules?.blocked_categories || []);
}

export function buildChanges(oldRaw, newRaw, t) {
  const prev = readPolicy(oldRaw);
  const next = readPolicy(newRaw);
  if (!next) return [{ icon: "📝", text: t("kidRuleUnknownChange") }];

  const changes = [];
  const weekday = next.quota_weekday_min;
  const weekend = next.quota_weekend_min;

  if (!prev) {
    changes.push({ icon: "📝", text: t("kidRuleFirstVersion") });
    if (typeof weekday === "number") {
      changes.push({ icon: "⏰", text: t("kidRuleQuotaWeekdayNew", { to: weekday }) });
    }
    if (typeof weekend === "number") {
      changes.push({ icon: "🎉", text: t("kidRuleQuotaWeekendNew", { to: weekend }) });
    }
    return changes;
  }

  if (prev.quota_weekday_min !== weekday) {
    changes.push({
      icon: "⏰",
      text: t("kidRuleQuotaWeekday", { from: prev.quota_weekday_min, to: weekday }),
    });
  }
  if (prev.quota_weekend_min !== weekend) {
    changes.push({
      icon: "🎉",
      text: t("kidRuleQuotaWeekend", { from: prev.quota_weekend_min, to: weekend }),
    });
  }

  const oldHours = allowedHours(prev.weekly_schedule);
  const newHours = allowedHours(next.weekly_schedule);
  if (oldHours !== null && newHours !== null && oldHours !== newHours) {
    changes.push({
      icon: "📅",
      text: t("kidRuleAllowedHours", { from: oldHours, to: newHours }),
    });
  }

  const oldCats = categorySet(prev);
  const newCats = categorySet(next);
  const addedCats = [...newCats].filter((c) => !oldCats.has(c));
  const removedCats = [...oldCats].filter((c) => !newCats.has(c));
  if (addedCats.length) {
    changes.push({
      icon: "🚫",
      text: t("kidRuleCategoryAdded", {
        names: addedCats.map((c) => CATEGORY_LABELS[c] || c).join(", "),
      }),
    });
  }
  if (removedCats.length) {
    changes.push({
      icon: "✅",
      text: t("kidRuleCategoryRemoved", {
        names: removedCats.map((c) => CATEGORY_LABELS[c] || c).join(", "),
      }),
    });
  }

  const domainDiff = (oldList = [], newList = []) => {
    const before = new Set(oldList.map((d) => String(d).toLowerCase()));
    const after = new Set(newList.map((d) => String(d).toLowerCase()));
    return {
      added: [...after].filter((d) => !before.has(d)),
      removed: [...before].filter((d) => !after.has(d)),
    };
  };

  const blockedDomains = domainDiff(
    prev.domain_rules?.custom_blocked_domains,
    next.domain_rules?.custom_blocked_domains
  );
  if (blockedDomains.added.length) {
    changes.push({
      icon: "🔒",
      text: t("kidRuleDomainAdded", { names: prettyNames(blockedDomains.added, t) }),
    });
  }
  if (blockedDomains.removed.length) {
    changes.push({
      icon: "🔓",
      text: t("kidRuleDomainRemoved", { names: prettyNames(blockedDomains.removed, t) }),
    });
  }

  const allowedDomains = domainDiff(
    prev.domain_rules?.custom_allowed_domains,
    next.domain_rules?.custom_allowed_domains
  );
  if (allowedDomains.added.length) {
    changes.push({
      icon: "⭐",
      text: t("kidRuleAllowAdded", { names: prettyNames(allowedDomains.added, t) }),
    });
  }
  if (allowedDomains.removed.length) {
    changes.push({
      icon: "➖",
      text: t("kidRuleAllowRemoved", { names: prettyNames(allowedDomains.removed, t) }),
    });
  }

  const oldSafe = prev.domain_rules?.safesearch_enforce;
  const newSafe = next.domain_rules?.safesearch_enforce;
  if (oldSafe !== newSafe) {
    changes.push({
      icon: newSafe ? "🛡️" : "⚠️",
      text: newSafe ? t("kidRuleSafeOn") : t("kidRuleSafeOff"),
    });
  }

  const oldApps = appRuleMap(prev);
  const newApps = appRuleMap(next);
  const blockedNow = [];
  const unblockedNow = [];
  for (const [key, rule] of newApps) {
    const before = oldApps.get(key);
    if (rule.action === "block" && (!before || before.action !== "block")) {
      blockedNow.push(rule.value);
    }
    if (rule.action === "allow" && before?.action === "block") {
      unblockedNow.push(rule.value);
    }
  }
  if (blockedNow.length) {
    changes.push({
      icon: "🚫",
      text: t("kidRuleAppBlocked", { names: prettyNames(blockedNow, t) }),
    });
  }
  if (unblockedNow.length) {
    changes.push({
      icon: "✅",
      text: t("kidRuleAppUnblocked", { names: prettyNames(unblockedNow, t) }),
    });
  }

  return changes;
}

function summarizeCurrentPolicy(policy, t) {
  if (!policy || typeof policy !== "object") return [];
  const items = [];
  if (typeof policy.quota_weekday_min === "number") {
    items.push({ icon: "⏰", text: t("kidRuleQuotaWeekdayNew", { to: policy.quota_weekday_min }) });
  }
  if (typeof policy.quota_weekend_min === "number") {
    items.push({ icon: "🎉", text: t("kidRuleQuotaWeekendNew", { to: policy.quota_weekend_min }) });
  }

  const hours = allowedHours(policy.weekly_schedule);
  if (hours !== null) {
    items.push({
      icon: "📅",
      text: hours >= 168 ? t("kidRuleHoursFullWeek") : t("kidRuleHoursPartial", { hours }),
    });
  }

  const cats = (policy.domain_rules?.blocked_categories || []).map((c) => CATEGORY_LABELS[c] || c);
  items.push({
    icon: cats.length ? "🚫" : "✅",
    text: cats.length
      ? t("kidRuleCategoriesBlocked", { names: cats.join(", ") })
      : t("kidRuleCategoriesNone"),
  });

  const blockedDomains = (policy.domain_rules?.custom_blocked_domains || []).filter(Boolean);
  if (blockedDomains.length) {
    items.push({
      icon: "🔒",
      text: t("kidRuleDomainBlockedCurrent", { names: prettyNames(blockedDomains, t) }),
    });
  }

  const allowedDomains = (policy.domain_rules?.custom_allowed_domains || []).filter(Boolean);
  if (allowedDomains.length) {
    items.push({
      icon: "⭐",
      text: t("kidRuleDomainAllowedCurrent", { names: prettyNames(allowedDomains, t) }),
    });
  }

  const safeOn = policy.domain_rules?.safesearch_enforce !== false;
  items.push({
    icon: safeOn ? "🛡️" : "⚠️",
    text: safeOn ? t("kidRuleSafeOn") : t("kidRuleSafeOff"),
  });

  const appRules = policy.app_rules?.rules || [];
  if (policy.app_rules?.mode === "whitelist") {
    const allowedCount = appRules.filter((r) => r.action === "allow").length;
    items.push({ icon: "📱", text: t("kidRuleAppsWhitelistCurrent", { count: allowedCount }) });
  } else {
    const blockedApps = appRules.filter((r) => r.action === "block").map((r) => r.value);
    items.push({
      icon: blockedApps.length ? "🚫" : "📱",
      text: blockedApps.length
        ? t("kidRuleAppsBlockedCurrent", { names: prettyNames(blockedApps, t) })
        : t("kidRuleAppsNoneCurrent"),
    });
  }
  return items;
}

const KID_RULES_PAGE_SIZE = 10;

// Nhật ký thay đổi luật + luật hiện tại dành cho trẻ (minh bạch NT5).
export default function KidRulesCard({ childId }) {
  const { t } = useI18n();
  const [currentPolicy, setCurrentPolicy] = useState(null);
  const [entries, setEntries] = useState([]);
  const [historyPage, setHistoryPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");

  useEffect(() => {
    setHistoryPage(1);
  }, [childId]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      try {
        const [auditRes, policyRes] = await Promise.all([
          api.listAudit(childId || "", 500),
          childId ? api.getCurrentChildPolicy(childId) : Promise.resolve(null),
        ]);
        const items = (auditRes.items || [])
          .filter((log) => log.action === "update_policy")
          .map((log) => ({
            id: log.id,
            created_at: log.created_at,
            changes: buildChanges(log.old_value, log.new_value, t),
          }))
          .filter((entry) => entry.changes.length > 0);
        if (!cancelled) {
          setCurrentPolicy(policyRes);
          setEntries(items);
          setErr("");
        }
      } catch (e) {
        if (!cancelled) setErr(e.message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [childId, t]);

  const totalPages = Math.max(1, Math.ceil(entries.length / KID_RULES_PAGE_SIZE));
  const currentPage = Math.min(Math.max(1, historyPage), totalPages);
  const pagedEntries = entries.slice(
    (currentPage - 1) * KID_RULES_PAGE_SIZE,
    currentPage * KID_RULES_PAGE_SIZE
  );

  const currentItems = summarizeCurrentPolicy(currentPolicy?.content, t);
  const currentMeta = currentPolicy?.device_name
    ? t("kidCurrentRulesDevice", {
        device: currentPolicy.device_name,
        version: currentPolicy.version ?? 0,
      })
    : t("kidCurrentRulesDefault");

  return (
    <section className="card kid-rules" aria-labelledby="kid-rules-title">
      <div className="card-head">
        <h3 id="kid-rules-title">📜 {t("kidRulesTitle")}</h3>
        <p className="muted-sm">{t("kidRulesSub")}</p>
      </div>

      {err && <div className="alert alert-error">{err}</div>}

      {!loading && currentItems.length > 0 && (
        <div className="kid-rule-item" style={{ marginBottom: 14 }}>
          <div className="kid-rule-top">
            <span className="kid-rule-actor">📌 {t("kidCurrentRulesHeading")}</span>
            <span className="muted-xs">{currentMeta}</span>
          </div>
          <ul className="kid-rule-changes">
            {currentItems.map((item, idx) => (
              <li key={idx}>
                <span aria-hidden="true">{item.icon}</span> {item.text}
              </li>
            ))}
          </ul>
        </div>
      )}

      {!loading && entries.length > 0 && (
        <div className="kid-rule-top" style={{ margin: "0 0 8px" }}>
          <p className="muted-xs" style={{ margin: 0, fontWeight: 600 }}>
            {t("kidCurrentRulesHistory")}
          </p>
          <span className="muted-xs">{t("itemsCount", { count: entries.length })}</span>
        </div>
      )}

      {!loading && entries.length === 0 && !err && (
        <p className="kid-rules-empty">{t("kidRulesEmpty")}</p>
      )}

      <ul className="kid-rules-list">
        {pagedEntries.map((entry) => (
          <li key={entry.id} className="kid-rule-item">
            <div className="kid-rule-top">
              <span className="kid-rule-actor">{t("kidRulesActor")}</span>
              <time dateTime={entry.created_at}>
                {new Date(entry.created_at).toLocaleString("vi-VN", {
                  day: "2-digit",
                  month: "2-digit",
                  year: "numeric",
                  hour: "2-digit",
                  minute: "2-digit",
                })}
              </time>
            </div>
            <ul className="kid-rule-changes">
              {entry.changes.map((change, idx) => (
                <li key={idx}>
                  <span aria-hidden="true">{change.icon}</span> {change.text}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>

      {totalPages > 1 && (
        <div className="pager-bar">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={currentPage <= 1}
            onClick={() => setHistoryPage((p) => Math.max(1, p - 1))}
          >
            {t("pagerPrev")}
          </button>
          <span className="muted-xs">
            {t("pagerPageOf", { page: currentPage, pages: totalPages })}
          </span>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={currentPage >= totalPages}
            onClick={() => setHistoryPage((p) => Math.min(totalPages, p + 1))}
          >
            {t("pagerNext")}
          </button>
        </div>
      )}
    </section>
  );
}
