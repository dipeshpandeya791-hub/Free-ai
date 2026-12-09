import React from 'react';
import { ScrollView, Text, View } from 'react-native';
import { Player, usePlayer } from '../components/Player';
import { Banner, GradientButton, Header, Screen } from '../components/ui';
import { useLoad } from '../components/useLoad';
import { api } from '../services/api';
import { saveToGallery, shareVideo } from '../services/media';
import { useCreate } from '../store/create';
import { font, space } from '../theme';
import { formatDuration } from '../utils/format';

export default function ResultScreen({ route, navigation }: any) {
  const { videoId } = route.params as { videoId: string };
  const { player, status } = usePlayer(videoId);
  const video = useLoad(() => api.video(videoId), [videoId]);
  const reset = useCreate((s) => s.reset);
  const [msg, setMsg] = React.useState<{ text: string; tone: 'info' | 'danger' } | null>(null);
  const [busy, setBusy] = React.useState<string | null>(null);

  async function run(name: string, fn: () => Promise<void>, done: string) {
    setBusy(name); setMsg(null);
    try { await fn(); setMsg({ text: done, tone: 'info' }); }
    catch (e) { setMsg({ text: e instanceof Error ? e.message : 'Failed', tone: 'danger' }); }
    finally { setBusy(null); }
  }

  const back = () => (navigation.canGoBack() ? navigation.goBack() : navigation.replace('Main'));

  return (
    <Screen>
      <Header title="Your Video is Ready!" onBack={back} />
      <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.md, paddingBottom: 60 }}>
        <Player player={player} height={260} />
        {status === 'error' && <Banner tone="danger" text="The video could not be played. The file may have been removed from the server." />}
        {video.data && <Text style={[font.small, { textAlign: 'center' }]}>{formatDuration(video.data.duration)} · {video.data.resolution} · MP4 (H.264)</Text>}
        {msg && <Banner tone={msg.tone} text={msg.text} />}
        <GradientButton title="Download MP4" icon="download" loading={busy === 'dl'} onPress={() => run('dl', () => saveToGallery(videoId), 'Saved to your gallery.')} />
        <GradientButton title="Share" icon="share-social" variant="accent" loading={busy === 'sh'} onPress={() => run('sh', () => shareVideo(videoId), 'Shared.')} />
        <GradientButton title="Watch in Editor" icon="cut" variant="ghost" onPress={() => navigation.navigate('Editor', { videoId })} />
        <GradientButton title="Generate Another Video" icon="refresh" variant="ghost" onPress={() => { reset(); navigation.navigate('Main'); }} />
        <View />
      </ScrollView>
    </Screen>
  );
}
