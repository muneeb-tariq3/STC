import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface SectionProps extends HTMLAttributes<HTMLElement> {
  readonly children: ReactNode
}

export function Section({ children, className, ...rest }: SectionProps) {
  return (
    <section className={cn('flex flex-col gap-md', className)} {...rest}>
      {children}
    </section>
  )
}
