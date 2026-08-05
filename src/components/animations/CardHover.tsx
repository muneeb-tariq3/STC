import type { ReactNode } from 'react'
import { motion } from 'framer-motion'

interface CardHoverProps {
  readonly children: ReactNode
  readonly className?: string
}

export function CardHover({ children, className }: CardHoverProps) {
  return (
    <motion.div
      whileHover={{ y: -4 }}
      transition={{ type: 'spring', stiffness: 300, damping: 24 }}
      className={className}
    >
      {children}
    </motion.div>
  )
}
