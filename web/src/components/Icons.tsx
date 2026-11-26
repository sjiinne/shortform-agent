export function StageIcon({ status }: { status: string }) {
  const common = { width: 16, height: 16, viewBox: "0 0 16 16", "aria-hidden": true } as const;
  switch (status) {
    case "done":
      return (
        <svg {...common} className="ic ic-done">
          <circle cx="8" cy="8" r="7" fill="currentColor" />
          <path d="M4.8 8.2l2.1 2.1 4.3-4.5" stroke="var(--on-accent)" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      );
    case "running":
      return (
        <svg {...common} className="ic ic-run spin">
          <circle cx="8" cy="8" r="6" stroke="currentColor" strokeOpacity=".25" strokeWidth="2" fill="none" />
          <path d="M14 8a6 6 0 00-6-6" stroke="currentColor" strokeWidth="2" fill="none" strokeLinecap="round" />
        </svg>
      );
    case "waiting":
      return (
        <svg {...common} className="ic ic-wait">
          <circle cx="8" cy="8" r="7" fill="currentColor" />
          <path d="M8 4.5V8l2.2 1.5" stroke="var(--on-accent)" strokeWidth="1.6" fill="none" strokeLinecap="round" />
        </svg>
      );
    case "failed":
      return (
        <svg {...common} className="ic ic-bad">
          <circle cx="8" cy="8" r="7" fill="currentColor" />
          <path d="M5.5 5.5l5 5M10.5 5.5l-5 5" stroke="var(--on-accent)" strokeWidth="1.7" strokeLinecap="round" />
        </svg>
      );
    case "paused":
    case "cancelled":
      return (
        <svg {...common} className="ic ic-idle">
          <circle cx="8" cy="8" r="6.3" stroke="currentColor" strokeWidth="1.4" fill="none" />
          <path d="M6.5 5.5v5M9.5 5.5v5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
        </svg>
      );
    default:
      return (
        <svg {...common} className="ic ic-idle">
          <circle cx="8" cy="8" r="6.3" stroke="currentColor" strokeWidth="1.4" fill="none" strokeDasharray="2.2 2.2" />
        </svg>
      );
  }
}

const NAV_PATHS: Record<string, string> = {
  overview: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  chat: "M4 5h16v10H8l-4 4zM8 9h8M8 12h5",
  jobs: "M3 12h4l3-8 4 16 3-8h4",
  plus: "M12 5v14M5 12h14",
  search: "M11 4a7 7 0 100 14 7 7 0 000-14zM20 20l-4-4",
  send: "M5 12l14-7-5 14-3-6zM11 13l8-8",
  clip: "M21 12.5l-8.6 8.6a5.5 5.5 0 01-7.8-7.8l9.2-9.2a3.7 3.7 0 015.2 5.2l-9.2 9.2a1.8 1.8 0 01-2.6-2.6l8.5-8.5",
  back: "M15 5l-7 7 7 7",
  panel: "M4 4h16v16H4zM15 4v16",
  logout: "M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10",
  file: "M6 3h8l4 4v14H6zM14 3v4h4",
};

export function Icon({ name, size = 16 }: { name: keyof typeof NAV_PATHS | string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="icon">
      <path d={NAV_PATHS[name]} />
    </svg>
  );
}
