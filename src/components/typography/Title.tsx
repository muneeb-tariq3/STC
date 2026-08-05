import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface TitleProps {
  readonly className?: string
  readonly children: ReactNode
}

export function Title({ className, children }: TitleProps) {
  return <h2 className={cn('text-subheading text-on-surface', className)}>{children}</h2>
}
