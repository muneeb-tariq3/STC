import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '@/utils/classNames'

export type StatusValue =
  | 'active'
  | 'completed'
  | 'in-progress'
  | 'on-track'
  | 'at-risk'
  | 'delayed'
  | 'pending'
  | 'failed'
  | 'archived'

interface StatusCellProps extends HTMLAttributes<HTMLTableCellElement> {
  readonly status: StatusValue
  readonly label?: string
  readonly children?: ReactNode
}

const STATUS_META: Record<StatusValue, { tone: string; label: string }> = {
  active: { tone: 'bg-primary/10 text-primary', label: 'Active' },
  completed: { tone: 'bg-success/10 text-success-deep', label: 'Completed' },
  'in-progress': {
    tone: 'bg-primary-container/20 text-primary-fixed-variant',
    label: 'In progress',
  },
  'on-track': { tone: 'bg-success/10 text-success-deep', label: 'On track' },
  'at-risk': { tone: 'bg-warning/15 text-warning-ink', label: 'At risk' },
  delayed: { tone: 'bg-warning/15 text-warning-deep', label: 'Delayed' },
  pending: { tone: 'bg-surface-container-high text-on-surface-variant', label: 'Pending' },
  failed: { tone: 'bg-error/10 text-error', label: 'Failed' },
  archived: { tone: 'bg-surface-container-highest text-on-surface-variant', label: 'Archived' },
}

export function StatusCell({ status, label, children, className, ...rest }: StatusCellProps) {
  const meta = STATUS_META[status]

  return (
    <td className={cn('px-md py-sm', className)} {...rest}>
      <span
        className={cn(
          'inline-flex items-center gap-xs rounded-full px-sm py-[2px] text-label font-medium',
          meta.tone,
        )}
      >
        {children ?? label ?? meta.label}
      </span>
    </td>
  )
}
