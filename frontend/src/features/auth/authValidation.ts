export type AuthMode = 'login' | 'register'
export type AuthField = 'email' | 'password' | 'confirmPassword'

export type AuthValidationError = {
  field: AuthField
  message: string
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function validateAuthFields(
  mode: AuthMode,
  email: string,
  password: string,
  confirmPassword: string,
): AuthValidationError | null {
  if (!email.trim()) {
    return { field: 'email', message: 'Enter your email address.' }
  }
  if (!EMAIL_PATTERN.test(email.trim())) {
    return { field: 'email', message: 'Enter a valid email address.' }
  }
  if (password.length < 12) {
    return { field: 'password', message: 'Password must be at least 12 characters.' }
  }
  if (password.length > 128) {
    return { field: 'password', message: 'Password must be 128 characters or fewer.' }
  }
  if (mode === 'register' && password !== confirmPassword) {
    return { field: 'confirmPassword', message: 'Passwords must match.' }
  }
  return null
}
