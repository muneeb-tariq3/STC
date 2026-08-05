import type { HTMLAttributes } from 'react'

import { cn } from '@/utils/classNames'

type ProgressTone = 'primary' | 'success' | 'warning' | 'error'

interface ProgressProps extends HTMLAttributes<HTMLDivElement> {
  readonly value: number
  readonly max?: number
  readonly tone?: ProgressTone
  readonly showLabel?: boolean
  readonly label?: string
}

const PROGRESS_TONES: Record<ProgressTone, string> = {
  primary: 'bg-primary',
  success: 'bg-success',
  warning: 'bg-warning',
  error: 'bg-error',
}

export function Progress({
  value,
  max = 100,
  tone = 'primary',
  showLabel = false,
  label,
  className,
  ...rest
}: ProgressProps) {
  const safeMax = max <= 0 ? 1 : max
  const boundedValue = Math.min(Math.max(value, 0), safeMax)
  const percent = (boundedValue / safeMax) * 100

  return (
    <div className={cn('flex flex-col gap-xs', className)} {...rest}>
      {showLabel && (
        <div className="flex items-center justify-between text-caption">
          <span className="text-on-surface-variant">{label}</span>
          <span className="font-medium text-on-surface">{Math.round(percent)}%</span>
        </div>
      )}
      <div
        role="progressbar"
        aria-valuenow={boundedValue}
        aria-valuemin={0}
        aria-valuemax={safeMax}
        aria-label={label}
        className="h-1.5 w-full overflow-hidden rounded-full bg-surface-container-highest"
      >
        <div
          className={cn(
            'h-full rounded-full transition-all duration-300 ease-in-out',
            PROGRESS_TONES[tone],
          )}
          style={{ width: `${percent}%` }}
        />
      </div>
    </div>
  )
}
