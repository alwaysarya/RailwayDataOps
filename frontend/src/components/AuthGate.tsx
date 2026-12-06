import { useState, type FormEvent } from 'react';
import { useApp } from '../context/AppContext';
import { Icon } from './Icons';
import { Button } from './ui';

function Panel({ children }: { children: React.ReactNode }) {
  return (
    <div className="auth-shell">
      <div className="card pad auth-card">
        <div className="auth-brand">
          <span className="auth-mark">
            <Icon name="train" size={22} />
          </span>
          <div>
            <div className="auth-brand-name">RailGuard</div>
            <div className="auth-brand-sub">Railway Data Quality Platform</div>
          </div>
        </div>
        {children}
      </div>
    </div>
  );
}

function LoginForm() {
  const { login } = useApp();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      await login(email, password);
    } catch (err) {
      setError((err as Error)?.message || 'Sign in failed. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Panel>
      <div className="auth-heading">
        <h1>Sign in</h1>
        <p className="sub">Use your RailGuard account to continue.</p>
      </div>

      <form onSubmit={onSubmit} noValidate>
        <div className="field">
          <label htmlFor="auth-email">Email</label>
          <input
            id="auth-email"
            className="input"
            type="email"
            autoComplete="email"
            required
            autoFocus
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@organisation.com"
            disabled={submitting}
          />
        </div>
        <div className="field">
          <label htmlFor="auth-password">Password</label>
          <input
            id="auth-password"
            className="input"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
            disabled={submitting}
          />
        </div>

        {error && (
          <div className="callout danger" role="alert" style={{ marginBottom: 16 }}>
            <Icon name="alert" size={17} />
            <div>{error}</div>
          </div>
        )}

        <Button
          type="submit"
          variant="primary"
          block
          disabled={submitting || !email.trim() || !password}
        >
          {submitting ? 'Signing in…' : 'Sign in'}
        </Button>
      </form>

      <p className="auth-note">
        Accounts are provisioned by your RailGuard administrator. Access is limited
        to approved users.
      </p>
    </Panel>
  );
}

function StatusPanel({
  icon,
  title,
  children,
  actions,
}: {
  icon: 'lock' | 'shield' | 'alert' | 'refresh' | 'server';
  title: string;
  children?: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <Panel>
      <div className="auth-status">
        <span className="auth-status-icon">
          <Icon name={icon} size={24} />
        </span>
        <h1>{title}</h1>
        <div className="auth-status-body">{children}</div>
        {actions && <div className="auth-actions">{actions}</div>}
      </div>
    </Panel>
  );
}

export function AuthGate() {
  const { authState, authError, user, logout, retryAuth } = useApp();

  if (authState === 'signed-out') return <LoginForm />;

  if (authState === 'unconfigured') {
    return (
      <StatusPanel icon="server" title="Authentication not configured">
        <p>
          This deployment is missing its Supabase settings. The application stays
          locked until the identity provider is configured.
        </p>
        <p className="subtle text-sm">
          Set <code>VITE_SUPABASE_URL</code> and <code>VITE_SUPABASE_ANON_KEY</code>{' '}
          for the frontend, and the matching <code>SUPABASE_*</code> values for the
          backend, then rebuild or restart.
        </p>
      </StatusPanel>
    );
  }

  if (authState === 'denied') {
    return (
      <StatusPanel
        icon="shield"
        title="Access not authorised"
        actions={
          <Button variant="ghost" icon="logout" onClick={() => void logout()}>
            Sign out
          </Button>
        }
      >
        <p>
          {user?.email ? <strong>{user.email}</strong> : 'This account'} is signed in,
          but it is not on the RailGuard access list.
        </p>
        <p className="subtle text-sm">
          Ask an administrator to add your account before trying again.
        </p>
      </StatusPanel>
    );
  }

  if (authState === 'error') {
    return (
      <StatusPanel
        icon="alert"
        title="Could not verify access"
        actions={
          <>
            <Button variant="primary" icon="refresh" onClick={retryAuth}>
              Retry
            </Button>
            <Button variant="ghost" icon="logout" onClick={() => void logout()}>
              Sign out
            </Button>
          </>
        }
      >
        <p>{authError || 'The backend could not confirm your session.'}</p>
      </StatusPanel>
    );
  }

  return (
    <Panel>
      <div className="auth-loading" role="status" aria-live="polite">
        <span className="auth-spinner" />
        <div>
          <div className="auth-loading-title">
            {authState === 'checking' ? 'Verifying your access…' : 'Starting RailGuard…'}
          </div>
          <div className="subtle text-sm">Checking your secure session.</div>
        </div>
      </div>
    </Panel>
  );
}
