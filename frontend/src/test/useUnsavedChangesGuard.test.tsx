import { renderHook, act } from '@testing-library/react'
import { describe, it, expect, vi, afterEach } from 'vitest'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import React from 'react'
import { useUnsavedChangesGuard } from '@/lib/useUnsavedChangesGuard'

function routerWrapper(isDirty: boolean) {
  const router = createMemoryRouter([
    {
      path: '/',
      element: React.createElement(function Host() {
        useUnsavedChangesGuard(isDirty)
        return null
      }),
    },
    { path: '/other', element: React.createElement('div', null, 'other') },
  ])
  return { router, Wrapper: () => React.createElement(RouterProvider, { router }) }
}

describe('useUnsavedChangesGuard', () => {
  afterEach(() => { vi.restoreAllMocks() })

  it('registers a beforeunload listener when dirty', () => {
    const addSpy = vi.spyOn(window, 'addEventListener')
    const { Wrapper } = routerWrapper(true)
    renderHook(() => {}, { wrapper: Wrapper })
    const hasBeforeunload = addSpy.mock.calls.some(([type]) => type === 'beforeunload')
    expect(hasBeforeunload).toBe(true)
  })

  it('does not call e.preventDefault() when not dirty', () => {
    const addSpy = vi.spyOn(window, 'addEventListener')
    const { Wrapper } = routerWrapper(false)
    renderHook(() => {}, { wrapper: Wrapper })
    const beforeunloadCalls = addSpy.mock.calls.filter(([type]) => type === 'beforeunload')
    const mockEvent = { preventDefault: vi.fn() } as unknown as BeforeUnloadEvent
    beforeunloadCalls.forEach(([, handler]) => {
      (handler as EventListener)(mockEvent)
    })
    expect(mockEvent.preventDefault).not.toHaveBeenCalled()
  })

  it('calls e.preventDefault() when dirty and beforeunload fires', () => {
    const addSpy = vi.spyOn(window, 'addEventListener')
    const { Wrapper } = routerWrapper(true)
    renderHook(() => {}, { wrapper: Wrapper })
    const beforeunloadCalls = addSpy.mock.calls.filter(([type]) => type === 'beforeunload')
    const mockEvent = { preventDefault: vi.fn() } as unknown as BeforeUnloadEvent
    // Find the handler registered by our hook (the last one added for beforeunload)
    const lastHandler = beforeunloadCalls[beforeunloadCalls.length - 1]?.[1] as EventListener
    lastHandler?.(mockEvent)
    expect(mockEvent.preventDefault).toHaveBeenCalled()
  })

  it('blocker state is "blocked" when navigation attempted while dirty', async () => {
    const states: string[] = []
    const router = createMemoryRouter([
      {
        path: '/',
        element: React.createElement(function Host() {
          const b = useUnsavedChangesGuard(true)
          states.push(b.state)
          return null
        }),
      },
      { path: '/other', element: React.createElement('div', null, 'other') },
    ])

    renderHook(() => {}, {
      wrapper: () => React.createElement(RouterProvider, { router }),
    })

    await act(async () => { router.navigate('/other') })

    expect(states).toContain('blocked')
  })

  it('blocker state is "idle" when not dirty', async () => {
    const states: string[] = []
    const router = createMemoryRouter([
      {
        path: '/',
        element: React.createElement(function Host() {
          const b = useUnsavedChangesGuard(false)
          states.push(b.state)
          return null
        }),
      },
      { path: '/other', element: React.createElement('div', null, 'other') },
    ])

    renderHook(() => {}, {
      wrapper: () => React.createElement(RouterProvider, { router }),
    })

    await act(async () => { router.navigate('/other') })

    expect(states).not.toContain('blocked')
  })
})
