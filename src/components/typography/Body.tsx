import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface BodyProps {
  readonly className?: string
  readonly children: ReactNode
}

export function Body({ className, children }: BodyProps) {
  return <p className={cn('text-body text-on-surface', className)}>{children}</p>
}
