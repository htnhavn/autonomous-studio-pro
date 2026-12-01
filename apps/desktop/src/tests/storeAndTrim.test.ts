import test from 'node:test';
import assert from 'node:assert/strict';
import {
  applyCommandToDocument,
  computeTrimEnd,
  computeTrimStart,
} from '../store/trimMath';
import { useStudioStore } from '../store/useStudioStore';
import { createEmptyDocument, type MediaAsset } from '../types/studio';

function sampleVideoAsset(id = 'med_test1', duration = 10): MediaAsset {
  return {
    id,
    name: 'sample.mp4',
    kind: 'video',
    mimeType: 'video/mp4',
    fileUrl: `/api/media/${id}/file`,
    thumbnailUrl: `/api/media/${id}/thumbnail`,
    waveformUrl: `/api/media/${id}/waveform`,
    sizeBytes: 102400,
    duration,
    width: 1280,
    height: 720,
    fps: 30,
    hasAudio: true,
    sampleRate: 48000,
    channels: 2,
    source: 'upload',
    createdAt: '2026-12-01T00:00:00Z',
  };
}

test('computeTrimStart updates sourceStart by actualDt * speed and clamps to >= 0', () => {
  const resRight = computeTrimStart({
    initialStart: 2.0,
    initialDuration: 6.0,
    initialSourceStart: 1.0,
    speed: 1.5,
    deltaSec: 2.0,
    leftNeighborEnd: 0,
  });
  assert.equal(resRight.startTime, 4.0);
  assert.equal(resRight.duration, 4.0); // pinned end = 8.0
  assert.equal(resRight.sourceStart, 4.0); // 1.0 + 2.0 * 1.5

  // Trying to drag left further than sourceStart / speed allows clamps safely
  const resClamped = computeTrimStart({
    initialStart: 4.0,
    initialDuration: 4.0,
    initialSourceStart: 1.5,
    speed: 1.5,
    deltaSec: -5.0,
    leftNeighborEnd: 0,
  });
  // Max move left is 1.5 / 1.5 = 1.0s => startTime = 3.0, sourceStart = 0
  assert.equal(resClamped.startTime, 3.0);
  assert.equal(resClamped.duration, 5.0);
  assert.equal(resClamped.sourceStart, 0);
});

test('computeTrimEnd clamps to asset duration and right neighbor', () => {
  const resAsset = computeTrimEnd({
    startTime: 1.0,
    initialDuration: 3.0,
    sourceStart: 4.0,
    speed: 2.0,
    deltaSec: 10.0,
    assetKind: 'video',
    assetDuration: 10.0, // remaining source = 6s => max timeline dur = 3.0s
  });
  assert.equal(resAsset.duration, 3.0);

  const resNeighbor = computeTrimEnd({
    startTime: 1.0,
    initialDuration: 2.0,
    sourceStart: 0,
    speed: 1.0,
    deltaSec: 5.0,
    assetKind: 'image',
    assetDuration: 5.0,
    rightNeighborStart: 4.5,
  });
  assert.equal(resNeighbor.duration, 3.5);
});

test('SPLIT_CLIP and APPLY_KEEP_RANGES maintain exact source offsets', () => {
  let doc = createEmptyDocument('Split Test');
  const asset = sampleVideoAsset('med_split', 12);
  doc = applyCommandToDocument(doc, { type: 'ADD_ASSET', asset });
  doc = applyCommandToDocument(doc, {
    type: 'ADD_CLIP',
    clip: {
      id: 'c1',
      assetId: asset.id,
      trackId: 'track-video-main',
      kind: 'video',
      name: 'sample.mp4',
      startTime: 1.0,
      duration: 6.0,
      sourceStart: 2.0,
      speed: 1.5,
    },
  });

  const splitDoc = applyCommandToDocument(doc, {
    type: 'SPLIT_CLIP',
    clipId: 'c1',
    splitTime: 3.0,
    newClipId: 'c2',
  });
  assert.equal(splitDoc.clips.length, 2);
  assert.equal(splitDoc.clips[0].duration, 2.0);
  assert.equal(splitDoc.clips[1].startTime, 3.0);
  assert.equal(splitDoc.clips[1].duration, 4.0);
  assert.equal(splitDoc.clips[1].sourceStart, 5.0); // 2.0 + 2.0 * 1.5

  const silenceCutDoc = applyCommandToDocument(doc, {
    type: 'APPLY_KEEP_RANGES',
    clipId: 'c1',
    keepRanges: [
      { start: 2.0, end: 3.5 },
      { start: 6.5, end: 9.5 },
    ],
    closeGaps: true,
  });
  assert.equal(silenceCutDoc.clips.length, 2);
  assert.equal(silenceCutDoc.clips[0].startTime, 1.0);
  assert.equal(silenceCutDoc.clips[0].duration, 1.0); // (3.5-2.0)/1.5
  assert.equal(silenceCutDoc.clips[1].startTime, 2.0); // closed gap
  assert.equal(silenceCutDoc.clips[1].duration, 2.0); // (9.5-6.5)/1.5
});

test('Pointer transaction collapses 50 MOVE_CLIP ticks into 1 undo entry', () => {
  const store = useStudioStore.getState();
  store.resetProject('Tx Test');
  const asset = sampleVideoAsset('med_tx', 10);

  store.executeCommand({ type: 'ADD_ASSET', asset });
  store.executeCommand({
    type: 'ADD_CLIP',
    clip: {
      id: 'c_drag',
      assetId: asset.id,
      trackId: 'track-video-main',
      kind: 'video',
      name: 'drag.mp4',
      startTime: 0,
      duration: 4,
    },
  });
  const undoBeforeDrag = useStudioStore.getState().undoStack.length;

  store.beginTransaction('Move clip');
  for (let i = 1; i <= 50; i += 1) {
    store.executeCommand(
      { type: 'MOVE_CLIP', clipId: 'c_drag', startTime: i * 0.1 },
      { recordHistory: false }
    );
  }
  store.commitTransaction('Move clip');

  const afterDrag = useStudioStore.getState();
  assert.equal(afterDrag.undoStack.length, undoBeforeDrag + 1);
  assert.equal(afterDrag.document.clips[0].startTime, 5.0);

  assert.equal(afterDrag.undo(), true);
  assert.equal(useStudioStore.getState().document.clips[0].startTime, 0);
  assert.equal(useStudioStore.getState().redo(), true);
  assert.equal(useStudioStore.getState().document.clips[0].startTime, 5.0);
});
