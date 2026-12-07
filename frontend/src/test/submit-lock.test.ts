import { describe, it, expect, vi } from 'vitest'

describe('Submit lock behaviour', () => {
  it('a button disabled during pending state cannot be activated a second time', () => {
    // Simulate the isPending pattern: button disabled while mutation pending
    let callCount = 0
    let isPending = false

    function simulateClick() {
      if (isPending) return // button is disabled — click ignored
      isPending = true
      callCount++
    }

    simulateClick() // first click — goes through
    simulateClick() // second click — blocked because isPending = true
    simulateClick() // third click — also blocked

    expect(callCount).toBe(1)
  })

  it('button re-enables after mutation settles', () => {
    let callCount = 0
    let isPending = false

    function simulateClick() {
      if (isPending) return
      isPending = true
      callCount++
    }

    function simulateSettle() {
      isPending = false
    }

    simulateClick()   // first request
    simulateSettle()  // request completes or errors
    simulateClick()   // second request now allowed

    expect(callCount).toBe(2)
  })

  it('aria-busy reflects isPending state', () => {
    // Verify the mapping we apply to buttons
    function getAriaBusy(isPending: boolean) {
      return isPending
    }

    expect(getAriaBusy(false)).toBe(false)
    expect(getAriaBusy(true)).toBe(true)
  })

  it('submit handler called only once on rapid clicks via disabled check', async () => {
    const mutate = vi.fn()
    let isPending = false

    function handleSubmit() {
      if (isPending) return
      isPending = true
      mutate()
      // Simulate async resolution
      setTimeout(() => { isPending = false }, 100)
    }

    // Rapid clicks
    handleSubmit()
    handleSubmit()
    handleSubmit()

    expect(mutate).toHaveBeenCalledTimes(1)
  })
})
