import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface SubtitleProps {
  readonly className?: string
  readonly children: ReactNode
}

export function Subtitle({ className, children }: SubtitleProps) {
  return <p className={cn('text-body-lg font-medium text-on-surface', className)}>{children}</p>
}
