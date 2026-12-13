import { useEffect, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from 'react';
import { api } from '../services/api';
import { Icon, type IconName } from '../components/Icons';
import { useApp } from '../context/AppContext';
import { NAV_ITEMS } from '../styles/theme';
import { datasetLabel } from '../utils/format';
import { downloadFile } from '../utils/download';

type Category = 'navigation' | 'dataset' | 'job' | 'report' | 'system';

type Command = {
  id: string;
  label: string;
  description?: string;
  icon: IconName;
  category: Category;
  run: () => void;
};

const CATEGORY_LABEL: Record<Category, string> = {
  navigation: 'Navigate',
  dataset: 'Datasets',
  job: 'Jobs',
  report: 'Reports',
  system: 'Actions',
};

function triggerDownload(url: string) {
  downloadFile(url);
}

export function CommandPalette() {
  const {
    commandPaletteOpen: open,
    setCommandPaletteOpen: setOpen,
    navigate,
    setSearchQuery,
    theme,
    toggleTheme,
    toast,
  } = useApp();
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const [commands, setCommands] = useState<Command[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);
  const previousFocus = useRef<HTMLElement | null>(null);
  const wasOpen = useRef(false);

  const close = () => {
    setOpen(false);
    setQuery('');
    setActive(0);
  };

  /* Navigation + system actions are always available. */
  const baseCommands = useMemo<Command[]>(() => {
    const nav: Command[] = NAV_ITEMS.map((item) => ({
      id: `nav-${item.id}`,
      label: `Go to ${item.label}`,
      description: item.group,
      icon: item.icon as IconName,
      category: 'navigation',
      run: () => navigate(item.id),
    }));
    const actions: Command[] = [
      {
        id: 'action-upload',
        label: 'Upload a dataset',
        description: 'Import a new CSV file',
        icon: 'upload',
        category: 'system',
        run: () => navigate('upload'),
      },
      {
        id: 'action-clean',
        label: 'Start a cleaning job',
        description: 'Open the cleaning workspace',
        icon: 'wand',
        category: 'system',
        run: () => navigate('cleaning'),
      },
      {
        id: 'action-theme',
        label: `Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`,
        description: 'Change the interface theme',
        icon: theme === 'dark' ? 'sun' : 'moon',
        category: 'system',
        run: toggleTheme,
      },
    ];
    return [...actions, ...nav];
  }, [navigate, theme, toggleTheme]);

  /* Datasets, active jobs and reports are loaded when the palette opens. */
  useEffect(() => {
    if (!open) return;
    let alive = true;
    (async () => {
      const [datasets, jobs, reports] = await Promise.allSettled([
        api.listDatasets(),
        api.listJobs(),
        api.listReports(),
      ]);

      const items: Command[] = [];
      if (datasets.status === 'fulfilled') {
        datasets.value.slice(0, 8).forEach((d) => {
          items.push({
            id: `ds-${d.id}`,
            label: `Open "${d.name}"`,
            description: datasetLabel(d),
            icon: 'database',
            category: 'dataset',
            run: () => {
              setSearchQuery(d.id);
              navigate('datasets');
            },
          });
        });
      }

      if (jobs.status === 'fulfilled') {
        jobs.value
          .filter((j) => j.status === 'running' || j.status === 'queued')
          .slice(0, 6)
          .forEach((j) => {
            items.push({
              id: `job-${j.id}`,
              label: `Cancel job ${j.id.slice(0, 8)}`,
              description: `${j.status} · ${j.execution_mode ?? j.mode} mode`,
              icon: 'x-circle',
              category: 'job',
              run: async () => {
                try {
                  await api.cancelJob(j.id);
                  toast('Cancellation requested', 'success');
                } catch (err) {
                  toast((err as Error).message, 'error');
                }
              },
            });
          });
        if (jobs.value.length > 0) {
          items.push({
            id: 'job-open-all',
            label: 'Open processing center',
            description: `${jobs.value.length} job${jobs.value.length === 1 ? '' : 's'} recorded`,
            icon: 'layers',
            category: 'job',
            run: () => navigate('jobs'),
          });
        }
      }

      if (reports.status === 'fulfilled') {
        reports.value.slice(0, 6).forEach((r) => {
          items.push({
            id: `report-${r.id}`,
            label: `Download ${r.report_type} report`,
            description: `${r.format.toUpperCase()} · ${new Date(r.created_at).toLocaleDateString()}`,
            icon: 'download',
            category: 'report',
            run: () => triggerDownload(api.reportDownloadUrl(r.id)),
          });
        });
      }

      if (alive) setCommands(items);
    })();
    return () => {
      alive = false;
    };
  }, [open, navigate, setSearchQuery, toast]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setOpen(!open);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, setOpen]);

  useEffect(() => {
    if (open) {
      if (!wasOpen.current) previousFocus.current = document.activeElement as HTMLElement | null;
      wasOpen.current = true;
      const t = window.setTimeout(() => inputRef.current?.focus(), 30);
      return () => window.clearTimeout(t);
    }
    if (wasOpen.current) {
      wasOpen.current = false;
      const target = previousFocus.current;
      previousFocus.current = null;
      if (target?.isConnected && target !== document.body) target.focus();
    }
  }, [open]);

  const all = useMemo(() => [...baseCommands, ...commands], [baseCommands, commands]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return all;
    return all.filter(
      (c) =>
        c.label.toLowerCase().includes(q) ||
        (c.description ?? '').toLowerCase().includes(q) ||
        CATEGORY_LABEL[c.category].toLowerCase().includes(q),
    );
  }, [all, query]);

  useEffect(() => {
    setActive(0);
  }, [query]);

  useEffect(() => {
    if (active > filtered.length - 1) setActive(Math.max(0, filtered.length - 1));
  }, [filtered.length, active]);

  if (!open) return null;

  const runCommand = (command?: Command) => {
    if (!command) return;
    close();
    command.run();
  };

  const onKeyDown = (e: ReactKeyboardEvent<HTMLElement>) => {
    if (e.key === 'Tab') {
      const dialog = e.currentTarget.querySelector<HTMLElement>('.palette');
      const focusable = dialog
        ? Array.from(dialog.querySelectorAll<HTMLElement>('input:not([disabled]), button:not([disabled]), [tabindex]:not([tabindex="-1"])'))
            .filter((node) => node.offsetParent !== null)
        : [];
      if (focusable.length === 0) {
        e.preventDefault();
      } else if (e.shiftKey && document.activeElement === focusable[0]) {
        e.preventDefault();
        focusable[focusable.length - 1].focus();
      } else if (!e.shiftKey && document.activeElement === focusable[focusable.length - 1]) {
        e.preventDefault();
        focusable[0].focus();
      }
      return;
    }
    if (e.key === 'Escape') {
      e.preventDefault();
      close();
      return;
    }
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActive((i) => (filtered.length ? (i + 1) % filtered.length : 0));
      return;
    }
    if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((i) => (filtered.length ? (i - 1 + filtered.length) % filtered.length : 0));
      return;
    }
    if (e.key === 'Enter') {
      e.preventDefault();
      runCommand(filtered[active]);
    }
  };

  /* Keep category headings in order while filtering. */
  const groups: Array<{ category: Category; items: Command[] }> = [];
  filtered.forEach((command) => {
    const group = groups.find((g) => g.category === command.category);
    if (group) group.items.push(command);
    else groups.push({ category: command.category, items: [command] });
  });

  let flatIndex = -1;

  return (
    <div className="palette-overlay" onMouseDown={close} onKeyDown={onKeyDown} role="presentation">
      <div
        className="palette"
        role="dialog"
        aria-modal="true"
        aria-label="Command palette"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="palette-search">
          <Icon name="search" size={18} />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search commands, datasets, jobs…"
            aria-label="Search commands"
            role="combobox"
            aria-autocomplete="list"
            aria-expanded="true"
            aria-controls="command-palette-results"
            aria-activedescendant={filtered.length ? `command-palette-option-${active}` : undefined}
            autoComplete="off"
          />
          <kbd className="palette-kbd">esc</kbd>
        </div>

        <div id="command-palette-results" className="palette-results" role="listbox" aria-label="Commands" data-lenis-prevent>
          {filtered.length === 0 ? (
            <div className="palette-empty">
              <Icon name="search" size={22} />
              <p>No commands match “{query}”.</p>
            </div>
          ) : (
            groups.map((group) => (
              <div key={group.category} className="palette-group">
                <div className="palette-group-label">{CATEGORY_LABEL[group.category]}</div>
                {group.items.map((command) => {
                  flatIndex += 1;
                  const index = flatIndex;
                  const selected = index === active;
                  return (
                    <button
                      key={command.id}
                      type="button"
                      id={`command-palette-option-${index}`}
                      role="option"
                      aria-selected={selected}
                      className={`palette-item ${selected ? 'selected' : ''}`}
                      onMouseEnter={() => setActive(index)}
                      onClick={() => runCommand(command)}
                    >
                      <span className="palette-item-icon">
                        <Icon name={command.icon} size={17} />
                      </span>
                      <span className="palette-item-text">
                        <span className="palette-item-label">{command.label}</span>
                        {command.description && (
                          <span className="palette-item-desc">{command.description}</span>
                        )}
                      </span>
                      <Icon name="arrow-right" size={15} className="palette-item-arrow" />
                    </button>
                  );
                })}
              </div>
            ))
          )}
        </div>

        <div className="palette-footer">
          <span>
            <kbd>↑</kbd> <kbd>↓</kbd> to navigate
          </span>
          <span>
            <kbd>↵</kbd> to select
          </span>
          <span>
            <kbd>esc</kbd> to close
          </span>
        </div>
      </div>
    </div>
  );
}
