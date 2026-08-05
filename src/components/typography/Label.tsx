import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface LabelProps {
  readonly className?: string
  readonly children: ReactNode
}

export function Label({ className, children }: LabelProps) {
  return <span className={cn('text-label text-on-surface-variant', className)}>{children}</span>
}
