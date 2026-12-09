import * as ImagePicker from 'expo-image-picker';
import React from 'react';
import { Image, ScrollView, Text, TextInput, View } from 'react-native';
import { SettingsPicker } from '../components/GenerationForm';
import { Banner, GradientButton, Header, Screen, labelStyle } from '../components/ui';
import { useLoad } from '../components/useLoad';
import { api, ApiError } from '../services/api';
import { useCreate } from '../store/create';
import { useSession } from '../store/session';
import { colors, font, radius, space } from '../theme';
import { inputStyle } from './CreateScreen';

const MAX_MB = 10;

export default function ImageToVideoScreen({ navigation }: any) {
  const { baseUrl, token, ensureAuth } = useSession();
  const f = useCreate();
  const [asset, setAsset] = React.useState<ImagePicker.ImagePickerAsset | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const models = useLoad(async () => {
    if (!baseUrl) return [];
    await ensureAuth();
    return api.models();
  }, [baseUrl, token]);
  const model = models.data?.find((m) => m.id === f.modelId);

  async function pick() {
    setError(null);
    const r = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 1, allowsEditing: false });
    if (r.canceled || !r.assets[0]) return;
    const a = r.assets[0];
    if (a.fileSize && a.fileSize > MAX_MB * 1024 * 1024) {
      setError(`That image is larger than ${MAX_MB} MB. Pick a smaller one.`);
      return;
    }
    setAsset(a);
  }

  async function generate() {
    if (!asset || !f.modelId) return;
    setBusy(true);
    setError(null);
    try {
      const mime = asset.mimeType ?? 'image/jpeg';
      const up = await api.uploadImage(asset.uri, asset.fileName ?? 'image.jpg', mime);
      const job = await api.createJob({
        task: 'image_to_video', prompt: f.prompt.trim() || 'gentle natural motion', negative_prompt: f.negative.trim(),
        model_id: f.modelId, duration: f.duration, aspect_ratio: f.aspect, quality: f.quality,
        camera: f.camera.trim() || null, image_id: up.image_id,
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
      <Header title="Image to Video" />
      <ScrollView contentContainerStyle={{ padding: space.lg, paddingBottom: 120 }} keyboardShouldPersistTaps="handled">
        {!baseUrl && <Banner tone="info" icon="server-outline" text="Set your server address in Profile first." />}
        <View style={{ height: 220, borderRadius: radius.lg, overflow: 'hidden', borderWidth: 1, borderColor: colors.border, backgroundColor: colors.glass, alignItems: 'center', justifyContent: 'center' }}>
          {asset ? <Image source={{ uri: asset.uri }} style={{ width: '100%', height: '100%' }} resizeMode="cover" accessibilityLabel="Selected image" />
            : <Text style={font.small}>No image selected</Text>}
        </View>
        <GradientButton title={asset ? 'Choose a different image' : 'Choose Image from Gallery'} icon="image" variant="ghost" onPress={pick} style={{ marginTop: space.md }} />

        <Text style={labelStyle}>Motion Prompt</Text>
        <TextInput value={f.prompt} onChangeText={(t) => f.set({ prompt: t })} multiline maxLength={1000}
          placeholder="Dog running in the field, sunny day" placeholderTextColor={colors.textFaint}
          style={[inputStyle, { minHeight: 80, textAlignVertical: 'top' }]} />
        <TextInput value={f.camera} onChangeText={(t) => f.set({ camera: t })} maxLength={120}
          placeholder="Camera movement (optional, e.g. slow zoom in)" placeholderTextColor={colors.textFaint}
          style={[inputStyle, { marginTop: space.sm }]} />

        <SettingsPicker task="image_to_video" models={models.data ?? []} durations={[5, 10, 15, 30]} />
        {error && <View style={{ marginTop: space.lg }}><Banner tone="danger" text={error} /></View>}
      </ScrollView>
      <View style={{ position: 'absolute', left: space.lg, right: space.lg, bottom: space.lg }}>
        <GradientButton title="Generate Video" icon="videocam" onPress={generate} disabled={!asset || !model || busy} loading={busy} />
      </View>
    </Screen>
  );
}
