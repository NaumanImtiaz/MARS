/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        canvas: '#131722',
        panel: '#1e222d',
        panelAlt: '#202631',
        border: '#2a2e39',
        accent: '#26a69a',
        accentSoft: '#5fe3d1',
        danger: '#ef5350',
        dangerSoft: '#ff7a7a',
        textPrimary: '#e6edf7',
        textSecondary: '#8a96a8',
      },
      boxShadow: {
        panel: '0 18px 38px rgba(12, 17, 26, 0.52)',
        glow: '0 0 24px rgba(38, 166, 154, 0.24)',
        dangerGlow: '0 0 20px rgba(239, 83, 80, 0.22)',
      },
      backdropBlur: {
        xs: '2px',
      },
      fontFamily: {
        sans: ['Inter', 'Segoe UI', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
