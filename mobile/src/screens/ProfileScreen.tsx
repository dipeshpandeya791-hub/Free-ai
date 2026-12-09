import React from 'react';
import { ScrollView, Text, TextInput, View } from 'react-native';
import { Banner, Glass, GradientButton, Header, Screen, SectionTitle } from '../components/ui';
import { useLoad } from '../components/useLoad';
import { api, ApiError } from '../services/api';
import { useSession } from '../store/session';
import { colors, font, radius, space } from '../theme';
import { isInsecureRemote, normalizeBaseUrl } from '../utils/format';

const input = { color: '#fff', backgroundColor: colors.glass, borderColor: colors.border, borderWidth: 1, borderRadius: radius.md, padding: space.md } as const;

export default function ProfileScreen() {
  const s = useSession();
  const [url, setUrl] = React.useState(s.baseUrl);
  const [test, setTest] = React.useState<{ ok: boolean; text: string } | null>(null);
  const [mode, setMode] = React.useState<'login' | 'register' | null>(null);
  const [user, setUser] = React.useState('');
  const [pass, setPass] = React.useState('');
  const [email, setEmail] = React.useState('');
  const [authMsg, setAuthMsg] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  React.useEffect(() => { setUrl(s.baseUrl); }, [s.baseUrl]);
  const workers = useLoad(async () => (s.baseUrl && s.token ? api.workersStatus() : null), [s.baseUrl, s.token]);

  async function save() {
    setBusy(true); setTest(null);
    try {
      await s.setBaseUrl(url);
      const h = await api.health();
      await s.ensureAuth();
      setTest({ ok: true, text: `Connected. Server v${h.version}, FFmpeg ${h.ffmpeg ? 'available' : 'MISSING'}, ${h.models_enabled.length} model(s) enabled.` });
    } catch (e) {
      setTest({ ok: false, text: e instanceof ApiError ? e.message : 'Connection failed' });
    } finally { setBusy(false); }
  }

  async function submitAuth() {
    if (!mode) return;
    setBusy(true); setAuthMsg(null);
    try { await s.signIn(mode, user.trim(), pass, email.trim() || undefined); setMode(null); setPass(''); }
    catch (e) { setAuthMsg(e instanceof ApiError ? e.message : 'Failed'); } finally { setBusy(false); }
  }

  const normalized = normalizeBaseUrl(url);

  return (
    <Screen>
      <Header title="Profile" />
      <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.md, paddingBottom: 100 }} keyboardShouldPersistTaps="handled">
        <Glass>
          <Text style={font.h2}>{s.token ? s.username : 'Not connected'}</Text>
          <Text style={font.small}>{s.token ? (s.isGuest ? 'Guest account. Your videos are tied to this device until you sign up.' : 'Signed in') : 'Connect to a server to begin.'}</Text>
        </Glass>

        <SectionTitle title="Server" />
        <TextInput value={url} onChangeText={setUrl} autoCapitalize="none" autoCorrect={false} keyboardType="url"
          placeholder="https://your-server.example.com" placeholderTextColor={colors.textFaint} style={input} />
        {isInsecureRemote(normalized) && <Banner tone="warning" text="This address uses plain HTTP. Your login token and videos would travel unencrypted. Use HTTPS for anything outside your own network." />}
        <GradientButton title="Save and Test Connection" icon="link" loading={busy} onPress={save} disabled={!normalized} />
        {test && <Banner tone={test.ok ? 'info' : 'danger'} icon={test.ok ? 'checkmark-circle' : 'alert-circle'} text={test.text} />}

        <SectionTitle title="Account" />
        {s.token && !s.isGuest ? (
          <GradientButton title="Sign Out" variant="ghost" onPress={() => s.signOut()} />
        ) : mode ? (
          <View style={{ gap: space.sm }}>
            <TextInput value={user} onChangeText={setUser} autoCapitalize="none" placeholder="Username" placeholderTextColor={colors.textFaint} style={input} />
            {mode === 'register' && <TextInput value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" placeholder="Email (optional)" placeholderTextColor={colors.textFaint} style={input} />}
            <TextInput value={pass} onChangeText={setPass} secureTextEntry placeholder="Password (8+ characters)" placeholderTextColor={colors.textFaint} style={input} />
            {authMsg && <Banner tone="danger" text={authMsg} />}
            <GradientButton title={mode === 'login' ? 'Sign In' : 'Create Account'} loading={busy} onPress={submitAuth} disabled={!s.baseUrl} />
            <GradientButton title="Cancel" variant="ghost" onPress={() => setMode(null)} />
          </View>
        ) : (
          <View style={{ flexDirection: 'row', gap: space.md }}>
            <GradientButton title="Sign In" variant="ghost" style={{ flex: 1 }} onPress={() => setMode('login')} />
            <GradientButton title="Create Account" variant="ghost" style={{ flex: 1 }} onPress={() => setMode('register')} />
          </View>
        )}

        <SectionTitle title="GPU Availability" />
        <Glass>
          {workers.data ? (
            <Text style={font.body}>{workers.data.available ? `${workers.data.workers_online} of ${workers.data.workers_total} worker(s) online, ${workers.data.queue_length} waiting.` : workers.data.message}</Text>
          ) : <Text style={font.small}>{workers.error ?? 'Connect to a server to see worker status.'}</Text>}
        </Glass>

        <SectionTitle title="Free Access" />
        <Glass style={{ gap: 6 }}>
          <Text style={font.body}>No subscription and no paid API key is required.</Text>
          <Text style={font.small}>Videos are generated on shared GPU workers when one is available. Queues and per-user limits apply, and generation can fail or wait. The app never switches to a paid service and never charges you.</Text>
          <Text style={font.small}>Character consistency across clips is assisted by repeating your character description, not guaranteed.</Text>
        </Glass>
        <Text style={[font.small, { textAlign: 'center', color: colors.textFaint }]}>Free AI Video Studio 0.1.0 · open source</Text>
      </ScrollView>
    </Screen>
  );
}
