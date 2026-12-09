import React from 'react';
import { PanResponder, StyleSheet, View } from 'react-native';
import { colors } from '../theme';

const HANDLE = 22;

/** Two-handle range selector. Values are fractions 0..1 of the video length. */
export function TrimBar({
  start, end, position, onChange, minGap = 0.02,
}: { start: number; end: number; position: number; onChange: (s: number, e: number) => void; minGap?: number }) {
  const width = React.useRef(1);
  const cur = React.useRef({ start, end });
  cur.current = { start, end };
  const base = React.useRef({ start, end });

  const make = (which: 'start' | 'end') =>
    PanResponder.create({
      onStartShouldSetPanResponder: () => true,
      onPanResponderGrant: () => { base.current = { ...cur.current }; },
      onPanResponderMove: (_e, g) => {
        const d = g.dx / Math.max(1, width.current - HANDLE);
        if (which === 'start') {
          onChange(Math.min(Math.max(0, base.current.start + d), base.current.end - minGap), base.current.end);
        } else {
          onChange(base.current.start, Math.max(Math.min(1, base.current.end + d), base.current.start + minGap));
        }
      },
    });
  const startPan = React.useMemo(() => make('start'), []); // eslint-disable-line react-hooks/exhaustive-deps
  const endPan = React.useMemo(() => make('end'), []); // eslint-disable-line react-hooks/exhaustive-deps

  const [w, setW] = React.useState(1);
  const px = (f: number) => f * Math.max(0, w - HANDLE);
  return (
    <View style={styles.track} onLayout={(e) => { width.current = e.nativeEvent.layout.width; setW(e.nativeEvent.layout.width); }}>
      <View style={styles.bar} />
      <View style={[styles.selected, { left: px(start) + HANDLE / 2, width: px(end) - px(start) }]} />
      <View style={[styles.playhead, { left: px(position) + HANDLE / 2 }]} />
      <View {...startPan.panHandlers} accessibilityLabel="Trim start" style={[styles.handle, { left: px(start) }]} />
      <View {...endPan.panHandlers} accessibilityLabel="Trim end" style={[styles.handle, { left: px(end) }]} />
    </View>
  );
}

const styles = StyleSheet.create({
  track: { height: 56, justifyContent: 'center' },
  bar: { position: 'absolute', left: 0, right: 0, height: 36, borderRadius: 8, backgroundColor: 'rgba(255,255,255,0.08)', borderWidth: 1, borderColor: colors.border },
  selected: { position: 'absolute', height: 36, backgroundColor: 'rgba(34,211,238,0.28)', borderColor: colors.cyan, borderWidth: 1.5, borderRadius: 8 },
  playhead: { position: 'absolute', width: 2, height: 52, backgroundColor: '#fff', borderRadius: 1 },
  handle: { position: 'absolute', width: HANDLE, height: 48, borderRadius: 6, backgroundColor: colors.cyan, borderWidth: 2, borderColor: '#fff' },
});
