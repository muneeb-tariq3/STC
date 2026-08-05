import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface DescriptionProps {
  readonly className?: string
  readonly children: ReactNode
}

export function Description({ className, children }: DescriptionProps) {
  return <p className={cn('text-body-sm text-on-surface-variant', className)}>{children}</p>
}
