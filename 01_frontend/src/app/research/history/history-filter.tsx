"use client";

import { useEffect, useId, useRef, useState } from "react";

export type FilterGroup = { label: string; options: string[] };

type Props = {
  groups: FilterGroup[];
  value: string[];
  onChange: (value: string[]) => void;
};

export function HistoryFilter({ groups, value, onChange }: Props) {
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    function dismiss(event: PointerEvent) {
      if (event.target instanceof Node && !root.current?.contains(event.target)) setOpen(false);
    }
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
        toggle.current?.focus();
      }
    }
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  function flip(option: string) {
    onChange(value.includes(option) ? value.filter((item) => item !== option) : [...value, option]);
  }

  return (
    <div ref={root} className="jx-filter">
      <button ref={toggle} type="button" className="jx-btn jx-btn-sm"
        aria-expanded={open} aria-controls={`${id}-menu`} onClick={() => setOpen((shown) => !shown)}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round"
          strokeLinejoin="round" aria-hidden="true"><polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3" /></svg>
        Filter{value.length > 0 && <span className="jx-filter-count">{value.length}</span>}
      </button>
      {open && <div id={`${id}-menu`} className="jx-filter-menu">
        {groups.map((group) => (
          <fieldset key={group.label} className="jx-filter-group">
            <legend>{group.label}</legend>
            {group.options.map((option) => (
              <label key={option} className="jx-filter-option">
                <input type="checkbox" checked={value.includes(option)} onChange={() => flip(option)} />
                {option}
              </label>
            ))}
          </fieldset>
        ))}
        {value.length > 0 && <button type="button" className="jx-link jx-filter-clear" onClick={() => onChange([])}>
          Clear filters
        </button>}
      </div>}
    </div>
  );
}
