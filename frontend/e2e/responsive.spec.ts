/**
 * Responsive layout e2e tests.
 *
 * Verifies two things for every route at multiple viewport widths:
 * 1. No horizontal overflow (document.scrollWidth <= clientWidth).
 * 2. The mobile hamburger button and desktop links appear at the right breakpoints.
 *
 * Also tests the mobile menu: opens, shows all links, traps focus,
 * closes on Escape and on link click, restores focus, locks body scroll.
 *
 * Screenshots are saved to e2e/screenshots/ at 360 and 1280px wide (git-ignored).
 */
import { test, expect, type Page } from '@playwright/test'
import { fileURLToPath } from 'url'
import path from 'path'
import fs from 'fs'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)

// Routes under the full layout (NavBar variant="app" or "landing")
const PUBLIC_ROUTES = ['/', '/login', '/signup', '/terms', '/privacy', '/contact', '/how-it-works']
// Routes that require auth (mock API signs in automatically via VITE_USE_MOCK=true)
const AUTH_ROUTES = ['/dashboard', '/movie/1', '/ratings', '/watchlist', '/settings']

const ALL_ROUTES = [...PUBLIC_ROUTES, ...AUTH_ROUTES]

// Routes that render the app-variant NavBar (hamburger applies)
const APP_NAV_ROUTES = AUTH_ROUTES

const WIDTHS = [320, 360, 390, 430, 768, 1024, 1280]
const SCREENSHOT_WIDTHS = [360, 1280]

/** Returns true if the page has horizontal overflow. */
async function hasHorizontalOverflow(page: Page): Promise<boolean> {
  return page.evaluate(() => {
    return document.documentElement.scrollWidth > document.documentElement.clientWidth
  })
}

/** Returns scrollWidth and clientWidth for reporting. */
async function getScrollMetrics(page: Page) {
  return page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
  }))
}

/** Wait for the route to be stable (no pending navigation). */
async function waitForStable(page: Page) {
  await page.waitForLoadState('domcontentloaded')
  // Give React a tick to hydrate
  await page.waitForTimeout(200)
}

const screenshotDir = path.join(__dirname, 'screenshots')
if (!fs.existsSync(screenshotDir)) {
  fs.mkdirSync(screenshotDir, { recursive: true })
}

// ---------------------------------------------------------------------------
// 1. No horizontal overflow at any viewport width
// ---------------------------------------------------------------------------
for (const route of ALL_ROUTES) {
  for (const width of WIDTHS) {
    test(`no overflow: ${route} @ ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 })
      await page.goto(route)
      await waitForStable(page)

      // Close any mobile menu that might be open (shouldn't be, but be safe)
      const overflow = await hasHorizontalOverflow(page)
      if (overflow) {
        const metrics = await getScrollMetrics(page)
        throw new Error(
          `Horizontal overflow on ${route} @ ${width}px: scrollWidth=${metrics.scrollWidth}, clientWidth=${metrics.clientWidth}`
        )
      }
    })
  }
}

// ---------------------------------------------------------------------------
// 2. Hamburger visible below lg (1024px); desktop links hidden
//    Desktop links visible at 1024+; hamburger hidden
// ---------------------------------------------------------------------------
for (const route of APP_NAV_ROUTES) {
  test(`hamburger visible below lg: ${route} @ 390px`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto(route)
    await waitForStable(page)

    const hamburger = page.getByRole('button', { name: /open menu|close menu/i })
    await expect(hamburger).toBeVisible()

    // Desktop links should not be visible
    const desktopProgramme = page.locator('.hidden.lg\\:flex a[href="/dashboard"]').first()
    await expect(desktopProgramme).toBeHidden()
  })

  test(`desktop links visible at 1280px, no hamburger: ${route}`, async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 })
    await page.goto(route)
    await waitForStable(page)

    // Desktop nav links should be visible
    const desktopLinks = page.locator('.hidden.lg\\:flex').first()
    await expect(desktopLinks).toBeVisible()

    // Hamburger should not be visible at desktop width
    const hamburger = page.getByRole('button', { name: /open menu|close menu/i })
    await expect(hamburger).not.toBeVisible()
  })
}

// ---------------------------------------------------------------------------
// 3. Mobile menu: open/close/focus/scroll behaviour (tested on /dashboard)
// ---------------------------------------------------------------------------
test.describe('Mobile menu', () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto('/dashboard')
    await waitForStable(page)
  })

  test('opens on hamburger click', async ({ page }) => {
    const hamburger = page.getByRole('button', { name: /open menu/i })
    await hamburger.click()
    const menu = page.getByRole('dialog', { name: /navigation/i })
    await expect(menu).toBeVisible()
  })

  test('shows all nav links when open', async ({ page }) => {
    await page.getByRole('button', { name: /open menu/i }).click()
    const menu = page.getByRole('dialog', { name: /navigation/i })
    await expect(menu.getByRole('link', { name: /programme/i })).toBeVisible()
    await expect(menu.getByRole('link', { name: /my ratings/i })).toBeVisible()
    await expect(menu.getByRole('link', { name: /watchlist/i })).toBeVisible()
    await expect(menu.getByRole('link', { name: /profile settings/i })).toBeVisible()
    await expect(menu.getByRole('button', { name: /sign out/i })).toBeVisible()
  })

  test('closes on Escape key', async ({ page }) => {
    await page.getByRole('button', { name: /open menu/i }).click()
    await page.keyboard.press('Escape')
    await expect(page.getByRole('dialog', { name: /navigation/i })).not.toBeVisible()
  })

  test('closes on link click and navigates', async ({ page }) => {
    await page.getByRole('button', { name: /open menu/i }).click()
    await page.getByRole('dialog', { name: /navigation/i }).getByRole('link', { name: /my ratings/i }).click()
    await expect(page.getByRole('dialog', { name: /navigation/i })).not.toBeVisible()
    await expect(page).toHaveURL('/ratings')
  })

  test('restores focus to hamburger button after Escape', async ({ page }) => {
    await page.bringToFront()
    const hamburger = page.getByRole('button', { name: /open menu/i })
    await hamburger.click()
    await page.keyboard.press('Escape')
    // After close the trigger should receive focus.
    // Use evaluate because toBeFocused() requires the page to be "active" in
    // the OS sense, which is unreliable in headless mode.
    await expect(async () => {
      const label = await page.evaluate(() => document.activeElement?.getAttribute('aria-label') ?? '')
      expect(label).toMatch(/open menu|close menu/i)
    }).toPass({ timeout: 5000 })
  })

  test('locks body scroll when open, restores when closed', async ({ page }) => {
    await page.getByRole('button', { name: /open menu/i }).click()
    const overflow = await page.evaluate(() => document.body.style.overflow)
    expect(overflow).toBe('hidden')

    await page.keyboard.press('Escape')
    const overflowAfter = await page.evaluate(() => document.body.style.overflow)
    expect(overflowAfter).toBe('')
  })

  test('button aria-label changes between open and closed', async ({ page }) => {
    const btn = page.getByRole('button', { name: /open menu/i })
    await expect(btn).toHaveAttribute('aria-expanded', 'false')
    await btn.click()
    await expect(page.getByRole('button', { name: /close menu/i })).toHaveAttribute('aria-expanded', 'true')
  })
})

// ---------------------------------------------------------------------------
// 4. Screenshots at 360 and 1280px for each route
// ---------------------------------------------------------------------------
for (const route of ALL_ROUTES) {
  for (const width of SCREENSHOT_WIDTHS) {
    test(`screenshot: ${route} @ ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 })
      await page.goto(route)
      await waitForStable(page)

      const safeName = route.replace(/\//g, '_').replace(/^_/, '') || 'home'
      await page.screenshot({
        path: path.join(screenshotDir, `${safeName}_${width}.png`),
        fullPage: true,
      })
    })
  }
}
