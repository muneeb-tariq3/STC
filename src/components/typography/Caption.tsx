import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface CaptionProps {
  readonly className?: string
  readonly children: ReactNode
}

export function Caption({ className, children }: CaptionProps) {
  return <p className={cn('text-caption text-on-surface-variant', className)}>{children}</p>
}
