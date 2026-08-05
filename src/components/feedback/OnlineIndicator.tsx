import type { HTMLAttributes } from 'react'

import { StatusDot } from '@/components/feedback/StatusDot'
import { cn } from '@/utils/classNames'

type OnlineStatus = 'online' | 'offline' | 'away' | 'busy'

interface OnlineIndicatorProps extends HTMLAttributes<HTMLSpanElement> {
  readonly status?: OnlineStatus
}

const ONLINE_META: Record<
  OnlineStatus,
  { tone: 'success' | 'neutral' | 'warning' | 'error'; label: string }
> = {
  online: { tone: 'success', label: 'Online' },
  offline: { tone: 'neutral', label: 'Offline' },
  away: { tone: 'warning', label: 'Away' },
  busy: { tone: 'error', label: 'Busy' },
}

export function OnlineIndicator({ status = 'online', className, ...rest }: OnlineIndicatorProps) {
  const meta = ONLINE_META[status]

  return (
    <span
      className={cn(
        'inline-flex items-center gap-xs text-caption text-on-surface-variant',
        className,
      )}
      {...rest}
    >
      <StatusDot tone={meta.tone} />
      {meta.label}
    </span>
  )
}
