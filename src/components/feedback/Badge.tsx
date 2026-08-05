import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '@/utils/classNames'

type BadgeTone = 'default' | 'primary' | 'secondary' | 'success' | 'warning' | 'error' | 'info'

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  readonly tone?: BadgeTone
  readonly children: ReactNode
}

const BADGE_TONES: Record<BadgeTone, string> = {
  default: 'bg-surface-container-high text-on-surface',
  primary: 'bg-primary/10 text-primary',
  secondary: 'bg-secondary-container/60 text-on-secondary',
  success: 'bg-success/10 text-success-deep',
  warning: 'bg-warning/15 text-warning-ink',
  error: 'bg-error/10 text-error',
  info: 'bg-primary-container/15 text-primary-fixed-variant',
}

export function Badge({ tone = 'default', children, className, ...rest }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-[4px] rounded-full px-sm py-[2px] text-label font-medium whitespace-nowrap',
        BADGE_TONES[tone],
        className,
      )}
      {...rest}
    >
      {children}
    </span>
  )
}
