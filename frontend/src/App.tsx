import { AppProvider, useApp } from './context/AppContext';
import { GlobalStyles } from './styles/GlobalStyles';
import { Background } from './components/Background';
import { Sidebar } from './components/Sidebar';
import { Topbar } from './components/Topbar';
import { Toasts } from './components/Toasts';
import { Icon } from './components/Icons';
import { Button, Card, CardHead } from './components/ui';
import { NAV_ITEMS } from './styles/theme';
import { DashboardPage } from './pages/DashboardPage';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { DatasetsPage } from './pages/DatasetsPage';
import { UploadPage } from './pages/UploadPage';
import { CleaningPage } from './pages/CleaningPage';
import { RulesPage } from './pages/RulesPage';
import { AnomalyPage } from './pages/AnomalyPage';
import { LineagePage } from './pages/LineagePage';
import { ComparisonPage } from './pages/ComparisonPage';
import { DistributedPage } from './pages/DistributedPage';
import { ClusterPage } from './pages/ClusterPage';
import { JobsPage } from './pages/JobsPage';
import { ReportsPage } from './pages/ReportsPage';
import { SettingsPage } from './pages/SettingsPage';
import { AboutPage } from './pages/AboutPage';
import { CommandPalette } from './components/CommandPalette';
import { PageTransition } from './components/PageTransition';
import { useSmoothScroll } from './hooks/useSmoothScroll';
import { MapReduceVisualizer } from './components/MapReduceVisualizer';
import { HadoopClusterMonitor } from './components/HadoopClusterMonitor';
import { ActivityTimeline } from './components/ActivityTimeline';
import { AuthGate } from './components/AuthGate';

function CommandsPage() {
  const { navigate, setCommandPaletteOpen } = useApp();
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="zap" size={14} /> System
          </span>
          <h1>Command Palette</h1>
          <p className="sub">Jump anywhere in RailGuard from the keyboard — no mouse required.</p>
        </div>
        <Button variant="primary" icon="search" onClick={() => setCommandPaletteOpen(true)}>
          Open palette
        </Button>
      </div>

      <div className="grid grid-main">
        <Card>
          <CardHead icon="zap" title="Keyboard shortcuts" sub="Available everywhere in the app" />
          <div className="stack" style={{ gap: 14 }}>
            {[
              { keys: ['Ctrl / ⌘', 'K'], label: 'Open the command palette' },
              { keys: ['↑', '↓'], label: 'Move through results' },
              { keys: ['↵'], label: 'Run the highlighted command' },
              { keys: ['esc'], label: 'Close the palette or a dialog' },
            ].map((row) => (
              <div key={row.label} className="row between" style={{ gap: 16 }}>
                <span className="muted text-sm">{row.label}</span>
                <span className="row" style={{ gap: 6 }}>
                  {row.keys.map((k) => (
                    <kbd key={k} className="palette-kbd">{k}</kbd>
                  ))}
                </span>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHead icon="arrow-right" title="Quick navigation" sub="Every workspace, one click away" />
          <div className="stack" style={{ gap: 2 }}>
            {NAV_ITEMS.map((item) => (
              <button
                key={item.id}
                type="button"
                className="palette-item"
                style={{ padding: '8px 10px' }}
                onClick={() => navigate(item.id)}
              >
                <span className="palette-item-icon">
                  <Icon name={item.icon as never} size={16} />
                </span>
                <span className="palette-item-text">
                  <span className="palette-item-label">{item.label}</span>
                  <span className="palette-item-desc">{item.group}</span>
                </span>
                <Icon name="arrow-right" size={14} className="palette-item-arrow" style={{ opacity: 1 }} />
              </button>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}

const PAGES = {
  dashboard: DashboardPage,
  analytics: AnalyticsPage,
  datasets: DatasetsPage,
  upload: UploadPage,
  cleaning: CleaningPage,
  rules: RulesPage,
  anomalies: AnomalyPage,
  lineage: LineagePage,
  comparison: ComparisonPage,
  jobs: JobsPage,
  distributed: DistributedPage,
  cluster: ClusterPage,
  reports: ReportsPage,
  settings: SettingsPage,
  about: AboutPage,
  mapreduce: MapReduceVisualizer,
  hadoop: HadoopClusterMonitor,
  timeline: ActivityTimeline,
  commands: CommandsPage,
} as const;

function Shell() {
  const { page, sidebarCollapsed } = useApp();
  const Page = PAGES[page] ?? DashboardPage;
  useSmoothScroll();

  return (
    <>
      <div className="app-shell">
        <Sidebar />
        <div className={`main-area ${sidebarCollapsed ? 'collapsed' : ''}`}>
          <Topbar />
          <main className="content">
            <PageTransition pageKey={page}>
              <Page />
            </PageTransition>
          </main>
        </div>
      </div>
      <CommandPalette />
    </>
  );
}

function Frame() {
  const { authState } = useApp();
  return authState === 'ready' ? <Shell /> : <AuthGate />;
}

export function App() {
  return (
    <AppProvider>
      <GlobalStyles />
      <Background />
      <Frame />
      <Toasts />
    </AppProvider>
  );
}
