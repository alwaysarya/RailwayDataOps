import { useEffect, useState } from 'react';
import { useApp } from '../context/AppContext';
import { api } from '../services/api';
import { NAV_ITEMS, type PageId } from '../styles/theme';
import { Icon } from './Icons';

const groups: Array<'Overview' | 'Workspace' | 'System'> = ['Overview', 'Workspace', 'System'];

export function Sidebar() {
  const { page, navigate, sidebarCollapsed, toggleSidebar, mobileNavOpen, setMobileNavOpen } = useApp();
  const [online, setOnline] = useState<boolean | null>(null);

  useEffect(() => {
    let alive = true;
    api
      .healthCheck()
      .then(() => alive && setOnline(true))
      .catch(() => alive && setOnline(false));
    return () => {
      alive = false;
    };
  }, []);

  const go = (id: PageId) => {
    navigate(id);
    setMobileNavOpen(false);
  };

  return (
    <>
      {mobileNavOpen && <div className="mobile-scrim" onClick={() => setMobileNavOpen(false)} />}
      <aside
        className={`sidebar ${sidebarCollapsed ? 'collapsed' : ''} ${mobileNavOpen ? 'mobile-open' : ''}`}
        aria-label="Primary navigation"
      >
        <button
          type="button"
          className="brand"
          onClick={() => go('dashboard')}
          style={{ background: 'none', border: 'none', borderBottom: '1px solid var(--border)', cursor: 'pointer', textAlign: 'left' }}
          aria-label="RailGuard home"
        >
          <span className="brand-mark" aria-hidden="true">
            <Icon name="train" size={21} stroke={1.8} />
          </span>
          <span className="brand-text">
            <span className="brand-title">RailGuard</span>
            <span className="brand-sub">Data Intelligence</span>
          </span>
        </button>

        <nav className="nav-scroll" data-lenis-prevent aria-label="Sections">
          {groups.map((group) => {
            const items = NAV_ITEMS.filter((n) => n.group === group);
            return (
              <div key={group} className="nav-group" role="group" aria-label={group}>
                <div className="nav-group-label">{group}</div>
                {items.map((item) => {
                  const active = page === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      className={`nav-item ${active ? 'active' : ''}`}
                      onClick={() => go(item.id)}
                      aria-current={active ? 'page' : undefined}
                      title={sidebarCollapsed ? item.label : undefined}
                    >
                      <span className="nav-icon">
                        <Icon name={item.icon as never} size={19} />
                      </span>
                      <span className="nav-label">{item.label}</span>
                    </button>
                  );
                })}
              </div>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div className="status-mini" title={online === null ? 'Checking backend' : online ? 'Backend connected' : 'Backend offline'}>
            <span
              className="dot"
              style={{ background: online === null ? 'var(--subtle)' : online ? 'var(--success)' : 'var(--danger)' }}
            />
            <span className="txt">
              {online === null ? 'Connecting…' : online ? 'All systems normal' : 'Backend offline'}
            </span>
          </div>
          <button
            type="button"
            className="icon-btn hide-mobile"
            onClick={toggleSidebar}
            aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            style={{ width: '100%', height: 30, marginTop: 4, justifyContent: 'flex-start', paddingInline: 10, gap: 8 }}
          >
            <Icon name={sidebarCollapsed ? 'chevron-right' : 'panel-left'} size={16} />
            <span className="nav-label text-xs" style={{ opacity: sidebarCollapsed ? 0 : 1 }}>
              Collapse
            </span>
          </button>
        </div>
      </aside>
    </>
  );
}
