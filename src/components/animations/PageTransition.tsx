import type { ReactNode } from 'react'
import { motion } from 'framer-motion'

interface PageTransitionProps {
  readonly children: ReactNode
  readonly className?: string
}

export function PageTransition({ children, className }: PageTransitionProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2, ease: 'easeInOut' }}
      className={className}
    >
      {children}
    </motion.div>
  )
}
