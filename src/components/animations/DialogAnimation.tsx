import type { ReactNode } from 'react'
import { motion } from 'framer-motion'

interface DialogAnimationProps {
  readonly children: ReactNode
  readonly className?: string
}

export function DialogAnimation({ children, className }: DialogAnimationProps) {
  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.96, y: 12 }}
      animate={{ opacity: 1, scale: 1, y: 0 }}
      transition={{ duration: 0.18, ease: 'easeInOut' }}
      className={className}
    >
      {children}
    </motion.div>
  )
}
