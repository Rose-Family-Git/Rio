import type { ReactNode } from "react";
import { chunkIndexed } from "@/lib/chunks";

/** Renders one list per chunk so a long set stays scannable. */
export function ChunkList<T>({
  items,
  itemKey,
  children,
}: {
  items: readonly T[];
  itemKey: (item: T, index: number) => string;
  children: (item: T) => ReactNode;
}) {
  return (
    <>
      {chunkIndexed(items).map((chunk) => (
        <ul className="rio-prep-list rio-chunk" key={itemKey(chunk[0].item, chunk[0].index)}>
          {chunk.map(({ item, index }) => (
            <li key={itemKey(item, index)}>{children(item)}</li>
          ))}
        </ul>
      ))}
    </>
  );
}
