// SourceChip: "6 sources", "1 source". One click hands every evidence id to the page.
import { Icon } from "./Icon";

export function SourceChip({
  evIds,
  noun = "source",
  onOpen,
}: {
  evIds: string[];
  noun?: string;
  onOpen: (evIds: string[]) => void;
}) {
  const text = `${evIds.length} ${noun}${evIds.length === 1 ? "" : "s"}`;
  if (evIds.length === 0) return <span className="chip chip-tone-muted">{text}</span>;
  return (
    <button type="button" className="chip chip-tone-evidence sourcechip" onClick={() => onOpen(evIds)}>
      <Icon name="quote" size={14} />
      {text}
    </button>
  );
}
