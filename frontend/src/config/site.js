// Centralized public landing configuration.
// Update APP_URL (or set VITE_APP_URL) and CONTACT_EMAIL (or set VITE_CONTACT_EMAIL)
// once your custom domain is live.

export const APP_URL = (import.meta.env.VITE_APP_URL || '').trim().replace(/\/$/, '');

export const CONTACT_EMAIL =
  (import.meta.env.VITE_CONTACT_EMAIL || '').trim() || 'hello@pulsewatch.io';

export function isExternalAppUrl() {
  return Boolean(APP_URL && /^https?:\/\//i.test(APP_URL));
}

export function getAppHref(path = '/dashboard') {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  if (APP_URL) {
    return `${APP_URL}${normalizedPath}`;
  }
  return normalizedPath;
}
