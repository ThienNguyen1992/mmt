const base = {
  width: 18,
  height: 18,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.7,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": "true",
};

export function IconShield(props) {
  return (
    <svg {...base} {...props}>
      <path d="M12 3l7 3v6c0 4.2-2.9 7.6-7 9-4.1-1.4-7-4.8-7-9V6l7-3z" />
      <path d="M9.2 12.2l1.9 1.9 3.7-3.7" />
    </svg>
  );
}

export function IconGrid(props) {
  return (
    <svg {...base} {...props}>
      <rect x="3.5" y="3.5" width="7" height="7" rx="2" />
      <rect x="13.5" y="3.5" width="7" height="7" rx="2" />
      <rect x="3.5" y="13.5" width="7" height="7" rx="2" />
      <rect x="13.5" y="13.5" width="7" height="7" rx="2" />
    </svg>
  );
}

export function IconInbox(props) {
  return (
    <svg {...base} {...props}>
      <path d="M3.5 13.5l2.3-7.2A2 2 0 017.7 5h8.6a2 2 0 011.9 1.3l2.3 7.2" />
      <path d="M3.5 13.5h4.2l1.2 2h6.2l1.2-2h4.2v3.8a2 2 0 01-2 2H5.5a2 2 0 01-2-2v-3.8z" />
    </svg>
  );
}

export function IconActivity(props) {
  return (
    <svg {...base} {...props}>
      <path d="M3.5 12.5h3.2l2.4-6 3 12 2.6-7.4 1.8 3.4h4" />
    </svg>
  );
}

export function IconUsers(props) {
  return (
    <svg {...base} {...props}>
      <circle cx="9" cy="8.5" r="3.2" />
      <path d="M3.6 19.4a5.4 5.4 0 0110.8 0" />
      <path d="M16 5.6a3 3 0 010 5.8M17.4 14.4a5 5 0 013 4.6" />
    </svg>
  );
}

export function IconMonitor(props) {
  return (
    <svg {...base} {...props}>
      <rect x="3" y="4.5" width="18" height="11.5" rx="2.2" />
      <path d="M9 20h6M12 16v4" />
    </svg>
  );
}

export function IconWifi(props) {
  return (
    <svg {...base} {...props}>
      <path d="M4.2 9.4a11 11 0 0115.6 0" />
      <path d="M7.4 12.8a6.6 6.6 0 019.2 0" />
      <path d="M10.6 16.2a2.4 2.4 0 012.8 0" />
      <circle cx="12" cy="19" r="0.9" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function IconClock(props) {
  return (
    <svg {...base} {...props}>
      <circle cx="12" cy="12" r="8.4" />
      <path d="M12 7.8V12l3 1.9" />
    </svg>
  );
}

export function IconMenu(props) {
  return (
    <svg {...base} {...props}>
      <path d="M4 6.5h16M4 12h16M4 17.5h16" />
    </svg>
  );
}

export function IconLogout(props) {
  return (
    <svg {...base} {...props}>
      <path d="M14.5 4.8h3.2a1.8 1.8 0 011.8 1.8v10.8a1.8 1.8 0 01-1.8 1.8h-3.2" />
      <path d="M10 8.4L6.4 12l3.6 3.6M6.6 12h8.2" />
    </svg>
  );
}

export function IconChevronLeft(props) {
  return (
    <svg {...base} {...props}>
      <path d="M14 6l-6 6 6 6" />
    </svg>
  );
}
