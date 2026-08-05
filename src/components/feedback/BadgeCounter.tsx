import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '@/utils/classNames'

type BadgeCounterTone = 'default' | 'primary' | 'error'

interface BadgeCounterProps extends HTMLAttributes<HTMLSpanElement> {
  readonly count: number
  readonly tone?: BadgeCounterTone
  readonly children?: ReactNode
}

const BADGE_COUNTER_TONES: Record<BadgeCounterTone, string> = {
  default: 'bg-surface-container-highest text-on-surface',
  primary: 'bg-primary text-on-primary',
  error: 'bg-error text-on-error',
}

export function BadgeCounter({
  count,
  tone = 'primary',
  children,
  className,
  ...rest
}: BadgeCounterProps) {
  return (
    <span
      className={cn(
        'inline-flex min-w-5 items-center justify-center rounded-full px-xs py-[2px] text-label font-semibold',
        BADGE_COUNTER_TONES[tone],
        className,
      )}
      {...rest}
    >
      {children ?? count}
    </span>
  )
}
