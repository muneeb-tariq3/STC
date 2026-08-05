import type { CSSProperties } from 'react'

import { iconGlyph } from '@/constants/icons'
import { cn } from '@/utils/classNames'

type IconSize = 'sm' | 'md' | 'lg' | 'xl' | '2xl' | number

interface IconProps {
  readonly name: string
  readonly size?: IconSize
  readonly weight?: 100 | 200 | 300 | 400 | 500 | 600 | 700
  readonly fill?: boolean
  readonly grade?: -25 | 0 | 200
  readonly opticalSize?: number
  readonly className?: string
  readonly ariaLabel?: string
}

const ICON_SIZES: Record<Exclude<IconSize, number>, number> = {
  sm: 16,
  md: 20,
  lg: 24,
  xl: 32,
  '2xl': 40,
}

function resolveFontSize(size: IconSize): number {
  return typeof size === 'number' ? size : ICON_SIZES[size]
}

export function Icon({
  name,
  size = 'md',
  weight = 400,
  fill = false,
  grade = 0,
  opticalSize = 24,
  className,
  ariaLabel,
}: IconProps) {
  const style: CSSProperties = {
    fontSize: resolveFontSize(size),
    fontVariationSettings: `'FILL' ${fill ? 1 : 0}, 'wght' ${weight}, 'GRAD' ${grade}, 'opsz' ${opticalSize}`,
  }

  return (
    <span
      className={cn('material-symbols-outlined select-none', className)}
      style={style}
      aria-hidden={ariaLabel === undefined}
      role={ariaLabel !== undefined ? 'img' : undefined}
      aria-label={ariaLabel}
    >
      {iconGlyph(name)}
    </span>
  )
}
