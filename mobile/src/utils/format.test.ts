import test from 'node:test';
import assert from 'node:assert/strict';
import {
  clipCount, formatDuration, formatEta, isInsecureRemote, normalizeBaseUrl, progressStep, supportedAspects,
} from './format.ts';

test('formatDuration', () => {
  assert.equal(formatDuration(0), '00:00');
  assert.equal(formatDuration(75.4), '01:15');
});

test('formatEta', () => {
  assert.equal(formatEta(null), 'Estimating…');
  assert.equal(formatEta(45), '~45s');
  assert.equal(formatEta(150), '~3 min');
});

test('supportedAspects from resolutions', () => {
  assert.deepEqual(supportedAspects(['768x448', '448x768', '512x512']), ['9:16', '16:9', '1:1']);
  assert.deepEqual(supportedAspects(['832x480']), ['16:9']);
  assert.deepEqual(supportedAspects([]), []);
});

test('clipCount', () => {
  assert.equal(clipCount(5, 5), 1);
  assert.equal(clipCount(60, 5), 12);
  assert.equal(clipCount(10, 4), 3);
});

test('normalizeBaseUrl', () => {
  assert.equal(normalizeBaseUrl(' api.example.com/ '), 'https://api.example.com');
  assert.equal(normalizeBaseUrl('http://10.0.2.2:8000/api/v1'), 'http://10.0.2.2:8000');
  assert.equal(normalizeBaseUrl(''), '');
});

test('isInsecureRemote', () => {
  assert.equal(isInsecureRemote('http://example.com'), true);
  assert.equal(isInsecureRemote('http://10.0.2.2:8000'), false);
  assert.equal(isInsecureRemote('https://example.com'), false);
});

test('progressStep', () => {
  assert.equal(progressStep('queued', 'queued', 0), 0);
  assert.equal(progressStep('running', 'preparing', 0), 1);
  assert.equal(progressStep('running', 'scene 1/2', 10), 2);
  assert.equal(progressStep('running', 'merging', 94), 3);
  assert.equal(progressStep('completed', 'completed', 100), 5);
});
