export const theme = {
  fonts: {
    sans: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'Inter', 'Segoe UI', Roboto, sans-serif",
    display: "-apple-system, BlinkMacSystemFont, 'SF Pro Display', 'Inter', 'Segoe UI', Roboto, sans-serif",
  },
  spacing: { 0: 0, 1: 4, 2: 8, 3: 12, 4: 16, 5: 20, 6: 24, 8: 32, 10: 40, 12: 48 },
  radius: { sm: 8, md: 10, lg: 16, xl: 18, pill: 999 },
  motion: { fast: 140, base: 220, slow: 360 },
  easing: 'cubic-bezier(0.32, 0.72, 0, 1)',
} as const;

export type PageId =
  | 'dashboard'
  | 'datasets'
  | 'upload'
  | 'cleaning'
  | 'rules'
  | 'anomalies'
  | 'lineage'
  | 'comparison'
  | 'jobs'
  | 'distributed'
  | 'cluster'
  | 'analytics'
  | 'reports'
  | 'settings'
  | 'about'
  | 'mapreduce'
  | 'hadoop'
  | 'timeline'
  | 'commands';

export interface NavItem {
  id: PageId;
  label: string;
  icon: string;
  group: 'Overview' | 'Workspace' | 'System';
}

export const NAV_ITEMS: NavItem[] = [
  { id: 'dashboard', label: 'Dashboard', icon: 'gauge', group: 'Overview' },
  { id: 'analytics', label: 'Analytics', icon: 'chart', group: 'Overview' },
  { id: 'upload', label: 'Upload Data', icon: 'upload', group: 'Workspace' },
  { id: 'datasets', label: 'Datasets', icon: 'database', group: 'Workspace' },
  { id: 'cleaning', label: 'Data Cleaning', icon: 'wand', group: 'Workspace' },
  { id: 'rules', label: 'Quality Rules', icon: 'shield', group: 'Workspace' },
  { id: 'anomalies', label: 'Anomaly Detection', icon: 'activity', group: 'Workspace' },
  { id: 'lineage', label: 'Data Lineage', icon: 'git-branch', group: 'Workspace' },
  { id: 'comparison', label: 'Before & After', icon: 'git-compare', group: 'Workspace' },
  { id: 'jobs', label: 'Jobs', icon: 'layers', group: 'Workspace' },
  { id: 'distributed', label: 'Distributed Processing', icon: 'cpu', group: 'Workspace' },
  { id: 'reports', label: 'Reports', icon: 'file', group: 'Workspace' },
  { id: 'mapreduce', label: 'MapReduce', icon: 'trend-up', group: 'Workspace' },
  { id: 'hadoop', label: 'Hadoop', icon: 'server', group: 'System' },
  { id: 'cluster', label: 'Cluster Monitor', icon: 'activity', group: 'System' },
  { id: 'timeline', label: 'Activity', icon: 'clock', group: 'System' },
  { id: 'settings', label: 'Settings', icon: 'settings', group: 'System' },
  { id: 'about', label: 'About', icon: 'info', group: 'System' },
  { id: 'commands', label: 'Commands', icon: 'zap', group: 'System' },
];
