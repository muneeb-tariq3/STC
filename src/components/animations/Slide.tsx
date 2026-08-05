import type { ReactNode } from 'react'
import { motion } from 'framer-motion'

type SlideDirection = 'up' | 'down' | 'left' | 'right'

interface SlideProps {
  readonly children: ReactNode
  readonly direction?: SlideDirection
  readonly offset?: number
  readonly delay?: number
  readonly duration?: number
  readonly className?: string
}

const SLIDE_OFFSETS: Record<SlideDirection, (offset: number) => { x: number; y: number }> = {
  up: (offset) => ({ x: 0, y: offset }),
  down: (offset) => ({ x: 0, y: -offset }),
  left: (offset) => ({ x: offset, y: 0 }),
  right: (offset) => ({ x: -offset, y: 0 }),
}

export function Slide({
  children,
  direction = 'up',
  offset = 16,
  delay = 0,
  duration = 0.3,
  className,
}: SlideProps) {
  const from = SLIDE_OFFSETS[direction](offset)

  return (
    <motion.div
      initial={{ opacity: 0, ...from }}
      animate={{ opacity: 1, x: 0, y: 0 }}
      transition={{ delay, duration, ease: 'easeInOut' }}
      className={className}
    >
      {children}
    </motion.div>
  )
}
