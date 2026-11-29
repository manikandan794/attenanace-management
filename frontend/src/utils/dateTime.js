/**
 * Centralized Date & Time Utility for RRASE Hostel Management System.
 * Standardizes all date and time display to Asia/Kolkata (Indian Standard Time, IST).
 * Format: "16 Sep 2026, 01:56 PM"
 */

export const IST_TIMEZONE = 'Asia/Kolkata';

/**
 * Safely parse a date/time string or Date object.
 * Normalizes naive UTC strings (e.g. from Python datetime.utcnow().isoformat())
 * so JavaScript does not mistakenly treat them as local browser time.
 */
export function parseUtcDate(value) {
  if (!value) return null;
  if (value instanceof Date) return isNaN(value.getTime()) ? null : value;
  
  let str = String(value).trim();
  if (!str) return null;

  // Pure date format like "YYYY-MM-DD"
  if (/^\d{4}-\d{2}-\d{2}$/.test(str)) {
    const [y, m, d] = str.split('-').map(Number);
    return new Date(y, m - 1, d);
  }

  // If time string is missing timezone offset ('Z' or '+05:30', '-04:00', etc.),
  // append 'Z' so it is parsed accurately as UTC.
  if (!str.endsWith('Z') && !/[+-]\d{2}(:\d{2})?$/.test(str)) {
    str += 'Z';
  }

  const date = new Date(str);
  return isNaN(date.getTime()) ? null : date;
}

/**
 * Formats date and time in Asia/Kolkata IST:
 * Example: "16 Sep 2026, 01:56 PM"
 */
export function formatDateTime(value, fallback = '-') {
  const d = parseUtcDate(value);
  if (!d) return fallback;

  try {
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone: IST_TIMEZONE,
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hour12: true,
    }).formatToParts(d);

    const map = Object.fromEntries(parts.map((p) => [p.type, p.value]));
    const day = map.day || '';
    const month = map.month || '';
    const year = map.year || '';
    const hour = map.hour || '';
    const minute = map.minute || '';
    const dayPeriod = (map.dayPeriod || '').toUpperCase();

    return `${day} ${month} ${year}, ${hour}:${minute} ${dayPeriod}`;
  } catch {
    return fallback;
  }
}

/**
 * Formats date only in Asia/Kolkata IST:
 * Example: "16 Sep 2026"
 */
export function formatDate(value, fallback = '-') {
  const d = parseUtcDate(value);
  if (!d) return fallback;

  try {
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone: IST_TIMEZONE,
      day: '2-digit',
      month: 'short',
      year: 'numeric',
    }).formatToParts(d);

    const map = Object.fromEntries(parts.map((p) => [p.type, p.value]));
    return `${map.day} ${map.month} ${map.year}`;
  } catch {
    return fallback;
  }
}

/**
 * Formats time only in Asia/Kolkata IST:
 * Example: "01:56 PM"
 */
export function formatTime(value, fallback = '-') {
  const d = parseUtcDate(value);
  if (!d) return fallback;

  try {
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone: IST_TIMEZONE,
      hour: '2-digit',
      minute: '2-digit',
      hour12: true,
    }).formatToParts(d);

    const map = Object.fromEntries(parts.map((p) => [p.type, p.value]));
    return `${map.hour}:${map.minute} ${(map.dayPeriod || '').toUpperCase()}`;
  } catch {
    return fallback;
  }
}
