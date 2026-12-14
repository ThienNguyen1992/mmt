import { useState } from "react";

// Bậc chia trục Y "đẹp" (phút) — chọn bậc nhỏ nhất cho tối đa 4 vạch lưới
const NICE_STEPS = [1, 2, 5, 10, 15, 20, 30, 60, 90, 120, 180, 240, 360, 480, 720];

function niceScale(maxValue) {
  const max = Math.max(0, Number(maxValue) || 0);
  if (max <= 0) return { top: 10, step: 5 };
  const step = NICE_STEPS.find((s) => max / s <= 4) || Math.ceil(max / 4 / 60) * 60;
  return { top: Math.ceil(max / step) * step, step };
}

function fmtMinutes(min, unit) {
  const v = Math.round((Number(min) || 0) * 10) / 10;
  return `${v} ${unit}`;
}

/**
 * Biểu đồ cột một chuỗi (thời lượng sử dụng) — thuần HTML/CSS, có tooltip khi hover/focus.
 *
 * data: [{ key, label, title, minutes }]  label = nhãn trục X, title = tiêu đề tooltip
 * highlightKey: cột được ghi giá trị trực tiếp (vd hôm nay)
 * labelEvery: chỉ hiện nhãn trục X mỗi N cột (biểu đồ 24 giờ)
 */
export default function UsageBarChart({
  data,
  unit,
  ariaLabel,
  highlightKey = null,
  labelEvery = 1,
  height = 160,
}) {
  const [hover, setHover] = useState(null);
  const maxMinutes = Math.max(0, ...data.map((d) => Number(d.minutes) || 0));
  const { top, step } = niceScale(maxMinutes);
  const grid = [];
  for (let v = 0; v <= top; v += step) grid.push(v);

  const hovered = hover != null ? data[hover] : null;
  const hoverLeftPct = hover != null ? ((hover + 0.5) / data.length) * 100 : 0;

  return (
    <div className="ubc">
      <div className="ubc-frame">
        <div className="ubc-yaxis" style={{ height }} aria-hidden="true">
          {grid.map((v) => (
            <span key={v} className="ubc-ytick" style={{ bottom: `${(v / top) * 100}%` }}>
              {v}
            </span>
          ))}
        </div>

        <div className="ubc-plot" style={{ height }} onMouseLeave={() => setHover(null)}>
          {grid.map((v) => (
            <div
              key={v}
              className={v === 0 ? "ubc-grid ubc-grid-base" : "ubc-grid"}
              style={{ bottom: `${(v / top) * 100}%` }}
              aria-hidden="true"
            />
          ))}

          <div className="ubc-cols" role="list" aria-label={ariaLabel}>
            {data.map((d, i) => {
              const minutes = Number(d.minutes) || 0;
              const pct = top > 0 ? (minutes / top) * 100 : 0;
              const isHi = highlightKey != null && d.key === highlightKey;
              return (
                <div
                  key={d.key}
                  role="listitem"
                  tabIndex={0}
                  className={`ubc-col${hover === i ? " is-hover" : ""}`}
                  aria-label={`${d.title}: ${fmtMinutes(minutes, unit)}`}
                  onMouseEnter={() => setHover(i)}
                  onFocus={() => setHover(i)}
                  onBlur={() => setHover(null)}
                >
                  {isHi && minutes > 0 && (
                    <span className="ubc-direct" style={{ bottom: `calc(${pct}% + 4px)` }}>
                      {Math.round(minutes)}
                    </span>
                  )}
                  <div
                    className={`ubc-bar${isHi ? " ubc-bar-hi" : ""}`}
                    style={{ height: minutes > 0 ? `max(${pct}%, 2px)` : 0 }}
                  />
                </div>
              );
            })}
          </div>

          {hovered && (
            <div
              className="ubc-tip"
              role="status"
              style={{
                left: `${hoverLeftPct}%`,
                transform: `translateX(${hoverLeftPct > 70 ? "-100%" : hoverLeftPct < 30 ? "0" : "-50%"})`,
              }}
            >
              <div className="ubc-tip-title">{hovered.title}</div>
              <div className="ubc-tip-value">{fmtMinutes(hovered.minutes, unit)}</div>
            </div>
          )}
        </div>
      </div>

      <div className="ubc-xaxis" aria-hidden="true">
        {data.map((d, i) => (
          <span key={d.key} className={isHiLabel(d.key, highlightKey)}>
            {i % labelEvery === 0 ? d.label : ""}
          </span>
        ))}
      </div>

      <table className="sr-only">
        <caption>{ariaLabel}</caption>
        <tbody>
          {data.map((d) => (
            <tr key={d.key}>
              <th scope="row">{d.title}</th>
              <td>{fmtMinutes(d.minutes, unit)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function isHiLabel(key, highlightKey) {
  return highlightKey != null && key === highlightKey ? "ubc-xlabel is-hi" : "ubc-xlabel";
}
