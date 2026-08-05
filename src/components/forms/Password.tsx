import { forwardRef, useState } from 'react'
import type { InputHTMLAttributes } from 'react'

import { IconButton } from '@/components/buttons/IconButton'
import { cn } from '@/utils/classNames'
import { inputBase, inputInvalid } from '@/components/forms/fieldStyles'

interface PasswordProps extends InputHTMLAttributes<HTMLInputElement> {
  readonly invalid?: boolean
}

export const Password = forwardRef<HTMLInputElement, PasswordProps>(function Password(
  { invalid = false, className, ...rest },
  ref,
) {
  const [visible, setVisible] = useState(false)

  return (
    <div className={cn('relative', className)}>
      <input
        ref={ref}
        type={visible ? 'text' : 'password'}
        className={cn(inputBase, 'pr-md', invalid && inputInvalid)}
        {...rest}
      />
      <IconButton
        name={visible ? 'visibility_off' : 'visibility'}
        size="sm"
        label={visible ? 'Hide password' : 'Show password'}
        type="button"
        className="absolute right-1.5 top-1/2 -translate-y-1/2"
        onClick={(event) => {
          event.stopPropagation()
          setVisible((value) => !value)
        }}
      />
    </div>
  )
})
