import React from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, Text, TextInput, View } from 'react-native';
import { SettingsPicker } from '../components/GenerationForm';
import { Banner, GradientButton, Header, Screen, labelStyle } from '../components/ui';
import { useLoad } from '../components/useLoad';
import { api, ApiError } from '../services/api';
import { useCreate } from '../store/create';
import { useSession } from '../store/session';
import { colors, font, radius, space } from '../theme';

export const inputStyle = {
  color: '#fff', backgroundColor: colors.glass, borderColor: colors.border, borderWidth: 1,
  borderRadius: radius.md, padding: space.md, fontSize: 15,
} as const;

export default function CreateScreen({ navigation }: any) {
  const { baseUrl, token, ensureAuth } = useSession();
  const f = useCreate();
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [more, setMore] = React.useState(false);

  const ready = !!baseUrl;
  const models = useLoad(async () => {
    if (!ready) return [];
    await ensureAuth();
    return api.models();
  }, [ready, token]);

  const model = models.data?.find((m) => m.id === f.modelId);
  const canSubmit = !!model && f.prompt.trim().length >= 3 && !busy;

  async function generate() {
    setBusy(true);
    setError(null);
    try {
      const job = await api.createJob({
        task: 'text_to_video', prompt: f.prompt.trim(), negative_prompt: f.negative.trim(),
        model_id: f.modelId!, duration: f.duration, aspect_ratio: f.aspect, quality: f.quality,
        style: f.style, camera: f.camera.trim() || null, lighting: f.lighting.trim() || null,
        character: f.character.trim() || null,
      });
      navigation.navigate('Generating', { jobId: job.id });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not start the job');
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen>
      <Header title="Text to Video" />
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={{ padding: space.lg, paddingBottom: 120 }} keyboardShouldPersistTaps="handled">
          {!ready && <Banner tone="info" icon="server-outline" text="Set your server address in Profile first." />}
          {models.error && <Banner tone="danger" text={models.error} />}

          <Text style={[labelStyle, { marginTop: 0 }]}>Your Prompt</Text>
          <TextInput value={f.prompt} onChangeText={(t) => f.set({ prompt: t })} multiline maxLength={1000}
            placeholder="A beautiful girl walking in a fantasy forest, cinematic style"
            placeholderTextColor={colors.textFaint} style={[inputStyle, { minHeight: 110, textAlignVertical: 'top' }]} />
          <Text style={[font.small, { textAlign: 'right', marginTop: 4 }]}>{f.prompt.length}/1000</Text>

          <Pressable onPress={() => setMore(!more)} style={{ marginTop: space.md }}>
            <Text style={{ color: colors.cyan, fontWeight: '600' }}>{more ? 'Hide' : 'Show'} advanced options</Text>
          </Pressable>
          {more && (
            <View style={{ gap: space.sm, marginTop: space.sm }}>
              <TextInput value={f.negative} onChangeText={(t) => f.set({ negative: t })} maxLength={1000}
                placeholder="Negative prompt (what to avoid)" placeholderTextColor={colors.textFaint} style={inputStyle} />
              <TextInput value={f.camera} onChangeText={(t) => f.set({ camera: t })} maxLength={120}
                placeholder="Camera movement (e.g. slow dolly in)" placeholderTextColor={colors.textFaint} style={inputStyle} />
              <TextInput value={f.lighting} onChangeText={(t) => f.set({ lighting: t })} maxLength={120}
                placeholder="Lighting (e.g. golden hour)" placeholderTextColor={colors.textFaint} style={inputStyle} />
              <TextInput value={f.character} onChangeText={(t) => f.set({ character: t })} maxLength={400}
                placeholder="Character description, repeated in every clip to help consistency" placeholderTextColor={colors.textFaint} style={inputStyle} />
            </View>
          )}

          <SettingsPicker task="text_to_video" models={models.data ?? []} showStyle />
          {error && <View style={{ marginTop: space.lg }}><Banner tone="danger" text={error} /></View>}
        </ScrollView>
      </KeyboardAvoidingView>
      <View style={{ position: 'absolute', left: space.lg, right: space.lg, bottom: space.lg }}>
        <GradientButton title="Generate Video" icon="videocam" onPress={generate} disabled={!canSubmit} loading={busy} />
      </View>
    </Screen>
  );
}
