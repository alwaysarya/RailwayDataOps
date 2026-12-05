import { useState } from 'react';
import { useApp } from '../context/AppContext';
import { NAV_ITEMS } from '../styles/theme';
import { Icon } from './Icons';

export function Topbar() {
  const {
    page,
    theme,
    toggleTheme,
    toggleSidebar,
    setMobileNavOpen,
    user,
    navigate,
    setSearchQuery,
    commandPaletteOpen,
    setCommandPaletteOpen,
  } = useApp();
  const current = NAV_ITEMS.find((n) => n.id === page);
  const [search, setSearch] = useState('');

  const initials = (user?.name || 'A')
    .split(' ')
    .map((s) => s[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  return (
    <header className="topbar">
      <button className="icon-btn hide-mobile" onClick={toggleSidebar} aria-label="Toggle sidebar">
        <Icon name="panel-left" size={19} />
      </button>
      <button className="icon-btn only-mobile" onClick={() => setMobileNavOpen(true)} aria-label="Open menu">
        <Icon name="menu" size={19} />
      </button>

      <div className="topbar-left">
        <div>
          <div className="topbar-title">{current?.label ?? 'Dashboard'}</div>
          <div className="topbar-crumb">
            RailGuard <span className="subtle">/</span> <b>{current?.label ?? 'Dashboard'}</b>
          </div>
        </div>
      </div>

      <div className="topbar-right">
        <div className="searchbox hide-mobile">
          <Icon name="search" size={17} />
          <input
            placeholder="Search datasets, jobs…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                setSearchQuery(search.trim());
                navigate('datasets');
              }
            }}
          />
        </div>

        <button className="icon-btn" onClick={toggleTheme} aria-label="Toggle theme">
          <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={19} />
        </button>

        <div className="avatar" title={user?.email ?? 'Signed in'}>
          {initials}
        </div>

        <button
          className="icon-btn"
          onClick={() => setCommandPaletteOpen(!commandPaletteOpen)}
          aria-label="Open command palette"
          title="Command palette (Ctrl+K)"
        >
          <Icon name="search" size={19} />
        </button>
      </div>
    </header>
  );
}
