import { File, Paths } from 'expo-file-system';
import * as MediaLibrary from 'expo-media-library';
import * as Sharing from 'expo-sharing';
import { apiUrl, authHeaders } from './api';

/** Download a generated video to the app cache (authenticated) and return the local file. */
export async function downloadVideo(videoId: string): Promise<File> {
  const dest = new File(Paths.cache, `free-ai-${videoId.slice(0, 8)}.mp4`);
  const task = File.createDownloadTask(apiUrl(`/videos/${videoId}/file`), dest, { headers: authHeaders() });
  const file = await task.downloadAsync();
  if (!file) throw new Error('Download was cancelled');
  return file;
}

export async function saveToGallery(videoId: string): Promise<void> {
  const perm = await MediaLibrary.requestPermissionsAsync(true);
  if (perm.status !== 'granted') throw new Error('Permission to save to your gallery was denied');
  const file = await downloadVideo(videoId);
  await MediaLibrary.Asset.create(file.uri);
}

export async function shareVideo(videoId: string): Promise<void> {
  if (!(await Sharing.isAvailableAsync())) throw new Error('Sharing is not available on this device');
  const file = await downloadVideo(videoId);
  await Sharing.shareAsync(file.uri, { mimeType: 'video/mp4', dialogTitle: 'Share video' });
}
