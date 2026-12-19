import { useEffect, useId, useRef, type ReactNode } from 'react'
import { AnimatePresence } from 'framer-motion'
import { AlertTriangle, X } from 'lucide-react'
import { PrimaryButton, SecondaryButton } from './buttons'

type ModalProps = {
  open: boolean
  title: string
  description?: string
  onClose: () => void
  children: ReactNode
  footer?: ReactNode
}

export function Modal({
  open,
  title,
  description,
  onClose,
  children,
  footer,
}: ModalProps) {
  const dialogRef = useRef<HTMLDivElement>(null)
  const titleId = useId()
  const descriptionId = useId()
  const onCloseRef = useRef(onClose)

  useEffect(() => {
    onCloseRef.current = onClose
  }, [onClose])

  useEffect(() => {
    if (!open) return
    const previousFocus = document.activeElement
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    dialogRef.current?.focus()

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.stopPropagation()
        onCloseRef.current()
      }

      if (event.key !== 'Tab' || !dialogRef.current) return
      const focusable = Array.from(
        dialogRef.current.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
        ),
      )
      if (focusable.length === 0) {
        event.preventDefault()
        dialogRef.current.focus()
        return
      }

      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (
        event.shiftKey &&
        (document.activeElement === first || document.activeElement === dialogRef.current)
      ) {
        event.preventDefault()
        last.focus()
      } else if (
        !event.shiftKey &&
        (document.activeElement === last || document.activeElement === dialogRef.current)
      ) {
        event.preventDefault()
        first.focus()
      }
    }

    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      document.body.style.overflow = previousOverflow
      if (previousFocus instanceof HTMLElement) previousFocus.focus()
    }
  }, [open])

  return (
    <AnimatePresence>
      {open && (
        <div className="bm-operation-overlay fixed inset-0 z-[70] flex justify-end p-4">
          <button
            aria-label="Close dialog"
            className="bm-operation-backdrop absolute inset-0 bg-bm-navy-950/55"
            onClick={onClose}
            type="button"
          />
          <div
            aria-labelledby={titleId}
            aria-describedby={description ? descriptionId : undefined}
            aria-modal="true"
            className="bm-operation-drawer relative z-10 h-[calc(100dvh-2rem)] w-full max-w-xl overflow-y-auto rounded-2xl border border-bm-border bg-white shadow-2xl"
            ref={dialogRef}
            role="dialog"
            tabIndex={-1}
          >
            <div className="flex items-start justify-between gap-4 border-b border-bm-border px-5 py-4 sm:px-6">
              <div>
                <h2 className="text-lg font-semibold text-bm-text" id={titleId}>
                  {title}
                </h2>
                {description && (
                  <p className="mt-1 text-sm leading-5 text-bm-muted" id={descriptionId}>
                    {description}
                  </p>
                )}
              </div>
              <button
                aria-label="Close dialog"
                className="rounded-lg p-2 text-bm-muted transition hover:bg-bm-canvas hover:text-bm-text"
                onClick={onClose}
                type="button"
              >
                <X aria-hidden="true" size={18} />
              </button>
            </div>
            <div className="px-5 py-5 sm:px-6">{children}</div>
            {footer && (
              <div className="flex flex-wrap justify-end gap-2 border-t border-bm-border px-5 py-4 sm:px-6">
                {footer}
              </div>
            )}
          </div>
        </div>
      )}
    </AnimatePresence>
  )
}

export function ConfirmationDialog({
  open,
  title = 'Are you sure?',
  message,
  confirmLabel = 'Confirm',
  destructive = false,
  onConfirm,
  onCancel,
}: {
  open: boolean
  title?: string
  message: string
  confirmLabel?: string
  destructive?: boolean
  onConfirm: () => void
  onCancel: () => void
}) {
  return (
    <Modal
      description={message}
      footer={
        <>
          <SecondaryButton onClick={onCancel}>Cancel</SecondaryButton>
          {destructive ? (
            <button
              className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg bg-bm-critical px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-red-800 focus-visible:outline-bm-blue-600"
              onClick={onConfirm}
              type="button"
            >
              {confirmLabel}
            </button>
          ) : (
            <PrimaryButton onClick={onConfirm}>{confirmLabel}</PrimaryButton>
          )}
        </>
      }
      onClose={onCancel}
      open={open}
      title={title}
    >
      {destructive && (
        <div className="flex items-start gap-3 rounded-lg bg-red-50 p-3 text-sm text-red-900">
          <AlertTriangle aria-hidden="true" className="mt-0.5 shrink-0 text-bm-critical" size={18} />
          <p>This action may not be reversible.</p>
        </div>
      )}
    </Modal>
  )
}
