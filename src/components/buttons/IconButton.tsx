import { forwardRef, memo } from 'react'
import type { ButtonHTMLAttributes } from 'react'

import { Icon } from '@/components/icons/Icon'
import { cn } from '@/utils/classNames'
import type { ButtonVariant } from '@/components/buttons/Button'

const ICON_BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  primary: 'bg-primary text-on-primary hover:brightness-110',
  secondary:
    'bg-surface text-on-surface border border-outline-variant hover:bg-surface-container-low',
  ghost:
    'bg-transparent text-on-surface-variant hover:bg-surface-container-high hover:text-on-surface',
  danger: 'bg-error text-on-error hover:brightness-110',
  success: 'bg-success text-on-success hover:brightness-110',
  warning: 'bg-warning text-on-warning hover:brightness-110',
  text: 'bg-transparent text-primary hover:bg-primary/10',
}

export interface IconButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  readonly name: string
  readonly variant?: ButtonVariant
  readonly size?: 'sm' | 'md' | 'lg'
  readonly label: string
}

const ICON_BUTTON_SIZES: Record<'sm' | 'md' | 'lg', { box: string; icon: number }> = {
  sm: { box: 'h-8 w-8', icon: 16 },
  md: { box: 'h-10 w-10', icon: 20 },
  lg: { box: 'h-11 w-11', icon: 24 },
}

export const IconButton = memo(
  forwardRef<HTMLButtonElement, IconButtonProps>(function IconButton(
    { name, variant = 'ghost', size = 'md', label, className, type = 'button', ...rest },
    ref,
  ) {
    const sizeConfig = ICON_BUTTON_SIZES[size]

    return (
      <button
        ref={ref}
        type={type}
        aria-label={label}
        title={label}
        className={cn(
          'inline-flex items-center justify-center rounded-lg transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/60 focus-visible:ring-offset-2 focus-visible:ring-offset-background active:scale-[0.95] disabled:pointer-events-none disabled:opacity-50',
          ICON_BUTTON_VARIANTS[variant],
          sizeConfig.box,
          className,
        )}
        {...rest}
      >
        <Icon name={name} size={sizeConfig.icon} aria-hidden="true" />
      </button>
    )
  }),
)
