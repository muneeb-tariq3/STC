const DEFAULT_LOCALE = 'en-US'

export type DateStyle = Intl.DateTimeFormatOptions['dateStyle']
export type TimeStyle = Intl.DateTimeFormatOptions['timeStyle']

export function formatDate(
  date: Date,
  locale = DEFAULT_LOCALE,
  style: DateStyle = 'medium',
): string {
  return new Intl.DateTimeFormat(locale, { dateStyle: style }).format(date)
}

export function formatTime(
  date: Date,
  locale = DEFAULT_LOCALE,
  style: TimeStyle = 'short',
): string {
  return new Intl.DateTimeFormat(locale, { timeStyle: style }).format(date)
}

export function formatDateTime(
  date: Date,
  locale = DEFAULT_LOCALE,
  dateStyle: DateStyle = 'medium',
  timeStyle: TimeStyle = 'short',
): string {
  return new Intl.DateTimeFormat(locale, { dateStyle, timeStyle }).format(date)
}

export function formatRelativeTime(date: Date, locale = DEFAULT_LOCALE): string {
  const formatter = new Intl.RelativeTimeFormat(locale, { numeric: 'auto' })
  const elapsed = date.getTime() - Date.now()
  const minute = 60 * 1000
  const hour = 60 * minute
  const day = 24 * hour

  if (Math.abs(elapsed) < minute) return formatter.format(Math.round(elapsed / 1000), 'second')
  if (Math.abs(elapsed) < hour) return formatter.format(Math.round(elapsed / minute), 'minute')
  if (Math.abs(elapsed) < day) return formatter.format(Math.round(elapsed / hour), 'hour')
  return formatter.format(Math.round(elapsed / day), 'day')
}
