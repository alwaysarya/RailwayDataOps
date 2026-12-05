/** Small formatting helpers shared across pages. */

export function shortId(id?: string | null, length = 8): string {
  if (!id) return '—';
  return id.slice(0, length);
}

export function formatDate(iso?: string | null): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

export function formatDateTime(iso?: string | null): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

export function timeAgo(iso?: string | null): string {
  if (!iso) return '—';
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return '—';
  const seconds = Math.max(0, Math.floor((Date.now() - then) / 1000));
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  return `${Math.floor(seconds / 86400)}d ago`;
}

/**
 * Datasets frequently share a name (for example several "test" uploads), so a
 * bare name is ambiguous in selectors. This label adds a short id and upload
 * date to keep every option distinct.
 */
export function datasetLabel(dataset: {
  id: string;
  name?: string | null;
  created_at?: string | null;
}): string {
  const name = dataset.name?.trim() || 'Untitled dataset';
  const id = shortId(dataset.id, 6);
  const date = dataset.created_at ? formatDate(dataset.created_at) : '';
  return date ? `${name} · ${id} · ${date}` : `${name} · ${id}`;
}
