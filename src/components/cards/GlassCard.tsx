import { memo } from 'react'
import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface GlassCardProps extends HTMLAttributes<HTMLDivElement> {
  readonly children: ReactNode
}

export const GlassCard = memo(function GlassCard({ children, className, ...rest }: GlassCardProps) {
  return (
    <div
      className={cn(
        'rounded-lg border border-white/40 bg-white/35 shadow-card backdrop-blur-xl',
        className,
      )}
      {...rest}
    >
      {children}
    </div>
  )
})
