import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface ContentLayoutProps {
  readonly children: ReactNode
  readonly className?: string
}

export function ContentLayout({ children, className }: ContentLayoutProps) {
  return <div className={cn('h-full w-full overflow-y-auto', className)}>{children}</div>
}
