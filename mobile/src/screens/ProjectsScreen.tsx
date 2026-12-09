import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from '@react-navigation/native';
import React from 'react';
import { Alert, FlatList, Pressable, Text, TextInput, View } from 'react-native';
import { Banner, Chip, Empty, Header, Screen, VideoThumb } from '../components/ui';
import { useLoad } from '../components/useLoad';
import { api } from '../services/api';
import { useSession } from '../store/session';
import { colors, radius, space } from '../theme';

const TABS = [{ id: 'all', label: 'All' }, { id: 'generated', label: 'Generated' }, { id: 'edited', label: 'Edited' }] as const;

export default function ProjectsScreen({ navigation }: any) {
  const { baseUrl, token } = useSession();
  const [tab, setTab] = React.useState<(typeof TABS)[number]['id']>('all');
  const [q, setQ] = React.useState('');
  const [searching, setSearching] = React.useState(false);
  const list = useLoad(() => (baseUrl && token ? api.videos(tab === 'all' ? undefined : tab) : Promise.resolve([])), [baseUrl, token, tab]);

  useFocusEffect(React.useCallback(() => { void list.reload(); }, [list.reload])); // eslint-disable-line react-hooks/exhaustive-deps

  const items = (list.data ?? []).filter((v) => !q || v.title.toLowerCase().includes(q.toLowerCase()));

  function confirmDelete(id: string) {
    Alert.alert('Delete video?', 'This removes it from the server and cannot be undone.', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Delete', style: 'destructive', onPress: async () => { try { await api.deleteVideo(id); } finally { void list.reload(); } } },
    ]);
  }

  return (
    <Screen>
      <Header title="My Videos" right={<Pressable onPress={() => setSearching(!searching)} accessibilityLabel="Search"><Ionicons name="search" size={24} color="#fff" /></Pressable>} />
      {searching && (
        <TextInput value={q} onChangeText={setQ} placeholder="Search your videos" placeholderTextColor={colors.textFaint} autoFocus
          style={{ marginHorizontal: space.lg, color: '#fff', backgroundColor: colors.glass, borderColor: colors.border, borderWidth: 1, borderRadius: radius.md, padding: space.md }} />
      )}
      <View style={{ flexDirection: 'row', gap: space.sm, justifyContent: 'center', paddingVertical: space.md }}>
        {TABS.map((t) => <Chip key={t.id} label={t.label} selected={tab === t.id} onPress={() => setTab(t.id)} />)}
      </View>
      {list.error && <View style={{ paddingHorizontal: space.lg }}><Banner tone="danger" text={list.error} /></View>}
      <FlatList
        data={items} numColumns={2} keyExtractor={(v) => v.id} refreshing={list.loading} onRefresh={list.reload}
        columnWrapperStyle={{ gap: space.md }} contentContainerStyle={{ padding: space.lg, gap: space.md, paddingBottom: 100 }}
        ListEmptyComponent={list.loading ? undefined : <Empty icon="videocam-outline" text={baseUrl ? 'No videos yet.' : 'Set your server address in Profile to see your videos.'} />}
        renderItem={({ item }) => (
          <View style={{ flex: 1 }}>
            <Pressable onLongPress={() => confirmDelete(item.id)} onPress={() => navigation.navigate('Result', { videoId: item.id })}>
              <VideoThumb video={item} style={{ width: '100%' }} onPress={() => navigation.navigate('Result', { videoId: item.id })} />
            </Pressable>
            <Text numberOfLines={1} style={{ color: colors.textDim, fontSize: 12, marginTop: 4 }}>{item.title || 'Untitled'}</Text>
          </View>
        )}
      />
      <Text style={{ color: colors.textFaint, fontSize: 11, textAlign: 'center', paddingBottom: space.sm }}>Long-press a video to delete it</Text>
    </Screen>
  );
}
