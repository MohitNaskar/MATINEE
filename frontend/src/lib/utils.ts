import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

const POSTER_COLORS = [
  '#55622A',
  '#B3225C',
  '#B9C48F',
  '#EFB6C8',
  '#D8CBA5',
  '#2A3014',
  '#5C5F3F',
]

export function posterColor(id: string | number): string {
  const idx = typeof id === 'number' ? id : id.split('').reduce((a, c) => a + c.charCodeAt(0), 0)
  return POSTER_COLORS[idx % POSTER_COLORS.length]
}

export function posterTextColor(bg: string): string {
  const dark = ['#55622A', '#2A3014', '#5C5F3F', '#B3225C']
  return dark.includes(bg) ? '#F3EAD3' : '#2A3014'
}
