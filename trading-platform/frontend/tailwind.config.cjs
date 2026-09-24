module.exports = {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: { extend: {
    colors: { ink: '#0b1014', panel: '#111a1f', line: '#26343b', mint: '#9de4bd', amber: '#e8bf76', muted: '#82919a' },
    fontFamily: { sans: ['DM Sans', 'sans-serif'], mono: ['IBM Plex Mono', 'monospace'] },
  } },
  plugins: [],
}
