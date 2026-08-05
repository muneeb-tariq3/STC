import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface CodeProps {
  readonly className?: string
  readonly children: ReactNode
}

export function Code({ className, children }: CodeProps) {
  return (
    <code
      className={cn(
        'rounded-md bg-surface-container-high px-sm py-xs font-mono text-body-sm text-on-surface',
        className,
      )}
    >
      {children}
    </code>
  )
}
