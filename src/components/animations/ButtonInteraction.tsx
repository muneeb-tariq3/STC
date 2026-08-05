import type { ReactNode } from 'react'
import { motion } from 'framer-motion'

interface ButtonInteractionProps {
  readonly children: ReactNode
  readonly className?: string
}

export function ButtonInteraction({ children, className }: ButtonInteractionProps) {
  return (
    <motion.div
      whileTap={{ scale: 0.97 }}
      transition={{ duration: 0.12, ease: 'easeInOut' }}
      className={className}
    >
      {children}
    </motion.div>
  )
}
