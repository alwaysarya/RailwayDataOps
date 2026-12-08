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
import { api } from '../services/api';
import type { User as SupabaseUser } from '@supabase/supabase-js';
import {
  displayName,
  isAuthDisabled,
  isSupabaseConfigured,
  supabase,
} from '../lib/supabase';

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
  role: 'user' | 'admin';
}

/**
 * Authentication lifecycle for the protected application shell.
 *
 * - signed-out: no Supabase session
 * - checking: session exists; the backend allow-list is being verified
 * - ready: token verified and the account is authorised
 * - denied: valid Supabase account, but not on the server-side allow-list
 */
export type AuthState =
  | 'loading'
  | 'signed-out'
  | 'checking'
  | 'ready'
  | 'denied'
  | 'error'
  | 'unconfigured';

interface AppContextValue {
  page: PageId;
  navigate: (page: PageId) => void;
  theme: 'dark' | 'light';
  toggleTheme: () => void;
  toasts: Toast[];
  toast: (message: string, kind?: ToastKind) => void;
  dismissToast: (id: number) => void;
  user: User | null;
  authState: AuthState;
  authError: string | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  retryAuth: () => void;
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

function mapUser(source: SupabaseUser | null | undefined): User | null {
  if (!source) return null;
  return {
    id: source.id,
    name: displayName(source),
    email: source.email || '',
    role: 'user',
  };
}

/** Synthetic identity used only when `VITE_AUTH_DISABLED=true`. */
const LOCAL_DEV_USER: User = {
  id: 'local-dev',
  name: 'Local Developer',
  email: 'local@railguard.dev',
  role: 'admin',
};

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
  const [user, setUser] = useState<User | null>(() => (isAuthDisabled ? LOCAL_DEV_USER : null));
  const [authState, setAuthState] = useState<AuthState>(() =>
    isAuthDisabled ? 'ready' : isSupabaseConfigured ? 'loading' : 'unconfigured',
  );
  const [authError, setAuthError] = useState<string | null>(null);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);
  const toastId = useRef(0);
  const currentUser = useRef<User | null>(null);

  useEffect(() => {
    currentUser.current = user;
  }, [user]);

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

  const verifyAccess = useCallback(async (nextUser: User | null) => {
    if (!nextUser) {
      setAuthState('signed-out');
      return;
    }
    setAuthState('checking');
    setAuthError(null);
    try {
      const me = await api.me();
      setUser({ ...nextUser, email: me.email || nextUser.email, role: me.role });
      setAuthState('ready');
    } catch (err) {
      const status = (err as { status?: number })?.status ?? 0;
      if (status === 403) {
        setAuthState('denied');
        return;
      }
      if (status === 401) {
        setAuthState('signed-out');
        await supabase?.auth.signOut();
        return;
      }
      setAuthError((err as Error)?.message || 'Could not verify your session.');
      setAuthState('error');
    }
  }, []);

  useEffect(() => {
    // In local no-auth mode there is no real session to restore. Restoring one
    // would overwrite the synthetic identity and flip the app to signed-out.
    if (isAuthDisabled || !supabase) return;
    let alive = true;

    supabase.auth.getSession().then(({ data }) => {
      if (!alive) return;
      const next = mapUser(data.session?.user);
      setUser(next);
      void verifyAccess(next);
    });

    const { data: subscription } = supabase.auth.onAuthStateChange((event, session) => {
      if (!alive || event === 'INITIAL_SESSION') return;
      const next = mapUser(session?.user);
      setUser(next);
      void verifyAccess(next);
    });

    return () => {
      alive = false;
      subscription.subscription.unsubscribe();
    };
  }, [verifyAccess]);

  const login = useCallback(async (email: string, password: string) => {
    if (!supabase) {
      throw new Error('Supabase is not configured. Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY.');
    }
    setAuthError(null);
    const { error } = await supabase.auth.signInWithPassword({
      email: email.trim(),
      password,
    });
    if (error) throw new Error(error.message);
  }, []);

  const logout = useCallback(async () => {
    if (isAuthDisabled) {
      // No real session exists in local no-auth mode; signing out would only
      // dead-end on a login form that cannot reach an identity provider.
      return;
    }
    try {
      await supabase?.auth.signOut();
    } finally {
      setUser(null);
      setAuthState('signed-out');
      setAuthError(null);
    }
  }, []);

  const retryAuth = useCallback(() => {
    void verifyAccess(currentUser.current);
  }, [verifyAccess]);

  // A 401 from any API call means the token is no longer usable. In local
  // no-auth mode there is no token to clear; never leave the synthetic admin
  // shell looking signed-in when the backend really rejected the request.
  useEffect(() => {
    const onUnauthorized = () => {
      if (isAuthDisabled) {
        setAuthError(
          'Local no-auth mode is enabled in this frontend, but the backend rejected the request (401). '
          + 'Set AUTH_REQUIRED=false in the backend .env and restart it, or set VITE_AUTH_DISABLED=false.',
        );
        setAuthState('error');
        return;
      }
      void logout();
    };
    const onToast = (event: Event) => {
      const detail = (event as CustomEvent<{ message?: string; kind?: ToastKind }>).detail;
      if (detail?.message) toast(detail.message, detail.kind || 'error');
    };
    window.addEventListener('railguard:unauthorized', onUnauthorized);
    window.addEventListener('railguard:toast', onToast as EventListener);
    return () => {
      window.removeEventListener('railguard:unauthorized', onUnauthorized);
      window.removeEventListener('railguard:toast', onToast as EventListener);
    };
  }, [logout, toast]);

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
      authState,
      authError,
      login,
      logout,
      retryAuth,
      sidebarCollapsed,
      toggleSidebar,
      mobileNavOpen,
      setMobileNavOpen,
      searchQuery,
      setSearchQuery,
      commandPaletteOpen,
      setCommandPaletteOpen,
    }),
    [page, navigate, theme, toggleTheme, toasts, toast, dismissToast, user, authState, authError, login, logout, retryAuth, sidebarCollapsed, toggleSidebar, mobileNavOpen, setMobileNavOpen, searchQuery, setSearchQuery, commandPaletteOpen, setCommandPaletteOpen],
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used within AppProvider');
  return ctx;
}
