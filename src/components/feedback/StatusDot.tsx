import type { HTMLAttributes } from 'react'

import { cn } from '@/utils/classNames'

type StatusTone = 'success' | 'warning' | 'error' | 'neutral' | 'info'

interface StatusDotProps extends HTMLAttributes<HTMLSpanElement> {
  readonly tone?: StatusTone
  readonly pulse?: boolean
}

const STATUS_DOT_TONES: Record<StatusTone, string> = {
  success: 'bg-success',
  warning: 'bg-warning',
  error: 'bg-error',
  neutral: 'bg-outline',
  info: 'bg-primary',
}

export function StatusDot({ tone = 'neutral', pulse = false, className, ...rest }: StatusDotProps) {
  return (
    <span
      className={cn(
        'relative inline-flex h-2 w-2 rounded-full',
        STATUS_DOT_TONES[tone],
        pulse &&
          'after:absolute after:inset-0 after:animate-ping after:rounded-full after:bg-inherit after:opacity-60',
        className,
      )}
      aria-hidden="true"
      {...rest}
    />
  )
}
