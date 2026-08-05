import type { ReactNode } from 'react'
import { motion } from 'framer-motion'

interface ScaleProps {
  readonly children: ReactNode
  readonly from?: number
  readonly delay?: number
  readonly duration?: number
  readonly className?: string
}

export function Scale({ children, from = 0.92, delay = 0, duration = 0.2, className }: ScaleProps) {
  return (
    <motion.div
      initial={{ opacity: 0, scale: from }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ delay, duration, ease: 'easeInOut' }}
      className={className}
    >
      {children}
    </motion.div>
  )
}
