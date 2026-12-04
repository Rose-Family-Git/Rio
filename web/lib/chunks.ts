/** A scan list splits after this many rows. Shorter lists stay one group. */
export const CHUNK_SIZE = 4;

/** Groups of at most `size` items, in the original order. */
export function chunkItems<T>(items: readonly T[], size = CHUNK_SIZE): T[][] {
  const width = Number.isFinite(size) ? Math.floor(size) : CHUNK_SIZE;
  const step = width >= 1 ? width : CHUNK_SIZE;
  const groups: T[][] = [];
  for (let index = 0; index < items.length; index += step) {
    groups.push(items.slice(index, index + step));
  }
  return groups;
}

/** Same groups, with each item's index in the original list. */
export function chunkIndexed<T>(items: readonly T[], size = CHUNK_SIZE): { item: T; index: number }[][] {
  return chunkItems(items, size).map((chunk, groupIndex, groups) => {
    const base = groups.slice(0, groupIndex).reduce((sum, group) => sum + group.length, 0);
    return chunk.map((item, offset) => ({ item, index: base + offset }));
  });
}
