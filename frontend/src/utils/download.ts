import { api } from '../services/api';

/** Download a protected file with the current session, surfacing errors as a toast. */
export function downloadFile(url: string, fallbackName?: string): void {
  void api.download(url, fallbackName).catch((err) => {
    if (typeof window !== 'undefined') {
      window.dispatchEvent(
        new CustomEvent('railguard:toast', {
          detail: {
            message: err instanceof Error ? err.message : 'The download failed.',
            kind: 'error',
          },
        }),
      );
    }
  });
}
