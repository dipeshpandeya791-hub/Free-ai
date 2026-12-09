import { Ionicons } from '@expo/vector-icons';
import React from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import { Player, usePlayer } from '../components/Player';
import { TrimBar } from '../components/TrimBar';
import { Banner, Glass, GradientButton, Header, Screen, VideoThumb } from '../components/ui';
import { useLoad } from '../components/useLoad';
import { api, ApiError } from '../services/api';
import { saveToGallery } from '../services/media';
import { colors, font, space } from '../theme';
import { formatDuration } from '../utils/format';

type Tool = 'trim' | 'merge';

export default function EditorScreen({ route, navigation }: any) {
  const { videoId } = route.params as { videoId: string };
  const { player, currentTime } = usePlayer(videoId);
  const video = useLoad(() => api.video(videoId), [videoId]);
  const others = useLoad(() => api.videos(), []);
  const [tool, setTool] = React.useState<Tool>('trim');
  const [range, setRange] = React.useState<[number, number]>([0, 1]);
  const [picked, setPicked] = React.useState<string[]>([]);
  const [busy, setBusy] = React.useState(false);
  const [msg, setMsg] = React.useState<{ text: string; tone: 'info' | 'danger' } | null>(null);

  const dur = video.data?.duration ?? 0;
  const startS = range[0] * dur;
  const endS = range[1] * dur;

  async function run(fn: () => Promise<void>) {
    setBusy(true); setMsg(null);
    try { await fn(); } catch (e) { setMsg({ text: e instanceof ApiError || e instanceof Error ? e.message : 'Failed', tone: 'danger' }); } finally { setBusy(false); }
  }

  const applyTrim = () => run(async () => {
    const v = await api.trimVideo(videoId, Number(startS.toFixed(2)), Number(endS.toFixed(2)));
    navigation.replace('Editor', { videoId: v.id });
  });
  const applyMerge = () => run(async () => {
    const v = await api.mergeVideos([videoId, ...picked], 'Merged video');
    navigation.replace('Editor', { videoId: v.id });
  });
  const exportVideo = () => run(async () => { await saveToGallery(videoId); setMsg({ text: 'Exported to your gallery as MP4.', tone: 'info' }); });

  const tools: { id: string; label: string; icon: keyof typeof Ionicons.glyphMap; live?: Tool }[] = [
    { id: 'trim', label: 'Trim', icon: 'cut', live: 'trim' },
    { id: 'merge', label: 'Merge', icon: 'copy-outline', live: 'merge' },
    { id: 'music', label: 'Music', icon: 'musical-notes' },
    { id: 'subtitle', label: 'Subtitle', icon: 'text' },
    { id: 'more', label: 'More', icon: 'ellipsis-horizontal' },
  ];

  return (
    <Screen>
      <Header title="Video Editor" onBack={() => navigation.goBack()} />
      <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.md, paddingBottom: 60 }}>
        <Player player={player} height={220} />
        <Text style={font.small}>{formatDuration(currentTime ?? 0)} / {formatDuration(dur)}</Text>

        <Glass style={{ flexDirection: 'row', justifyContent: 'space-around', paddingVertical: space.md }}>
          {tools.map((t) => (
            <Pressable key={t.id} disabled={!t.live} onPress={() => t.live && setTool(t.live)} style={{ alignItems: 'center', gap: 4, opacity: t.live ? 1 : 0.35 }}
              accessibilityRole="button" accessibilityState={{ disabled: !t.live, selected: tool === t.live }}>
              <Ionicons name={t.icon} size={24} color={tool === t.live ? colors.cyan : '#fff'} />
              <Text style={[font.small, tool === t.live && { color: colors.cyan }]}>{t.label}</Text>
              {!t.live && <Text style={{ color: colors.textFaint, fontSize: 9 }}>Soon</Text>}
            </Pressable>
          ))}
        </Glass>

        {tool === 'trim' && video.data && (
          <View style={{ gap: space.sm }}>
            <TrimBar start={range[0]} end={range[1]} position={dur ? (currentTime ?? 0) / dur : 0} onChange={(s, e) => setRange([s, e])} />
            <Text style={[font.small, { textAlign: 'center' }]}>Keep {formatDuration(startS)} to {formatDuration(endS)} ({(endS - startS).toFixed(1)}s)</Text>
            <GradientButton title="Apply Trim" icon="cut" variant="accent" loading={busy} disabled={endS - startS < 0.5} onPress={applyTrim} />
            <Text style={[font.small, { color: colors.textFaint }]}>Trimming creates a new video. The original stays in your projects.</Text>
          </View>
        )}

        {tool === 'merge' && (
          <View style={{ gap: space.sm }}>
            <Text style={font.small}>Pick videos to append after this one, in the order you tap them.</Text>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
              {(others.data ?? []).filter((v) => v.id !== videoId).map((v) => {
                const idx = picked.indexOf(v.id);
                return (
                  <View key={v.id} style={{ width: '30%' }}>
                    <VideoThumb video={v} style={{ width: '100%', borderColor: idx >= 0 ? colors.cyan : colors.border }}
                      onPress={() => setPicked(idx >= 0 ? picked.filter((x) => x !== v.id) : [...picked, v.id])} />
                    {idx >= 0 && <Text style={{ position: 'absolute', top: 6, right: 8, color: colors.cyan, fontWeight: '800' }}>{idx + 1}</Text>}
                  </View>
                );
              })}
            </View>
            <GradientButton title={`Merge ${picked.length + 1} videos`} icon="copy" variant="accent" loading={busy} disabled={!picked.length} onPress={applyMerge} />
          </View>
        )}

        {msg && <Banner tone={msg.tone} text={msg.text} />}
        <GradientButton title="Export Video" icon="download" loading={busy} onPress={exportVideo} />
      </ScrollView>
    </Screen>
  );
}
