import type { ReactNode } from 'react'
import { motion } from 'framer-motion'

import { cn } from '@/utils/classNames'

interface LoadingAnimationProps {
  readonly children?: ReactNode
  readonly className?: string
}

export function LoadingAnimation({ children, className }: LoadingAnimationProps) {
  return (
    <motion.div
      aria-hidden="true"
      className={cn('flex items-center gap-sm', className)}
      initial="rest"
      animate="pulse"
      variants={{
        rest: { opacity: 1 },
        pulse: {
          opacity: [1, 0.55, 1],
          transition: { duration: 1.1, repeat: Infinity, ease: 'easeInOut' },
        },
      }}
    >
      {children}
    </motion.div>
  )
}
