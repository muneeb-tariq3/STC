import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '@/utils/classNames'

type TagTone = 'default' | 'primary' | 'success' | 'warning' | 'error'

interface TagProps extends HTMLAttributes<HTMLSpanElement> {
  readonly tone?: TagTone
  readonly dot?: boolean
  readonly children: ReactNode
}

const TAG_TONES: Record<TagTone, string> = {
  default: 'text-on-surface-variant',
  primary: 'text-primary',
  success: 'text-success-deep',
  warning: 'text-warning-deep',
  error: 'text-error',
}

const TAG_DOTS: Record<TagTone, string> = {
  default: 'bg-outline',
  primary: 'bg-primary',
  success: 'bg-success',
  warning: 'bg-warning',
  error: 'bg-error',
}

export function Tag({ tone = 'default', dot = false, children, className, ...rest }: TagProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-xs text-label font-medium',
        TAG_TONES[tone],
        className,
      )}
      {...rest}
    >
      {dot && (
        <span className={cn('h-1.5 w-1.5 rounded-full', TAG_DOTS[tone])} aria-hidden="true" />
      )}
      {children}
    </span>
  )
}
