import { Ionicons } from '@expo/vector-icons';
import React from 'react';
import { ScrollView, Text, View } from 'react-native';
import { ModelInfo, Task } from '../services/api';
import { useCreate } from '../store/create';
import { colors, font, space } from '../theme';
import { clipCount, supportedAspects } from '../utils/format';
import { Banner, Chip, labelStyle } from './ui';

export const STYLES: { id: string; label: string; icon: keyof typeof Ionicons.glyphMap }[] = [
  { id: 'cinematic', label: 'Cinematic', icon: 'film' },
  { id: 'realistic', label: 'Realistic', icon: 'camera' },
  { id: '3d_cartoon', label: '3D Cartoon', icon: 'happy' },
  { id: 'anime', label: 'Anime', icon: 'sparkles' },
  { id: 'fantasy', label: 'Fantasy', icon: 'color-wand' },
  { id: 'documentary', label: 'Documentary', icon: 'videocam' },
  { id: 'sci_fi', label: 'Sci-Fi', icon: 'planet' },
];

const DURATIONS = [5, 10, 15, 30, 60];
const QUALITIES = [{ id: 'fast', label: 'Fast' }, { id: 'balanced', label: 'Balanced' }, { id: 'high', label: 'High Quality' }];
const ASPECT_ICON: Record<string, keyof typeof Ionicons.glyphMap> = {
  '9:16': 'phone-portrait-outline', '16:9': 'tablet-landscape-outline', '1:1': 'square-outline',
};

/** Model, duration, aspect and quality pickers. Only options the chosen model supports are enabled. */
export function SettingsPicker({
  task, models, showStyle, durations = DURATIONS,
}: { task: Task; models: ModelInfo[]; showStyle?: boolean; durations?: number[] }) {
  const f = useCreate();
  const usable = models.filter((m) => m.enabled && m.runnable_tasks.includes(task));
  const model = usable.find((m) => m.id === f.modelId) ?? usable[0];

  React.useEffect(() => {
    if (model && f.modelId !== model.id) f.set({ modelId: model.id });
  }, [model?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const aspects = model ? supportedAspects(model.resolutions) : [];
  React.useEffect(() => {
    if (aspects.length && !aspects.includes(f.aspect as any)) f.set({ aspect: aspects[0] });
  }, [model?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!usable.length) {
    return (
      <View style={{ marginTop: space.lg }}>
        <Banner tone="warning" text="No video model is enabled on this server yet. The server administrator must enable one (FREEAI_ENABLED_MODELS) after checking its license." />
      </View>
    );
  }

  return (
    <View>
      {usable.length > 1 && (
        <>
          <Text style={labelStyle}>Model</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }}>
            {usable.map((m) => (
              <Chip key={m.id} label={m.name} selected={m.id === model?.id} onPress={() => f.set({ modelId: m.id })} />
            ))}
          </ScrollView>
        </>
      )}
      {model && !model.available_now?.[task] && (
        <View style={{ marginTop: space.md }}>
          <Banner tone="warning" icon="hardware-chip-outline" text={`No free GPU worker can run ${model.name} right now. You can still queue the job and retry when one is available.`} />
        </View>
      )}

      {showStyle && (
        <>
          <Text style={labelStyle}>Style Preset</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }}>
            {STYLES.map((s) => (
              <Chip key={s.id} label={s.label} selected={f.style === s.id} onPress={() => f.set({ style: s.id })} />
            ))}
          </ScrollView>
        </>
      )}

      <Text style={labelStyle}>Video Duration</Text>
      <View style={{ flexDirection: 'row', gap: space.sm, flexWrap: 'wrap' }}>
        {durations.map((d) => (
          <Chip key={d} label={`${d}s`} selected={f.duration === d} onPress={() => f.set({ duration: d })} />
        ))}
      </View>
      {model && f.duration > model.max_clip_seconds && (
        <Text style={[font.small, { marginTop: space.sm }]}>
          {model.name} makes up to {model.max_clip_seconds}s per clip, so this video is built from {clipCount(f.duration, model.max_clip_seconds)} clips merged together.
        </Text>
      )}

      <Text style={labelStyle}>Aspect Ratio</Text>
      <View style={{ flexDirection: 'row', gap: space.sm }}>
        {aspects.map((a) => (
          <Chip key={a} label={a} selected={f.aspect === a} onPress={() => f.set({ aspect: a })} />
        ))}
      </View>

      <Text style={labelStyle}>Quality</Text>
      <View style={{ flexDirection: 'row', gap: space.sm }}>
        {QUALITIES.map((q) => (
          <Chip key={q.id} label={q.label} selected={f.quality === q.id} onPress={() => f.set({ quality: q.id })} />
        ))}
      </View>
      <Text style={[font.small, { marginTop: space.sm, color: colors.textFaint }]}>
        Higher quality takes longer and needs a stronger GPU. Free workers are shared, so a queue is normal.
      </Text>
    </View>
  );
}
