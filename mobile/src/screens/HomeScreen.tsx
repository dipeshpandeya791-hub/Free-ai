import { Ionicons } from '@expo/vector-icons';
import { LinearGradient } from 'expo-linear-gradient';
import React from 'react';
import { Pressable, RefreshControl, ScrollView, Text, View } from 'react-native';
import { useLoad } from '../components/useLoad';
import { Banner, Empty, Glass, GradientButton, Screen, SectionTitle, VideoThumb } from '../components/ui';
import { api } from '../services/api';
import { useSession } from '../store/session';
import { colors, font, gradients, radius, space } from '../theme';

export default function HomeScreen({ navigation }: any) {
  const { baseUrl, ensureAuth, token } = useSession();
  const [authErr, setAuthErr] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (baseUrl && !token) ensureAuth().catch((e) => setAuthErr(e.message));
  }, [baseUrl, token, ensureAuth]);

  const ready = !!baseUrl && !!token;
  const status = useLoad(() => (ready ? api.workersStatus() : Promise.resolve(null)), [ready]);
  const models = useLoad(() => (ready ? api.models() : Promise.resolve([])), [ready]);
  const videos = useLoad(() => (ready ? api.videos() : Promise.resolve([])), [ready]);
  const refresh = () => { void status.reload(); void models.reload(); void videos.reload(); };

  const latest = videos.data?.[0];
  const ws = status.data;

  return (
    <Screen>
      <ScrollView contentContainerStyle={{ padding: space.lg, paddingBottom: 100 }}
        refreshControl={<RefreshControl refreshing={false} onRefresh={refresh} tintColor={colors.cyan} />}>
        <View style={{ alignItems: 'center', marginBottom: space.md }}>
          <Text style={[font.title, { color: colors.cyan, textAlign: 'center' }]}>Free AI Video Studio</Text>
          <Text style={font.small}>Turn your ideas into videos</Text>
        </View>

        {!baseUrl && (
          <Pressable onPress={() => navigation.navigate('Profile')}>
            <Banner tone="info" icon="server-outline" text="Connect to a server to start. Tap here and enter your server address in Profile." />
          </Pressable>
        )}
        {authErr && <Banner tone="danger" text={authErr} />}

        {ready && ws && (
          <View style={{ marginBottom: space.md }}>
            <Banner
              tone={ws.available ? 'info' : 'warning'}
              icon={ws.available ? 'hardware-chip' : 'time-outline'}
              text={ws.available
                ? `${ws.workers_online} free GPU worker${ws.workers_online === 1 ? '' : 's'} online. ${ws.queue_length} job${ws.queue_length === 1 ? '' : 's'} waiting.`
                : ws.message ?? 'No GPU workers available.'}
            />
          </View>
        )}

        <Pressable onPress={() => latest && navigation.navigate('Result', { videoId: latest.id })} disabled={!latest}>
          <LinearGradient colors={gradients.card} style={{ height: 170, borderRadius: radius.lg, borderWidth: 1, borderColor: colors.border, overflow: 'hidden' }}>
            {latest ? <VideoThumb video={latest} style={{ flex: 1, aspectRatio: undefined, borderWidth: 0, borderRadius: 0 }} /> : (
              <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', gap: 6 }}>
                <Ionicons name="film-outline" size={40} color={colors.textFaint} />
                <Text style={font.small}>Your latest video appears here</Text>
              </View>
            )}
          </LinearGradient>
        </Pressable>
        <GradientButton title="Create New Video" icon="sparkles" onPress={() => navigation.navigate('Create')} style={{ marginTop: space.lg }} />

        <SectionTitle title="Quick Access" />
        <View style={{ flexDirection: 'row', gap: space.md }}>
          {[
            { t: 'Text to Video', i: 'text' as const, go: 'Create' },
            { t: 'Image to Video', i: 'image' as const, go: 'Image' },
            { t: 'My Projects', i: 'albums' as const, go: 'Projects' },
          ].map((q) => (
            <Pressable key={q.t} style={{ flex: 1 }} onPress={() => navigation.navigate(q.go)}>
              <Glass style={{ alignItems: 'center', gap: 8, paddingVertical: space.lg }}>
                <Ionicons name={q.i} size={26} color={colors.cyan} />
                <Text style={[font.small, { color: '#fff', textAlign: 'center' }]}>{q.t}</Text>
              </Glass>
            </Pressable>
          ))}
        </View>

        <SectionTitle title="Featured Models" />
        {models.data?.length ? (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.md }}>
            {models.data.map((m) => {
              const usableNow = Object.values(m.available_now ?? {}).some(Boolean);
              return (
                <Glass key={m.id} style={{ width: 150, gap: 4 }}>
                  <Ionicons name="cube-outline" size={22} color={colors.violet} />
                  <Text style={[font.body, { fontWeight: '700' }]}>{m.name}</Text>
                  <Text style={font.small}>v{m.version}</Text>
                  <Text style={[font.small, { color: usableNow ? colors.success : m.enabled ? colors.warning : colors.textFaint }]}>
                    {usableNow ? 'Ready now' : m.enabled ? (m.runnable_tasks.length ? 'No worker free' : 'No workflow yet') : 'Not enabled'}
                  </Text>
                </Glass>
              );
            })}
          </ScrollView>
        ) : <Empty icon="cube-outline" text={models.error ?? 'No models listed yet.'} />}

        <SectionTitle title="Recent Generations" right={<Pressable onPress={() => navigation.navigate('Projects')}><Text style={{ color: colors.cyan }}>See all</Text></Pressable>} />
        {videos.data?.length ? (
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.md }}>
            {videos.data.slice(0, 6).map((v) => (
              <VideoThumb key={v.id} video={v} style={{ width: '30.5%' }} onPress={() => navigation.navigate('Result', { videoId: v.id })} />
            ))}
          </View>
        ) : <Empty icon="videocam-outline" text={videos.error ?? 'No videos yet. Create your first one.'} />}
      </ScrollView>
    </Screen>
  );
}
