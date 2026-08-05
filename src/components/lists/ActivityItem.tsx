import type { HTMLAttributes, ReactNode } from 'react'

import { Icon } from '@/components/icons/Icon'
import { cn } from '@/utils/classNames'

type ActivityTone = 'default' | 'primary' | 'success' | 'warning' | 'error'

interface ActivityItemProps extends HTMLAttributes<HTMLDivElement> {
  readonly icon?: string
  readonly title: string
  readonly subtitle?: string
  readonly time?: string
  readonly tone?: ActivityTone
  readonly children?: ReactNode
}

const ACTIVITY_TONES: Record<ActivityTone, string> = {
  default: 'bg-surface-container-high text-on-surface-variant',
  primary: 'bg-primary/10 text-primary',
  success: 'bg-success/10 text-success-deep',
  warning: 'bg-warning/15 text-warning-ink',
  error: 'bg-error/10 text-error',
}

export function ActivityItem({
  icon = 'schedule',
  title,
  subtitle,
  time,
  tone = 'default',
  children,
  className,
  ...rest
}: ActivityItemProps) {
  return (
    <div className={cn('flex items-start gap-sm px-md py-sm', className)} {...rest}>
      <span
        className={cn(
          'mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full',
          ACTIVITY_TONES[tone],
        )}
      >
        <Icon name={icon} size="md" aria-hidden="true" />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-sm">
          <p className="truncate text-body-sm font-medium text-on-surface">{title}</p>
          {time !== undefined && (
            <span className="shrink-0 text-caption text-on-surface-variant">{time}</span>
          )}
        </div>
        {subtitle !== undefined && (
          <p className="mt-[2px] text-caption text-on-surface-variant">{subtitle}</p>
        )}
        {children}
      </div>
    </div>
  )
}
