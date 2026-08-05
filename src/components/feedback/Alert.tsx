import { useState } from 'react'
import type { HTMLAttributes, ReactNode } from 'react'

import { Icon } from '@/components/icons/Icon'
import { cn } from '@/utils/classNames'

type AlertTone = 'info' | 'success' | 'warning' | 'error'

interface AlertProps extends HTMLAttributes<HTMLDivElement> {
  readonly tone?: AlertTone
  readonly title: string
  readonly description?: string
  readonly icon?: string
  readonly dismissible?: boolean
  readonly children?: ReactNode
}

const ALERT_TONES: Record<AlertTone, { box: string; icon: string; iconName: string }> = {
  info: {
    box: 'border-primary-container/30 bg-primary/5 text-on-surface',
    icon: 'text-primary',
    iconName: 'info',
  },
  success: {
    box: 'border-success/30 bg-success/5 text-on-surface',
    icon: 'text-success-deep',
    iconName: 'check_circle',
  },
  warning: {
    box: 'border-warning/40 bg-warning/5 text-on-surface',
    icon: 'text-warning-deep',
    iconName: 'warning',
  },
  error: {
    box: 'border-error/30 bg-error/5 text-on-surface',
    icon: 'text-error',
    iconName: 'error',
  },
}

export function Alert({
  tone = 'info',
  title,
  description,
  icon,
  dismissible = false,
  children,
  className,
  ...rest
}: AlertProps) {
  const [dismissed, setDismissed] = useState(false)
  const meta = ALERT_TONES[tone]

  if (dismissed) return null

  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={cn('flex items-start gap-sm rounded-lg border p-md', meta.box, className)}
      {...rest}
    >
      <Icon
        name={icon ?? meta.iconName}
        size="md"
        className={cn('mt-[2px] shrink-0', meta.icon)}
        aria-hidden="true"
      />
      <div className="min-w-0 flex-1">
        <p className="text-body-sm font-medium">{title}</p>
        {description !== undefined && (
          <p className="mt-[2px] text-caption text-on-surface-variant">{description}</p>
        )}
        {children}
      </div>
      {dismissible && (
        <button
          type="button"
          onClick={() => setDismissed(true)}
          aria-label="Dismiss"
          className="rounded p-1 text-on-surface-variant hover:bg-surface-container-high hover:text-on-surface"
        >
          <Icon name="close" size="sm" aria-hidden="true" />
        </button>
      )}
    </div>
  )
}
