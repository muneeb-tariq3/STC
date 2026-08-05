import { memo } from 'react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'

import { Icon } from '@/components/icons/Icon'
import { Spinner } from '@/components/feedback/Spinner'
import { cn } from '@/utils/classNames'

export type ButtonVariant =
  'primary' | 'secondary' | 'ghost' | 'danger' | 'success' | 'warning' | 'text'
export type ButtonSize = 'sm' | 'md' | 'lg'

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  readonly variant?: ButtonVariant
  readonly size?: ButtonSize
  readonly loading?: boolean
  readonly icon?: string
  readonly iconPosition?: 'start' | 'end'
  readonly fullWidth?: boolean
  readonly children?: ReactNode
}

const BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  primary: 'bg-primary text-on-primary shadow-1 border border-white/10 hover:shadow-card',
  secondary:
    'bg-surface text-on-surface border border-outline-variant shadow-1 hover:bg-surface-container-low',
  ghost: 'bg-transparent text-on-surface hover:bg-surface-container-high',
  danger: 'bg-error text-on-error shadow-1 border border-white/10 hover:shadow-card',
  success: 'bg-success text-on-success shadow-1 border border-white/10 hover:shadow-card',
  warning: 'bg-warning text-on-warning shadow-1 border border-white/10 hover:shadow-card',
  text: 'bg-transparent text-primary hover:bg-primary/10',
}

const BUTTON_SIZES: Record<ButtonSize, string> = {
  sm: 'h-8 px-sm gap-xs',
  md: 'h-10 px-md gap-sm',
  lg: 'h-11 px-xl gap-sm',
}

export const Button = memo(function Button({
  variant = 'primary',
  size = 'md',
  loading = false,
  icon,
  iconPosition = 'start',
  fullWidth = false,
  children,
  className,
  disabled,
  type = 'button',
  ...rest
}: ButtonProps) {
  const showSpinner = loading === true
  const showIcon = icon !== undefined && !showSpinner
  const isIconOnly = children === undefined

  return (
    <button
      type={type}
      disabled={disabled === true || showSpinner}
      className={cn(
        'inline-flex select-none items-center justify-center whitespace-nowrap rounded-lg font-label-md text-button transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/60 focus-visible:ring-offset-2 focus-visible:ring-offset-background active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50',
        BUTTON_VARIANTS[variant],
        BUTTON_SIZES[size],
        fullWidth && 'w-full',
        isIconOnly && 'px-sm',
        className,
      )}
      {...rest}
    >
      {showSpinner && (
        <Spinner
          size="sm"
          inverted={
            variant === 'primary' ||
            variant === 'danger' ||
            variant === 'success' ||
            variant === 'warning'
          }
        />
      )}
      {showIcon && iconPosition === 'start' && <Icon name={icon} size="md" aria-hidden="true" />}
      {children}
      {showIcon && iconPosition === 'end' && <Icon name={icon} size="md" aria-hidden="true" />}
    </button>
  )
})
