import { useApp } from '../context/AppContext';
import { Icon, type IconName } from './Icons';

const iconFor: Record<string, IconName> = {
  success: 'check-circle',
  error: 'x-circle',
  warning: 'alert',
  info: 'info',
};

const colorFor: Record<string, string> = {
  success: 'var(--success)',
  error: 'var(--danger)',
  warning: 'var(--warning)',
  info: 'var(--info)',
};

export function Toasts() {
  const { toasts, dismissToast } = useApp();
  return (
    <div className="toast-stack" role="region" aria-label="Notifications">
      {toasts.map((t) => (
        <div key={t.id} className={`toast ${t.kind}`} role={t.kind === 'error' ? 'alert' : 'status'}>
          <span className="t-ico" style={{ color: colorFor[t.kind] }}>
            <Icon name={iconFor[t.kind]} size={20} />
          </span>
          <div className="t-body">{t.message}</div>
          <button type="button" className="t-close" onClick={() => dismissToast(t.id)} aria-label={`Dismiss notification: ${t.message}`}>
            <Icon name="close" size={15} />
          </button>
        </div>
      ))}
    </div>
  );
}
