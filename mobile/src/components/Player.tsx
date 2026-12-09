import { useEvent } from 'expo';
import { VideoView, useVideoPlayer } from 'expo-video';
import React from 'react';
import { StyleSheet, View } from 'react-native';
import { videoFileSource } from '../services/api';
import { colors, radius } from '../theme';

export function usePlayer(videoId: string) {
  const src = React.useMemo(() => videoFileSource(videoId), [videoId]);
  const player = useVideoPlayer(src, (p) => { p.timeUpdateEventInterval = 0.25; });
  const { currentTime } = useEvent(player, 'timeUpdate', { currentTime: player.currentTime } as any);
  const { status } = useEvent(player, 'statusChange', { status: player.status } as any);
  return { player, currentTime: currentTime as number, status: status as string };
}

export function Player({ player, height = 240 }: { player: ReturnType<typeof useVideoPlayer>; height?: number }) {
  return (
    <View style={[styles.box, { height }]}>
      <VideoView player={player} style={StyleSheet.absoluteFill} contentFit="contain" nativeControls />
    </View>
  );
}

const styles = StyleSheet.create({
  box: { borderRadius: radius.lg, overflow: 'hidden', backgroundColor: '#000', borderWidth: 1, borderColor: colors.border },
});
