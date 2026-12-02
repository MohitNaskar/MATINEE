/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        cream: '#F3EAD3',
        ticket: '#EBDFC0',
        ink: '#2A3014',
        muted: '#5C5F3F',
        olive: '#55622A',
        bougainvillea: '#B3225C',
        sage: '#B9C48F',
        blush: '#EFB6C8',
        sand: '#D8CBA5',
      },
      fontFamily: {
        archivo: ['Archivo', 'sans-serif'],
        mono: ['"DM Mono"', 'monospace'],
      },
      borderRadius: {
        DEFAULT: '0',
        none: '0',
        sm: '0',
        md: '0',
        lg: '0',
        xl: '0',
        '2xl': '0',
        full: '0',
      },
      boxShadow: {
        none: 'none',
      },
    },
  },
  plugins: [],
}
