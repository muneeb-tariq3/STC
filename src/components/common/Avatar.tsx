import type { HTMLAttributes } from 'react'

import { cn } from '@/utils/classNames'

interface AvatarProps extends HTMLAttributes<HTMLSpanElement> {
  readonly name: string
  readonly src?: string
  readonly size?: 'sm' | 'md' | 'lg'
  readonly tone?: string
}

const AVATAR_SIZES = {
  sm: 'h-8 w-8 text-body-sm',
  md: 'h-10 w-10 text-body',
  lg: 'h-14 w-14 text-headline-md',
} as const

const AVATAR_TONES = [
  'bg-primary-container/60 text-on-primary-container',
  'bg-secondary-container/60 text-on-secondary-container',
  'bg-tertiary-container/60 text-on-tertiary-container',
] as const

export function Avatar({ name, src, size = 'md', tone = '0', className, ...rest }: AvatarProps) {
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('')

  const toneIndex = Number.parseInt(tone, 10) % AVATAR_TONES.length

  return (
    <span
      className={cn(
        'inline-flex shrink-0 items-center justify-center rounded-full font-medium select-none',
        AVATAR_SIZES[size],
        src === undefined && AVATAR_TONES[toneIndex],
        className,
      )}
      aria-label={name}
      title={name}
      {...rest}
    >
      {src !== undefined ? (
        <img src={src} alt="" className="h-full w-full rounded-full object-cover" />
      ) : (
        initials || '?'
      )}
    </span>
  )
}
