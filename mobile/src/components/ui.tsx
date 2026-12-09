import { Ionicons } from '@expo/vector-icons';
import { LinearGradient } from 'expo-linear-gradient';
import React from 'react';
import {
  ActivityIndicator, Image, Pressable, StyleProp, StyleSheet, Text, TextStyle, View, ViewStyle,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, { Circle, Defs, LinearGradient as SvgGradient, Stop } from 'react-native-svg';
import { thumbSource, VideoItem } from '../services/api';
import { colors, font, gradients, radius, space } from '../theme';
import { formatDuration } from '../utils/format';

export function Screen({ children, style }: { children: React.ReactNode; style?: StyleProp<ViewStyle> }) {
  const insets = useSafeAreaInsets();
  return (
    <LinearGradient colors={gradients.background} style={[styles.screen, { paddingTop: insets.top }, style]}>
      {children}
    </LinearGradient>
  );
}

export function Glass({ children, style }: { children: React.ReactNode; style?: StyleProp<ViewStyle> }) {
  return <View style={[styles.glass, style]}>{children}</View>;
}

export function GradientButton({
  title, onPress, icon, disabled, loading, variant = 'primary', style,
}: {
  title: string; onPress: () => void; icon?: keyof typeof Ionicons.glyphMap; disabled?: boolean;
  loading?: boolean; variant?: 'primary' | 'accent' | 'ghost'; style?: StyleProp<ViewStyle>;
}) {
  const off = disabled || loading;
  const inner = (
    <View style={styles.btnInner}>
      {loading ? <ActivityIndicator color="#fff" /> : icon ? <Ionicons name={icon} size={18} color="#fff" /> : null}
      <Text style={styles.btnText}>{title}</Text>
    </View>
  );
  return (
    <Pressable onPress={onPress} disabled={off} accessibilityRole="button" accessibilityLabel={title}
      style={({ pressed }) => [{ opacity: off ? 0.45 : pressed ? 0.85 : 1 }, style]}>
      {variant === 'ghost' ? (
        <View style={[styles.btn, styles.ghost]}>{inner}</View>
      ) : (
        <LinearGradient colors={variant === 'accent' ? gradients.accent : gradients.primary} start={{ x: 0, y: 0 }}
          end={{ x: 1, y: 1 }} style={styles.btn}>
          {inner}
        </LinearGradient>
      )}
    </Pressable>
  );
}

export function Chip({
  label, selected, onPress, disabled, style,
}: { label: string; selected?: boolean; onPress: () => void; disabled?: boolean; style?: StyleProp<ViewStyle> }) {
  return (
    <Pressable onPress={onPress} disabled={disabled} accessibilityRole="button" accessibilityState={{ selected, disabled }}
      style={[styles.chip, selected && styles.chipOn, disabled && { opacity: 0.35 }, style]}>
      <Text style={[styles.chipText, selected && { color: '#fff' }]}>{label}</Text>
    </Pressable>
  );
}

export function SectionTitle({ title, right }: { title: string; right?: React.ReactNode }) {
  return (
    <View style={styles.sectionRow}>
      <Text style={font.h2}>{title}</Text>
      {right}
    </View>
  );
}

export function Banner({ text, tone = 'warning', icon }: { text: string; tone?: 'warning' | 'danger' | 'info'; icon?: keyof typeof Ionicons.glyphMap }) {
  const c = tone === 'danger' ? colors.danger : tone === 'info' ? colors.cyan : colors.warning;
  return (
    <View style={[styles.banner, { borderColor: c }]}>
      <Ionicons name={icon ?? 'information-circle'} size={18} color={c} />
      <Text style={[font.small, { color: colors.text, flex: 1 }]}>{text}</Text>
    </View>
  );
}

export function ProgressRing({ percent, size = 150 }: { percent: number; size?: number }) {
  const stroke = 10;
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const p = Math.min(100, Math.max(0, percent));
  return (
    <View style={{ width: size, height: size, alignItems: 'center', justifyContent: 'center' }}>
      <Svg width={size} height={size} style={StyleSheet.absoluteFill}>
        <Defs>
          <SvgGradient id="g" x1="0" y1="0" x2="1" y2="1">
            <Stop offset="0" stopColor={colors.cyan} />
            <Stop offset="1" stopColor={colors.violet} />
          </SvgGradient>
        </Defs>
        <Circle cx={size / 2} cy={size / 2} r={r} stroke="rgba(255,255,255,0.1)" strokeWidth={stroke} fill="none" />
        <Circle cx={size / 2} cy={size / 2} r={r} stroke="url(#g)" strokeWidth={stroke} fill="none" strokeLinecap="round"
          strokeDasharray={`${c} ${c}`} strokeDashoffset={c * (1 - p / 100)} rotation="-90" origin={`${size / 2}, ${size / 2}`} />
      </Svg>
      <Text style={{ color: '#fff', fontSize: 34, fontWeight: '800' }}>{Math.round(p)}%</Text>
    </View>
  );
}

export function VideoThumb({ video, style, onPress }: { video: VideoItem; style?: StyleProp<ViewStyle>; onPress?: () => void }) {
  const [failed, setFailed] = React.useState(false);
  return (
    <Pressable onPress={onPress} style={[styles.thumb, style]} accessibilityRole="button" accessibilityLabel={`Video ${video.title}`}>
      {failed ? (
        <View style={[StyleSheet.absoluteFill, styles.thumbFallback]}>
          <Ionicons name="film" size={28} color={colors.textFaint} />
        </View>
      ) : (
        <Image source={thumbSource(video.id)} style={StyleSheet.absoluteFill} resizeMode="cover" onError={() => setFailed(true)} />
      )}
      <View style={styles.thumbBadge}>
        <Text style={styles.thumbBadgeText}>{formatDuration(video.duration)}</Text>
      </View>
    </Pressable>
  );
}

export function Header({ title, onBack, right }: { title: string; onBack?: () => void; right?: React.ReactNode }) {
  return (
    <View style={styles.header}>
      {onBack ? (
        <Pressable onPress={onBack} hitSlop={12} accessibilityRole="button" accessibilityLabel="Back">
          <Ionicons name="chevron-back" size={26} color="#fff" />
        </Pressable>
      ) : <View style={{ width: 26 }} />}
      <Text style={[font.h2, { flex: 1, textAlign: 'center' }]} numberOfLines={1}>{title}</Text>
      <View style={{ width: 26, alignItems: 'flex-end' }}>{right}</View>
    </View>
  );
}

export function Empty({ icon, text }: { icon: keyof typeof Ionicons.glyphMap; text: string }) {
  return (
    <View style={{ alignItems: 'center', padding: space.xl, gap: space.sm }}>
      <Ionicons name={icon} size={36} color={colors.textFaint} />
      <Text style={[font.small, { textAlign: 'center' }]}>{text}</Text>
    </View>
  );
}

export const labelStyle: TextStyle = { ...font.h2, fontSize: 15, marginBottom: space.sm, marginTop: space.lg };

const styles = StyleSheet.create({
  screen: { flex: 1 },
  glass: { backgroundColor: colors.glass, borderColor: colors.border, borderWidth: 1, borderRadius: radius.md, padding: space.lg },
  btn: { borderRadius: radius.pill, paddingVertical: 15, alignItems: 'center', justifyContent: 'center' },
  ghost: { borderWidth: 1, borderColor: colors.border, backgroundColor: colors.glass },
  btnInner: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  btnText: { color: '#fff', fontSize: 16, fontWeight: '700' },
  chip: { paddingHorizontal: 16, paddingVertical: 10, borderRadius: radius.sm, backgroundColor: colors.glass, borderWidth: 1, borderColor: colors.border, minWidth: 52, alignItems: 'center' },
  chipOn: { backgroundColor: 'rgba(47,123,255,0.45)', borderColor: colors.borderActive },
  chipText: { color: colors.textDim, fontWeight: '600', fontSize: 14 },
  sectionRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: space.xl, marginBottom: space.md },
  banner: { flexDirection: 'row', gap: 8, alignItems: 'center', borderWidth: 1, borderRadius: radius.md, padding: space.md, backgroundColor: colors.glass },
  thumb: { aspectRatio: 1, borderRadius: radius.md, overflow: 'hidden', backgroundColor: colors.bgAlt, borderWidth: 1, borderColor: colors.border },
  thumbFallback: { alignItems: 'center', justifyContent: 'center' },
  thumbBadge: { position: 'absolute', left: 8, bottom: 8, backgroundColor: 'rgba(0,0,0,0.55)', borderRadius: 6, paddingHorizontal: 6, paddingVertical: 2 },
  thumbBadgeText: { color: '#fff', fontSize: 11, fontWeight: '700' },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: space.lg, paddingVertical: space.md, gap: space.sm },
});
