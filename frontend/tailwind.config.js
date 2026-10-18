/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#f0f5ff',
          100: '#e0ebff',
          200: '#c7dbfe',
          300: '#a4c3fd',
          400: '#7ba2fa',
          500: '#537ff5',
          600: '#385eeb',
          700: '#2a48d8',
          800: '#263bae',
          900: '#233589',
        },
        curiosity: {
          purple: '#6C5CE7',
          mint: '#00B894',
          sun: '#FDCB6E',
          sky: '#0984E3',
          coral: '#FF7675',
          softBg: '#F8FAFC',
        }
      },
      fontFamily: {
        sans: ['Plus Jakarta Sans', 'Inter', 'system-ui', 'sans-serif'],
      },
      borderRadius: {
        '2xl': '1rem',
        '3xl': '1.5rem',
        '4xl': '2rem',
      }
    },
  },
  plugins: [],
}
