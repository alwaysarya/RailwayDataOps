import { useEffect, useState } from 'react';
import { useApp } from '../context/AppContext';
import { api } from '../services/api';
import { NAV_ITEMS, type PageId } from '../styles/theme';
import { Icon } from './Icons';

const groups: Array<'Overview' | 'Workspace' | 'System'> = ['Overview', 'Workspace', 'System'];

export function Sidebar() {
  const { page, navigate, sidebarCollapsed, mobileNavOpen, setMobileNavOpen } = useApp();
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
      <aside className={`sidebar ${sidebarCollapsed ? 'collapsed' : ''} ${mobileNavOpen ? 'mobile-open' : ''}`}>
        <div className="brand">
          <span className="brand-mark">
            <Icon name="train" size={22} stroke={1.8} />
          </span>
          <div className="brand-text">
            <span className="brand-title">RailGuard</span>
            <span className="brand-sub">Data Quality</span>
          </div>
        </div>

        <div className="nav-scroll">
          {groups.map((group) => {
            const items = NAV_ITEMS.filter((n) => n.group === group);
            return (
              <div key={group}>
                <div className="nav-group-label">{group}</div>
                {items.map((item) => (
                  <div
                    key={item.id}
                    className={`nav-item ${page === item.id ? 'active' : ''}`}
                    onClick={() => go(item.id)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        go(item.id);
                      }
                    }}
                  >
                    <span className="nav-icon">
                      <Icon name={item.icon as any} size={20} />
                    </span>
                    <span className="nav-label">{item.label}</span>
                  </div>
                ))}
              </div>
            );
          })}
        </div>

        <div className="sidebar-footer">
          <div className="status-mini">
            <span
              className="dot"
              style={{ background: online === null ? 'var(--subtle)' : online ? 'var(--success)' : 'var(--danger)' }}
            />
            <span className="txt">
              {online === null ? 'Checking backend…' : online ? 'Backend connected' : 'Backend offline'}
            </span>
          </div>
        </div>
      </aside>
    </>
  );
}
