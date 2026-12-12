import { useState } from "react";
import type { NodeTypeInfo } from "./api";
import { CategoryIcon } from "./FlowNode";

export const DRAG_MIME = "application/x-orbit-node-type";

export function Palette({
  nodeTypes,
  onAdd,
}: {
  nodeTypes: NodeTypeInfo[];
  onAdd: (t: NodeTypeInfo) => void;
}) {
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();
  const matches = nodeTypes.filter(
    (t) => !q || t.label.toLowerCase().includes(q) || t.type.toLowerCase().includes(q),
  );
  const categories = [...new Set(matches.map((t) => t.category))];

  return (
    <aside
      aria-label="Node palette"
      className="flex w-60 shrink-0 flex-col border-r border-line bg-ink-950"
    >
      <div className="border-b border-line p-3">
        <label htmlFor="palette-search" className="sr-only">
          Search nodes
        </label>
        <input
          id="palette-search"
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search nodes"
          className="h-8 w-full rounded-md border border-line bg-ink-900 px-2.5 text-[13px] text-fg placeholder:text-fg-subtle hover:border-line-strong focus:border-fg-subtle focus:outline-none"
        />
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-3">
        {categories.length === 0 && (
          <p className="px-1 text-[12px] text-fg-subtle">No node matches “{query}”.</p>
        )}
        {categories.map((cat) => {
          return (
            <section key={cat} aria-labelledby={`palette-${cat}`} className="mb-4">
              <h2
                id={`palette-${cat}`}
                className="mb-1.5 px-1 text-[11px] font-medium tracking-wide text-fg-subtle uppercase"
              >
                {cat}
              </h2>
              <ul className="flex flex-col gap-1">
                {matches
                  .filter((t) => t.category === cat)
                  .map((t) => (
                    <li key={t.type}>
                      <button
                        type="button"
                        draggable
                        onDragStart={(e) => {
                          e.dataTransfer.setData(DRAG_MIME, t.type);
                          e.dataTransfer.effectAllowed = "move";
                        }}
                        onClick={() => onAdd(t)}
                        aria-label={`Add ${t.label} node`}
                        title="Drag onto the canvas, or press Enter to add at the center"
                        className="flex h-8 w-full cursor-grab items-center gap-2 rounded-md px-2 text-left text-[13px] text-fg-muted transition-colors duration-150 hover:bg-ink-800 hover:text-fg active:cursor-grabbing"
                      >
                        <CategoryIcon category={cat} />
                        <span className="truncate">{t.label}</span>
                      </button>
                    </li>
                  ))}
              </ul>
            </section>
          );
        })}
      </div>
    </aside>
  );
}
