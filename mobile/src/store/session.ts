import Constants from 'expo-constants';
import * as SecureStore from 'expo-secure-store';
import { create } from 'zustand';
import { api, configure } from '../services/api';
import { normalizeBaseUrl } from '../utils/format';

const K_URL = 'freeai.baseUrl';
const K_TOKEN = 'freeai.token';
const K_USER = 'freeai.user';

async function read(key: string): Promise<string> {
  try {
    return (await SecureStore.getItemAsync(key)) ?? '';
  } catch {
    return '';
  }
}
async function write(key: string, value: string) {
  try {
    if (value) await SecureStore.setItemAsync(key, value);
    else await SecureStore.deleteItemAsync(key);
  } catch {
    /* storage unavailable: session lasts until the app closes */
  }
}

interface SessionState {
  ready: boolean;
  baseUrl: string;
  token: string;
  username: string;
  isGuest: boolean;
  init: () => Promise<void>;
  setBaseUrl: (url: string) => Promise<void>;
  ensureAuth: () => Promise<void>;
  signIn: (kind: 'login' | 'register', username: string, password: string, email?: string) => Promise<void>;
  signOut: () => Promise<void>;
}

export const useSession = create<SessionState>((set, get) => ({
  ready: false,
  baseUrl: '',
  token: '',
  username: '',
  isGuest: true,

  init: async () => {
    const defaultUrl = (Constants.expoConfig?.extra as { defaultApiUrl?: string } | undefined)?.defaultApiUrl ?? '';
    const baseUrl = (await read(K_URL)) || normalizeBaseUrl(defaultUrl);
    const token = await read(K_TOKEN);
    const user = await read(K_USER);
    const parsed = user ? (JSON.parse(user) as { username: string; isGuest: boolean }) : null;
    configure({ baseUrl, token, onUnauthorized: () => void get().signOut() });
    set({ ready: true, baseUrl, token, username: parsed?.username ?? '', isGuest: parsed?.isGuest ?? true });
  },

  setBaseUrl: async (url) => {
    const baseUrl = normalizeBaseUrl(url);
    configure({ baseUrl, token: '' });
    await write(K_URL, baseUrl);
    await write(K_TOKEN, '');
    await write(K_USER, '');
    set({ baseUrl, token: '', username: '', isGuest: true });
  },

  ensureAuth: async () => {
    const { token, baseUrl } = get();
    if (token || !baseUrl) return;
    const r = await api.guest();
    configure({ token: r.access_token });
    await write(K_TOKEN, r.access_token);
    await write(K_USER, JSON.stringify({ username: r.username, isGuest: true }));
    set({ token: r.access_token, username: r.username, isGuest: true });
  },

  signIn: async (kind, username, password, email) => {
    const r = kind === 'login' ? await api.login(username, password) : await api.register(username, password, email);
    configure({ token: r.access_token });
    await write(K_TOKEN, r.access_token);
    await write(K_USER, JSON.stringify({ username: r.username, isGuest: false }));
    set({ token: r.access_token, username: r.username, isGuest: false });
  },

  signOut: async () => {
    configure({ token: '' });
    await write(K_TOKEN, '');
    await write(K_USER, '');
    set({ token: '', username: '', isGuest: true });
  },
}));
