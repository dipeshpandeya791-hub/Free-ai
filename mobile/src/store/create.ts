import { create } from 'zustand';

export interface CreateForm {
  prompt: string;
  negative: string;
  style: string | null;
  duration: number;
  aspect: string;
  quality: string;
  modelId: string | null;
  camera: string;
  lighting: string;
  character: string;
  imageUri: string | null;
}

const initial: CreateForm = {
  prompt: '',
  negative: '',
  style: 'cinematic',
  duration: 10,
  aspect: '16:9',
  quality: 'balanced',
  modelId: null,
  camera: '',
  lighting: '',
  character: '',
  imageUri: null,
};

interface CreateState extends CreateForm {
  set: (patch: Partial<CreateForm>) => void;
  reset: () => void;
}

export const useCreate = create<CreateState>((set) => ({
  ...initial,
  set: (patch) => set(patch),
  reset: () => set(initial),
}));
