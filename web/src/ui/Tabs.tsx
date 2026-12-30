// Tabs (guide page 15): a real tablist. Arrow keys, Home and End move between tabs.
// Each tab controls the element with id "panel-<id>"; the page keeps every panel mounted and hides the closed ones.
import { useRef, type KeyboardEvent } from "react";

import { Icon, type IconName } from "./Icon";

export interface TabItem {
  id: string;
  label: string;
  icon?: IconName;
  count?: number;
}

export function tabId(id: string): string {
  return `tab-${id}`;
}

export function panelId(id: string): string {
  return `panel-${id}`;
}

export function Tabs({
  tabs,
  active,
  onChange,
  label,
}: {
  tabs: TabItem[];
  active: string;
  onChange: (id: string) => void;
  label?: string;
}) {
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const index = tabs.findIndex((tab) => tab.id === active);
    let next = -1;
    if (event.key === "ArrowRight") next = (index + 1) % tabs.length;
    else if (event.key === "ArrowLeft") next = (index - 1 + tabs.length) % tabs.length;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = tabs.length - 1;
    const id = tabs[next]?.id;
    if (id === undefined) return;
    event.preventDefault();
    onChange(id);
    refs.current[id]?.focus();
  }

  return (
    <div className="tabs" role="tablist" aria-label={label} onKeyDown={onKeyDown}>
      {tabs.map((tab) => {
        const selected = tab.id === active;
        return (
          <button
            key={tab.id}
            ref={(element) => {
              refs.current[tab.id] = element;
            }}
            type="button"
            role="tab"
            className="tab"
            id={tabId(tab.id)}
            aria-selected={selected}
            aria-controls={panelId(tab.id)}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(tab.id)}
          >
            {tab.icon && <Icon name={tab.icon} size={18} />}
            {tab.label}
            {tab.count !== undefined && (
              <>
                {" "}
                <span className="tab-count">{tab.count}</span>
              </>
            )}
          </button>
        );
      })}
    </div>
  );
}
