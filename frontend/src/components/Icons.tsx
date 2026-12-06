import type { CSSProperties, ReactElement } from 'react';

export type IconName =
  | 'gauge' | 'chart' | 'database' | 'upload' | 'wand' | 'layers' | 'file' | 'settings'
  | 'search' | 'bell' | 'sun' | 'moon' | 'menu' | 'chevron-right' | 'chevron-down' | 'close'
  | 'check' | 'check-circle' | 'alert' | 'info' | 'x-circle' | 'plus' | 'trash' | 'eye'
  | 'download' | 'play' | 'trend-up' | 'trend-down' | 'activity' | 'shield' | 'zap'
  | 'clock' | 'refresh' | 'panel-left' | 'filter' | 'arrow-right' | 'train'
  | 'mail' | 'lock' | 'logout' | 'server' | 'cpu' | 'cloud' | 'target' | 'git-branch' | 'git-compare'
  | 'command' | 'sparkles' | 'arrow-up-right' | 'external-link';

const paths: Record<IconName, ReactElement> = {
  gauge: <><path d="M12 14l4-4" /><path d="M3.34 19a10 10 0 1117.32 0" /><circle cx="12" cy="14" r="1.4" fill="currentColor" stroke="none" /></>,
  chart: <><path d="M3 3v18h18" /><path d="M7 15l3-4 3 3 5-7" /></>,
  database: <><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v6c0 1.66 3.58 3 8 3s8-1.34 8-3V5" /><path d="M4 11v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6" /></>,
  upload: <><path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4" /><path d="M17 8l-5-5-5 5" /><path d="M12 3v13" /></>,
  wand: <><path d="M15 4V2M15 16v-2M8 9h2M20 9h2M17.8 11.8L19 13M17.8 6.2L19 5M3 21l9-9M12.2 6.2L11 5" /></>,
  layers: <><path d="M12 2l9 5-9 5-9-5 9-5z" /><path d="M3 12l9 5 9-5" /><path d="M3 17l9 5 9-5" /></>,
  file: <><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z" /><path d="M14 2v6h6" /><path d="M8 13h8M8 17h5" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 11-2.83 2.83l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-4 0v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 11-2.83-2.83l.06-.06a1.65 1.65 0 00.33-1.82 1.65 1.65 0 00-1.51-1H3a2 2 0 010-4h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 112.83-2.83l.06.06a1.65 1.65 0 001.82.33H9a1.65 1.65 0 001-1.51V3a2 2 0 014 0v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 112.83 2.83l-.06.06a1.65 1.65 0 00-.33 1.82V9a1.65 1.65 0 001.51 1H21a2 2 0 010 4h-.09a1.65 1.65 0 00-1.51 1z" /></>,
  search: <><circle cx="11" cy="11" r="7" /><path d="M21 21l-4.3-4.3" /></>,
  bell: <><path d="M18 8A6 6 0 006 8c0 7-3 9-3 9h18s-3-2-3-9" /><path d="M13.7 21a2 2 0 01-3.4 0" /></>,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>,
  moon: <path d="M21 12.8A9 9 0 1111.2 3a7 7 0 009.8 9.8z" />,
  menu: <><path d="M3 6h18M3 12h18M3 18h18" /></>,
  'chevron-right': <path d="M9 18l6-6-6-6" />,
  'chevron-down': <path d="M6 9l6 6 6-6" />,
  close: <><path d="M18 6L6 18M6 6l12 12" /></>,
  check: <path d="M20 6L9 17l-5-5" />,
  'check-circle': <><circle cx="12" cy="12" r="9" /><path d="M8 12l3 3 5-6" /></>,
  alert: <><path d="M10.3 3.9L1.8 18a2 2 0 001.7 3h17a2 2 0 001.7-3L13.7 3.9a2 2 0 00-3.4 0z" /><path d="M12 9v4M12 17h.01" /></>,
  info: <><circle cx="12" cy="12" r="9" /><path d="M12 16v-4M12 8h.01" /></>,
  'x-circle': <><circle cx="12" cy="12" r="9" /><path d="M15 9l-6 6M9 9l6 6" /></>,
  plus: <path d="M12 5v14M5 12h14" />,
  trash: <><path d="M3 6h18M8 6V4a2 2 0 012-2h4a2 2 0 012 2v2M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6" /><path d="M10 11v6M14 11v6" /></>,
  eye: <><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z" /><circle cx="12" cy="12" r="3" /></>,
  download: <><path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4" /><path d="M7 10l5 5 5-5" /><path d="M12 15V3" /></>,
  play: <path d="M6 4l14 8-14 8V4z" />,
  'trend-up': <><path d="M22 7l-9 9-5-5-6 6" /><path d="M16 7h6v6" /></>,
  'trend-down': <><path d="M22 17l-9-9-5 5-6-6" /><path d="M16 17h6v-6" /></>,
  activity: <path d="M22 12h-4l-3 9L9 3l-3 9H2" />,
  shield: <><path d="M12 2l8 4v6c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V6l8-4z" /></>,
  zap: <path d="M13 2L3 14h7l-1 8 10-12h-7l1-8z" />,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  refresh: <><path d="M23 4v6h-6M1 20v-6h6" /><path d="M3.5 9a9 9 0 0114.9-3.4L23 10M1 14l4.6 4.4A9 9 0 0020.5 15" /></>,
  'panel-left': <><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M9 4v16" /></>,
  filter: <path d="M22 3H2l8 9.5V19l4 2v-8.5L22 3z" />,
  'arrow-right': <><path d="M5 12h14M13 6l6 6-6 6" /></>,
  train: <><rect x="5" y="3" width="14" height="13" rx="4" /><path d="M5 10h14" /><circle cx="8.5" cy="13.5" r="1" fill="currentColor" stroke="none" /><circle cx="15.5" cy="13.5" r="1" fill="currentColor" stroke="none" /><path d="M8 20l-2 2M16 20l2 2M7 16v4M17 16v4" /></>,
  mail: <><rect x="2" y="4" width="20" height="16" rx="2" /><path d="M2 6l10 7 10-7" /></>,
  lock: <><rect x="4" y="11" width="16" height="10" rx="2" /><path d="M8 11V7a4 4 0 018 0v4" /></>,
  logout: <><path d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4" /><path d="M16 17l5-5-5-5M21 12H9" /></>,
  server: <><rect x="2" y="3" width="20" height="8" rx="2" /><rect x="2" y="13" width="20" height="8" rx="2" /><path d="M6 7h.01M6 17h.01" /></>,
  cpu: <><rect x="6" y="6" width="12" height="12" rx="2" /><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3" /></>,
  cloud: <path d="M18 10a5 5 0 00-9.7-1.5A4 4 0 109 18h9a4 4 0 000-8z" />,
  target: <><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="5" /><circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none" /></>,
  'git-branch': <><circle cx="6" cy="6" r="2.5" /><circle cx="6" cy="18" r="2.5" /><circle cx="18" cy="8" r="2.5" /><path d="M6 8.5v7M18 10.5a6 6 0 01-6 6H8.5" /></>,
  'git-compare': <><circle cx="6" cy="6" r="2.5" /><circle cx="18" cy="18" r="2.5" /><path d="M8.5 6H15a3 3 0 013 3v6M15.5 18H9a3 3 0 01-3-3V9" /><path d="M11 4l2 2-2 2M13 20l-2-2 2-2" /></>,
  command: <path d="M9 3a3 3 0 103 3v12a3 3 0 11-3-3h12a3 3 0 11-3 3V6a3 3 0 103-3H9z" />,
  sparkles: <><path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3z" /><path d="M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15z" /></>,
  'arrow-up-right': <><path d="M7 17L17 7M9 7h8v8" /></>,
  'external-link': <><path d="M14 4h6v6M20 4l-9 9" /><path d="M19 14v5a2 2 0 01-2 2H5a2 2 0 01-2-2V7a2 2 0 012-2h5" /></>,
};

export function Icon({
  name,
  size = 20,
  stroke = 2,
  style,
  className,
}: {
  name: IconName;
  size?: number;
  stroke?: number;
  style?: CSSProperties;
  className?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={stroke}
      strokeLinecap="round"
      strokeLinejoin="round"
      style={style}
      className={className}
      aria-hidden="true"
    >
      {paths[name] ?? paths.activity}
    </svg>
  );
}
