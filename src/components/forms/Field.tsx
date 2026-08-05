import { useId } from 'react'
import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

export interface FieldProps {
  readonly id?: string
  readonly label?: string
  readonly hint?: string
  readonly error?: string
  readonly required?: boolean
  readonly children: (id: string) => ReactNode
  readonly className?: string
}

export function Field({
  id,
  label,
  hint,
  error,
  required = false,
  children,
  className,
}: FieldProps) {
  const autoId = useId()
  const fieldId = id ?? autoId

  return (
    <div className={cn('flex flex-col gap-xs', className)}>
      {label !== undefined && (
        <label htmlFor={fieldId} className="text-body-sm font-medium text-on-surface">
          {label}
          {required && (
            <span className="text-error" aria-hidden="true">
              {' '}
              *
            </span>
          )}
        </label>
      )}
      {children(fieldId)}
      {error !== undefined && (
        <p id={`${fieldId}-error`} className="text-caption text-error">
          {error}
        </p>
      )}
      {hint !== undefined && error === undefined && (
        <p id={`${fieldId}-hint`} className="text-caption text-on-surface-variant">
          {hint}
        </p>
      )}
    </div>
  )
}
