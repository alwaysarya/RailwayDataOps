import { useEffect, useRef, useState } from 'react';
import { useApp } from '../context/AppContext';
import { api } from '../services/api';
import { NAV_ITEMS, type PageId } from '../styles/theme';
import { Icon } from './Icons';

const groups: Array<'Overview' | 'Workspace' | 'System'> = ['Overview', 'Workspace', 'System'];

export function Sidebar() {
  const { page, navigate, sidebarCollapsed, toggleSidebar, mobileNavOpen, setMobileNavOpen } = useApp();
  const [online, setOnline] = useState<boolean | null>(null);
  const sidebarRef = useRef<HTMLElement>(null);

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

  useEffect(() => {
    if (!mobileNavOpen) return;
    const previous = document.activeElement as HTMLElement | null;
    const sidebar = sidebarRef.current;
    const selector = 'a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])';
    const focusFirst = () => sidebar?.querySelector<HTMLElement>(selector)?.focus();
    const frame = window.requestAnimationFrame(focusFirst);
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        setMobileNavOpen(false);
        return;
      }
      if (event.key !== 'Tab' || !sidebar) return;
      const focusable = Array.from(sidebar.querySelectorAll<HTMLElement>(selector)).filter(
        (node) => node.getClientRects().length > 0,
      );
      if (!focusable.length) {
        event.preventDefault();
      } else if (event.shiftKey && document.activeElement === focusable[0]) {
        event.preventDefault();
        focusable[focusable.length - 1].focus();
      } else if (!event.shiftKey && document.activeElement === focusable[focusable.length - 1]) {
        event.preventDefault();
        focusable[0].focus();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      window.cancelAnimationFrame(frame);
      document.removeEventListener('keydown', onKeyDown);
      if (previous?.isConnected) previous.focus();
    };
  }, [mobileNavOpen, setMobileNavOpen]);

  const go = (id: PageId) => {
    navigate(id);
    setMobileNavOpen(false);
  };

  return (
    <>
      {mobileNavOpen && (
        <button
          type="button"
          className="mobile-scrim"
          onClick={() => setMobileNavOpen(false)}
          aria-label="Close navigation"
        />
      )}
      <aside
        ref={sidebarRef}
        className={`sidebar ${sidebarCollapsed ? 'collapsed' : ''} ${mobileNavOpen ? 'mobile-open' : ''}`}
        role={mobileNavOpen ? 'dialog' : undefined}
        aria-modal={mobileNavOpen ? true : undefined}
        aria-label={mobileNavOpen ? 'Primary navigation menu' : 'Primary navigation'}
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
