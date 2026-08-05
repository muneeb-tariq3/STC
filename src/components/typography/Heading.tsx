import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface HeadingProps {
  readonly level?: 1 | 2 | 3 | 4 | 5 | 6
  readonly className?: string
  readonly children: ReactNode
}

const HEADING_CLASSES: Record<number, string> = {
  1: 'text-heading tracking-tight text-on-surface',
  2: 'text-subheading tracking-tight text-on-surface',
  3: 'text-subheading text-on-surface',
  4: 'text-body-lg font-medium text-on-surface',
  5: 'text-body font-medium text-on-surface',
  6: 'text-caption font-medium text-on-surface',
}

export function Heading({ level = 1, className, children }: HeadingProps) {
  const Tag = `h${level}` as const
  return <Tag className={cn(HEADING_CLASSES[level], className)}>{children}</Tag>
}
