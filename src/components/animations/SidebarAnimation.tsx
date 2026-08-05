import type { ReactNode } from 'react'
import { motion } from 'framer-motion'

interface SidebarAnimationProps {
  readonly children: ReactNode
  readonly className?: string
}

export function SidebarAnimation({ children, className }: SidebarAnimationProps) {
  return (
    <motion.div
      initial={{ x: -16, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      transition={{ duration: 0.2, ease: 'easeInOut' }}
      className={className}
    >
      {children}
    </motion.div>
  )
}
