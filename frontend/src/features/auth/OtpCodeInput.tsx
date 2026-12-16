import { useRef, type ClipboardEvent, type KeyboardEvent } from 'react'

export function OtpCodeInput({
  value,
  onChange,
  disabled = false,
  label = '6-digit verification code',
}: {
  value: string
  onChange: (nextValue: string) => void
  disabled?: boolean
  label?: string
}) {
  const inputRefs = useRef<Array<HTMLInputElement | null>>([])
  const digits = Array.from({ length: 6 }, (_, idx) => value[idx] ?? '')

  function setDigit(index: number, rawChar: string) {
    const clean = rawChar.replace(/\D/g, '')
    if (!clean) {
      const next = digits.map((d, i) => (i === index ? '' : d)).join('')
      onChange(next)
      return
    }
    if (clean.length > 1) {
      const merged = clean.slice(0, 6)
      onChange(merged)
      const targetIndex = Math.min(merged.length, 5)
      inputRefs.current[targetIndex]?.focus()
      return
    }
    const nextDigits = [...digits]
    nextDigits[index] = clean
    onChange(nextDigits.join(''))
    if (index < 5) {
      inputRefs.current[index + 1]?.focus()
    }
  }

  function handleKeyDown(index: number, event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Backspace' && !digits[index] && index > 0) {
      event.preventDefault()
      const nextDigits = [...digits]
      nextDigits[index - 1] = ''
      onChange(nextDigits.join(''))
      inputRefs.current[index - 1]?.focus()
    } else if (event.key === 'ArrowLeft' && index > 0) {
      event.preventDefault()
      inputRefs.current[index - 1]?.focus()
    } else if (event.key === 'ArrowRight' && index < 5) {
      event.preventDefault()
      inputRefs.current[index + 1]?.focus()
    }
  }

  function handlePaste(event: ClipboardEvent<HTMLInputElement>) {
    const pasted = event.clipboardData.getData('text').replace(/\D/g, '').slice(0, 6)
    if (pasted) {
      event.preventDefault()
      onChange(pasted)
      inputRefs.current[Math.min(pasted.length, 5)]?.focus()
    }
  }

  return (
    <div>
      <p className="mb-2 text-sm font-medium text-bm-text">{label}</p>
      <div className="flex items-center gap-2">
        {digits.map((digit, index) => (
          <input
            aria-label={`Verification digit ${index + 1}`}
            autoComplete={index === 0 ? 'one-time-code' : 'off'}
            className="h-12 w-11 rounded-xl border border-bm-border bg-white text-center font-mono text-lg font-semibold text-bm-text shadow-sm outline-none transition focus:border-bm-blue-600 focus:ring-4 focus:ring-bm-blue-100 disabled:bg-slate-100"
            disabled={disabled}
            inputMode="numeric"
            key={index}
            maxLength={6}
            onChange={(event) => setDigit(index, event.target.value)}
            onKeyDown={(event) => handleKeyDown(index, event)}
            onPaste={handlePaste}
            ref={(el) => {
              inputRefs.current[index] = el
            }}
            type="text"
            value={digit}
          />
        ))}
      </div>
    </div>
  )
}
