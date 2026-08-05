import { AnimatePresence, motion } from 'framer-motion'
import { useEffect } from 'react'

import { Button } from '@/components/buttons/Button'
import { useDialogStore } from '@/stores/dialogStore'

export function Dialog() {
  const open = useDialogStore((state) => state.open)
  const title = useDialogStore((state) => state.title)
  const content = useDialogStore((state) => state.content)
  const closeDialog = useDialogStore((state) => state.closeDialog)

  useEffect(() => {
    if (!open) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') closeDialog()
    }

    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [closeDialog, open])

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-[120] flex items-center justify-center bg-black/30 p-lg"
          onClick={closeDialog}
        >
          <motion.div
            initial={{ y: 8, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            exit={{ y: 8, opacity: 0 }}
            transition={{ duration: 0.16 }}
            className="w-full max-w-md rounded-2xl border border-outline-variant/70 bg-surface-container-lowest p-lg shadow-3"
            onClick={(event) => event.stopPropagation()}
            role="dialog"
            aria-modal="true"
            aria-label={title ?? 'Dialog'}
          >
            <h2 className="text-subheading text-on-surface">{title}</h2>
            <p className="mt-sm text-body text-on-surface-variant">{content}</p>
            <div className="mt-lg flex justify-end gap-sm">
              <Button variant="secondary" onClick={closeDialog}>
                Close
              </Button>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
