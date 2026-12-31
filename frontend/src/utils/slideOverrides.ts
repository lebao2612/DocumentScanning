import { SlideOverride } from '../types';

type OverridesMap = Record<string, SlideOverride>;

/**
 * Remaps positional slide_overrides keys (`div-{ch}`, `sec-{ch}-{sec}-{chunk}`)
 * when chapters are reordered or deleted so user drags, resizes, overlays,
 * backgrounds, and speaker notes stay attached to their exact slide!
 */
export const remapOverridesOnChapterChange = (
  overrides: OverridesMap | undefined,
  oldIndexToNewIndex: Map<number, number>
): OverridesMap => {
  if (!overrides) return {};
  const next: OverridesMap = {};

  Object.entries(overrides).forEach(([key, val]) => {
    const divMatch = key.match(/^div-(\d+)$/);
    if (divMatch) {
      const oldCh = parseInt(divMatch[1], 10);
      const newCh = oldIndexToNewIndex.get(oldCh);
      if (newCh !== undefined) {
        next[`div-${newCh}`] = val;
      }
      return;
    }

    const secMatch = key.match(/^sec-(\d+)-(\d+)-(\d+)$/);
    if (secMatch) {
      const oldCh = parseInt(secMatch[1], 10);
      const newCh = oldIndexToNewIndex.get(oldCh);
      if (newCh !== undefined) {
        next[`sec-${newCh}-${secMatch[2]}-${secMatch[3]}`] = val;
      }
      return;
    }

    // Keep cover, toc, closing intact
    next[key] = val;
  });

  return next;
};

/**
 * Remaps positional slide_overrides keys (`sec-{chIdx}-{secIdx}-{chunk}`)
 * inside a single chapter when sections are moved, inserted, duplicated, split, or deleted.
 */
export const remapOverridesOnSectionChange = (
  overrides: OverridesMap | undefined,
  targetChIdx: number,
  oldSecToNewSec: Map<number, number>
): OverridesMap => {
  if (!overrides) return {};
  const next: OverridesMap = {};

  Object.entries(overrides).forEach(([key, val]) => {
    const secMatch = key.match(/^sec-(\d+)-(\d+)-(\d+)$/);
    if (secMatch) {
      const ch = parseInt(secMatch[1], 10);
      if (ch === targetChIdx) {
        const oldSec = parseInt(secMatch[2], 10);
        const newSec = oldSecToNewSec.get(oldSec);
        if (newSec !== undefined) {
          next[`sec-${ch}-${newSec}-${secMatch[3]}`] = val;
        }
        return;
      }
    }
    next[key] = val;
  });

  return next;
};

export const buildSwapIndexMap = (count: number, idxA: number, idxB: number): Map<number, number> => {
  const map = new Map<number, number>();
  for (let i = 0; i < count; i++) {
    if (i === idxA) map.set(i, idxB);
    else if (i === idxB) map.set(i, idxA);
    else map.set(i, i);
  }
  return map;
};

export const buildDeleteIndexMap = (count: number, removedIdx: number): Map<number, number> => {
  const map = new Map<number, number>();
  for (let i = 0; i < count; i++) {
    if (i < removedIdx) map.set(i, i);
    else if (i > removedIdx) map.set(i, i - 1);
  }
  return map;
};

export const buildInsertIndexMap = (
  oldCount: number,
  insertAt: number,
  insertedCount = 1
): Map<number, number> => {
  const map = new Map<number, number>();
  for (let i = 0; i < oldCount; i++) {
    if (i < insertAt) map.set(i, i);
    else map.set(i, i + insertedCount);
  }
  return map;
};
