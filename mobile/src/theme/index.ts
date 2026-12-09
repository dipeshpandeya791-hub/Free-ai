export const colors = {
  bg: '#070B1F',
  bgAlt: '#0B1233',
  glass: 'rgba(255,255,255,0.06)',
  glassStrong: 'rgba(255,255,255,0.10)',
  border: 'rgba(110,150,255,0.28)',
  borderActive: '#22D3EE',
  text: '#FFFFFF',
  textDim: '#A9B4D6',
  textFaint: '#6B77A0',
  cyan: '#22D3EE',
  blue: '#2F7BFF',
  violet: '#7C4DFF',
  success: '#34D399',
  warning: '#FBBF24',
  danger: '#F87171',
};

export const gradients = {
  background: ['#070B1F', '#0B1236', '#12104A'] as const,
  primary: ['#22D3EE', '#2F7BFF'] as const,
  accent: ['#2F7BFF', '#7C4DFF'] as const,
  card: ['rgba(47,123,255,0.18)', 'rgba(124,77,255,0.14)'] as const,
};

export const radius = { sm: 10, md: 16, lg: 22, pill: 999 };
export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 };
export const font = {
  title: { fontSize: 26, fontWeight: '800' as const, color: colors.text },
  h2: { fontSize: 18, fontWeight: '700' as const, color: colors.text },
  body: { fontSize: 14, color: colors.text },
  small: { fontSize: 12, color: colors.textDim },
};
