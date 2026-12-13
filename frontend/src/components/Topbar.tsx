import { useState } from 'react';
import { useApp } from '../context/AppContext';
import { NAV_ITEMS } from '../styles/theme';
import { Icon } from './Icons';
import { Kbd } from './ui';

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
    logout,
  } = useApp();
  const current = NAV_ITEMS.find((n) => n.id === page);
  const [search, setSearch] = useState('');

  const initials = (user?.name || 'A')
    .split(' ')
    .map((s) => s[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  const submitSearch = () => {
    setSearchQuery(search.trim());
    navigate('datasets');
  };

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
          <Icon name="search" size={16} />
          <input
            placeholder="Search datasets…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') submitSearch();
            }}
            aria-label="Search datasets"
          />
        </div>

        <button
          type="button"
          className="palette-trigger hide-mobile"
          onClick={() => setCommandPaletteOpen(!commandPaletteOpen)}
          aria-label="Open command palette"
          title="Command palette (Ctrl+K or ⌘K)"
        >
          <Icon name="command" size={15} />
          <span>Commands</span>
          <Kbd>Ctrl / ⌘ K</Kbd>
        </button>

        <button
          className="icon-btn"
          onClick={toggleTheme}
          aria-label={theme === 'dark' ? 'Switch to light appearance' : 'Switch to dark appearance'}
          title={theme === 'dark' ? 'Switch to light appearance' : 'Switch to dark appearance'}
        >
          <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={19} />
        </button>

        <div className="avatar" title={user?.email ?? 'Signed in'} aria-hidden="true">
          {initials}
        </div>

        <button
          className="icon-btn"
          onClick={() => void logout()}
          aria-label="Sign out"
          title={`Sign out${user?.email ? ` (${user.email})` : ''}`}
        >
          <Icon name="logout" size={18} />
        </button>

        <button
          className="icon-btn only-mobile"
          onClick={() => setCommandPaletteOpen(!commandPaletteOpen)}
          aria-label="Open command palette"
        >
          <Icon name="search" size={19} />
        </button>
      </div>
    </header>
  );
}
