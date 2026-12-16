import { describe, expect, it } from 'vitest'

import { resolveApiBaseUrl } from './client'

describe('resolveApiBaseUrl', () => {
  it('defaults to /api/v1 when unset or empty', () => {
    expect(resolveApiBaseUrl(undefined)).toBe('/api/v1')
    expect(resolveApiBaseUrl('')).toBe('/api/v1')
    expect(resolveApiBaseUrl('   ')).toBe('/api/v1')
  })

  it('strips trailing slashes without duplicating /api/v1', () => {
    expect(resolveApiBaseUrl('/api/v1/')).toBe('/api/v1')
    expect(resolveApiBaseUrl('https://bizmind-api-roe5.onrender.com/api/v1')).toBe(
      'https://bizmind-api-roe5.onrender.com/api/v1',
    )
    expect(resolveApiBaseUrl('https://bizmind-api-roe5.onrender.com/api/v1/')).toBe(
      'https://bizmind-api-roe5.onrender.com/api/v1',
    )
  })

  it('appends /api/v1 when a bare origin URL is provided', () => {
    expect(resolveApiBaseUrl('https://bizmind-api-roe5.onrender.com')).toBe(
      'https://bizmind-api-roe5.onrender.com/api/v1',
    )
    expect(resolveApiBaseUrl('https://bizmind-api-roe5.onrender.com/')).toBe(
      'https://bizmind-api-roe5.onrender.com/api/v1',
    )
  })
})
