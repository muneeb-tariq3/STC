import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface ScrollableLayoutProps {
  readonly children: ReactNode
  readonly className?: string
}

export function ScrollableLayout({ children, className }: ScrollableLayoutProps) {
  return <div className={cn('h-full w-full overflow-y-auto', className)}>{children}</div>
}
