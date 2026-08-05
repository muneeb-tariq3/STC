import type { ReactNode } from 'react'
import { motion } from 'framer-motion'

interface FadeProps {
  readonly children: ReactNode
  readonly delay?: number
  readonly duration?: number
  readonly className?: string
}

export function Fade({ children, delay = 0, duration = 0.25, className }: FadeProps) {
  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ delay, duration, ease: 'easeInOut' }}
      className={className}
    >
      {children}
    </motion.div>
  )
}
