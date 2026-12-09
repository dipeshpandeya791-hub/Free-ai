import { Ionicons } from '@expo/vector-icons';
import React from 'react';
import { ScrollView, Text, View } from 'react-native';
import { Banner, Glass, GradientButton, ProgressRing, Screen } from '../components/ui';
import { api, ApiError, Progress } from '../services/api';
import { colors, font, space } from '../theme';
import { formatEta, progressStep } from '../utils/format';

const STEPS = ['Preparing workflow', 'Loading models', 'Generating video…', 'Processing result', 'Finalizing'];
const FINAL = ['completed', 'failed', 'cancelled', 'no_worker'];

export default function GeneratingScreen({ route, navigation }: any) {
  const { jobId } = route.params as { jobId: string };
  const [p, setP] = React.useState<Progress | null>(null);
  const [err, setErr] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [tick, setTick] = React.useState(0);

  React.useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    let fails = 0;
    const poll = async () => {
      try {
        const next = await api.progress(jobId);
        if (stop) return;
        fails = 0;
        setErr(null);
        setP(next);
        if (next.status === 'completed' && next.video_id) {
          navigation.replace('Result', { videoId: next.video_id });
          return;
        }
        if (FINAL.includes(next.status)) return;
      } catch (e) {
        if (stop) return;
        fails += 1;
        setErr(e instanceof ApiError ? e.message : 'Connection problem');
        if (e instanceof ApiError && e.status === 404) return;
      }
      timer = setTimeout(poll, Math.min(1500 * (1 + fails), 10000));
    };
    void poll();
    return () => { stop = true; clearTimeout(timer); };
  }, [jobId, navigation, tick]);

  async function act(fn: () => Promise<unknown>) {
    setBusy(true);
    try { await fn(); setTick((t) => t + 1); } catch (e) { setErr(e instanceof ApiError ? e.message : 'Action failed'); } finally { setBusy(false); }
  }

  const status = p?.status ?? 'queued';
  const step = p ? progressStep(status, p.stage, p.progress) : 0;
  const finished = FINAL.includes(status);

  return (
    <Screen style={{ padding: space.xl }}>
      <ScrollView contentContainerStyle={{ alignItems: 'center', gap: space.lg, paddingTop: space.xl }}>
        <Ionicons name={status === 'failed' || status === 'no_worker' ? 'alert-circle' : 'hardware-chip'} size={56}
          color={status === 'failed' ? colors.danger : status === 'no_worker' ? colors.warning : colors.cyan} />
        <Text style={[font.title, { fontSize: 24 }]}>
          {status === 'cancelled' ? 'Cancelled' : status === 'failed' ? 'Generation failed' : status === 'no_worker' ? 'Waiting for a GPU' : 'Generating…'}
        </Text>
        {!finished && <Text style={font.small}>Please wait, this may take a few minutes.</Text>}

        {!finished && <ProgressRing percent={p?.progress ?? 0} />}

        {p && !finished && (
          <View style={{ alignItems: 'center', gap: 4 }}>
            <Text style={font.body}>{p.queue_position > 0 ? `Queue position: ${p.queue_position}` : status === 'running' ? 'Running now' : 'Starting…'}</Text>
            <Text style={font.body}>Estimated time: {formatEta(p.estimated_seconds)}</Text>
            <Text style={font.small}>Model: {p.model_id}{p.scenes_total > 1 ? `  ·  Clip ${Math.min(p.scenes_done + 1, p.scenes_total)} of ${p.scenes_total}` : ''}</Text>
          </View>
        )}

        {!finished && (
          <Glass style={{ alignSelf: 'stretch', gap: space.sm }}>
            {STEPS.map((s, i) => (
              <View key={s} style={{ flexDirection: 'row', gap: space.sm, alignItems: 'center' }}>
                <Ionicons name={i < step ? 'checkmark-circle' : i === step ? 'sync-circle' : 'ellipse-outline'} size={20}
                  color={i < step ? colors.success : i === step ? colors.cyan : colors.textFaint} />
                <Text style={[font.body, i > step && { color: colors.textFaint }]}>{s}</Text>
              </View>
            ))}
          </Glass>
        )}

        {p?.error && <View style={{ alignSelf: 'stretch' }}><Banner tone={status === 'no_worker' ? 'warning' : 'danger'} text={p.error} /></View>}
        {err && !finished && <View style={{ alignSelf: 'stretch' }}><Banner tone="warning" text={`${err} Retrying…`} /></View>}
        {status === 'no_worker' && <Text style={[font.small, { textAlign: 'center' }]}>Your job is saved. Nothing is charged and no paid service is used. Retry when a worker is free.</Text>}

        <View style={{ alignSelf: 'stretch', gap: space.md }}>
          {!finished && <GradientButton title="Cancel" variant="accent" loading={busy} onPress={() => act(() => api.cancelJob(jobId))} />}
          {(status === 'no_worker' || status === 'failed' || status === 'cancelled') && (
            <GradientButton title="Retry" icon="refresh" loading={busy} onPress={() => act(() => api.retryJob(jobId))} />
          )}
          {finished && <GradientButton title="Back to Home" variant="ghost" onPress={() => navigation.replace('Main')} />}
        </View>
      </ScrollView>
    </Screen>
  );
}
