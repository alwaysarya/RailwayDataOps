import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { NAV_ITEMS, type PageId } from '../styles/theme';
import { scrollToTop } from '../hooks/useSmoothScroll';

export type ToastKind = 'success' | 'error' | 'warning' | 'info';
export interface Toast {
  id: number;
  kind: ToastKind;
  message: string;
}

export interface User {
  id: string;
  name: string;
  email: string;
}

interface AppContextValue {
  page: PageId;
  navigate: (page: PageId) => void;
  theme: 'dark' | 'light';
  toggleTheme: () => void;
  toasts: Toast[];
  toast: (message: string, kind?: ToastKind) => void;
  dismissToast: (id: number) => void;
  user: User | null;
  login: (user: User) => void;
  logout: () => void;
  sidebarCollapsed: boolean;
  toggleSidebar: () => void;
  mobileNavOpen: boolean;
  setMobileNavOpen: (open: boolean) => void;
  searchQuery: string;
  setSearchQuery: (query: string) => void;
  commandPaletteOpen: boolean;
  setCommandPaletteOpen: (open: boolean) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

function readHash(): PageId {
  const raw = window.location.hash.replace(/^#\/?/, '').split('/')[0].trim();
  const found = NAV_ITEMS.find((n) => n.id === raw);
  return found ? found.id : 'dashboard';
}

function readUser(): User | null {
  try {
    const raw = localStorage.getItem('railguard_user');
    return raw ? (JSON.parse(raw) as User) : { id: 'admin', name: 'Admin', email: 'admin@railguard.io' };
  } catch {
    return { id: 'admin', name: 'Admin', email: 'admin@railguard.io' };
  }
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [page, setPage] = useState<PageId>(() => (typeof window === 'undefined' ? 'dashboard' : readHash()));
  const [theme, setTheme] = useState<'dark' | 'light'>(() => {
    try {
      return (localStorage.getItem('railguard_theme') as 'dark' | 'light') || 'light';
    } catch {
      return 'light';
    }
  });
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [user, setUser] = useState<User | null>(() => readUser());
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);
  const toastId = useRef(0);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    try {
      localStorage.setItem('railguard_theme', theme);
    } catch {
      /* ignore */
    }
  }, [theme]);

  useEffect(() => {
    const onHash = () => setPage(readHash());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const navigate = useCallback((next: PageId) => {
    setPage(next);
    setMobileNavOpen(false);
    if (typeof window !== 'undefined') {
      window.location.hash = `#/${next}`;
      scrollToTop(false);
    }
  }, []);

  const dismissToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const toast = useCallback(
    (message: string, kind: ToastKind = 'info') => {
      const id = ++toastId.current;
      setToasts((prev) => [...prev, { id, kind, message }]);
      window.setTimeout(() => dismissToast(id), 4200);
    },
    [dismissToast],
  );

  const toggleTheme = useCallback(() => setTheme((t) => (t === 'dark' ? 'light' : 'dark')), []);
  const toggleSidebar = useCallback(() => setSidebarCollapsed((c) => !c), []);

  const login = useCallback((u: User) => {
    setUser(u);
    try {
      localStorage.setItem('railguard_user', JSON.stringify(u));
    } catch {
      /* ignore */
    }
  }, []);

  const logout = useCallback(() => {
    setUser(null);
    try {
      localStorage.removeItem('railguard_user');
    } catch {
      /* ignore */
    }
  }, []);

  const value = useMemo<AppContextValue>(
    () => ({
      page,
      navigate,
      theme,
      toggleTheme,
      toasts,
      toast,
      dismissToast,
      user,
      login,
      logout,
      sidebarCollapsed,
      toggleSidebar,
      mobileNavOpen,
      setMobileNavOpen,
      searchQuery,
      setSearchQuery,
      commandPaletteOpen,
      setCommandPaletteOpen,
    }),
    [page, navigate, theme, toggleTheme, toasts, toast, dismissToast, user, login, logout, sidebarCollapsed, toggleSidebar, mobileNavOpen, setMobileNavOpen, searchQuery, setSearchQuery, commandPaletteOpen, setCommandPaletteOpen],
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used within AppProvider');
  return ctx;
}
