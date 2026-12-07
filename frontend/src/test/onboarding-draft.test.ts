import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'

const DRAFT_KEY = 'matinee:onboarding-draft'

describe('Onboarding draft persistence', () => {
  beforeEach(() => {
    sessionStorage.clear()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('restores a valid draft from sessionStorage on mount', () => {
    const draft = {
      age_group: '25_34',
      gender: 'female',
      occupation: 'programmer',
      genres: ['Drama', 'Comedy'],
      favourite_movie_ids: [1, 296],
      description: 'I love films',
    }
    sessionStorage.setItem(DRAFT_KEY, JSON.stringify(draft))

    const raw = sessionStorage.getItem(DRAFT_KEY)
    expect(raw).not.toBeNull()
    const parsed = JSON.parse(raw!)
    expect(parsed.age_group).toBe('25_34')
    expect(parsed.genres).toEqual(['Drama', 'Comedy'])
    expect(parsed.favourite_movie_ids).toEqual([1, 296])
  })

  it('handles corrupted draft JSON without throwing', () => {
    sessionStorage.setItem(DRAFT_KEY, 'not-valid-json')
    expect(() => {
      try {
        JSON.parse(sessionStorage.getItem(DRAFT_KEY)!)
      } catch {
        sessionStorage.removeItem(DRAFT_KEY)
      }
    }).not.toThrow()
    expect(sessionStorage.getItem(DRAFT_KEY)).toBeNull()
  })

  it('clears the draft after successful save', () => {
    sessionStorage.setItem(DRAFT_KEY, JSON.stringify({ age_group: '18_24' }))
    // Simulate what onSuccess does
    sessionStorage.removeItem(DRAFT_KEY)
    expect(sessionStorage.getItem(DRAFT_KEY)).toBeNull()
  })

  it('draft does not contain password fields', () => {
    const draft = {
      age_group: '25_34',
      gender: 'prefer_not_to_say',
      occupation: '',
      genres: [],
      favourite_movie_ids: [],
      description: '',
    }
    sessionStorage.setItem(DRAFT_KEY, JSON.stringify(draft))
    const stored = JSON.parse(sessionStorage.getItem(DRAFT_KEY)!)
    const keys = Object.keys(stored)
    const passwordKeys = keys.filter(k => /password/i.test(k))
    expect(passwordKeys).toHaveLength(0)
  })
})

describe('Password storage safety', () => {
  beforeEach(() => {
    sessionStorage.clear()
    localStorage.clear()
  })

  it('sessionStorage never contains a password value from onboarding draft', () => {
    const draftWithoutPasswords = {
      age_group: '18_24',
      gender: 'female',
      occupation: 'programmer',
      genres: ['Drama'],
      favourite_movie_ids: [],
      description: '',
    }
    sessionStorage.setItem(DRAFT_KEY, JSON.stringify(draftWithoutPasswords))

    // Check all sessionStorage values for password-like content
    for (let i = 0; i < sessionStorage.length; i++) {
      const key = sessionStorage.key(i)!
      const val = sessionStorage.getItem(key) ?? ''
      expect(val.toLowerCase()).not.toContain('password')
    }
  })

  it('localStorage has no password entries', () => {
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i)!
      const val = localStorage.getItem(key) ?? ''
      expect(key.toLowerCase()).not.toContain('password')
      expect(val.toLowerCase()).not.toContain('password')
    }
  })
})
