import React, { useEffect, useRef, useState } from "react";

interface MultiWeekPickerProps {
  availableWeeks: string[];
  selectedWeeks: string[];
  onChange: (next: string[]) => void;
}

export const MultiWeekPicker: React.FC<MultiWeekPickerProps> = ({
  availableWeeks,
  selectedWeeks,
  onChange,
}) => {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (availableWeeks.length === 0) return null;

  const selectedSet = new Set(selectedWeeks);
  const newestFirst = [...availableWeeks].reverse();

  const toggleWeek = (wk: string) => {
    if (selectedSet.has(wk)) {
      if (selectedWeeks.length <= 1) return; // keep at least 1 week selected
      onChange(availableWeeks.filter((w) => w !== wk && selectedSet.has(w)));
    } else {
      onChange(availableWeeks.filter((w) => w === wk || selectedSet.has(w)));
    }
  };

  const selectLastN = (n: number) => {
    onChange(availableWeeks.slice(-n));
  };

  const summaryLabel = (() => {
    if (selectedWeeks.length === availableWeeks.length) {
      return `All (${availableWeeks.length} weeks)`;
    }
    if (selectedWeeks.length === 1) {
      return selectedWeeks[0];
    }
    return `${selectedWeeks.length} weeks selected`;
  })();

  return (
    <div className="multi-week-picker" ref={containerRef}>
      <span className="week-picker-label">Weeks</span>
      <button
        type="button"
        className={`multi-week-trigger ${open ? "is-open" : ""}`}
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-label={`Weeks: ${summaryLabel}`}
      >
        <span>{summaryLabel}</span>
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
          <path
            d="M3 4.5L6 7.5L9 4.5"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </button>

      {open && (
        <div className="multi-week-popover" role="group" aria-label="Select ISO weeks">
          <div className="multi-week-presets">
            <button
              type="button"
              className={`preset-btn ${selectedWeeks.length === availableWeeks.length ? "active" : ""}`}
              onClick={() => onChange([...availableWeeks])}
            >
              All ({availableWeeks.length})
            </button>
            <button
              type="button"
              className={`preset-btn ${
                selectedWeeks.length === 1 &&
                selectedWeeks[0] === availableWeeks[availableWeeks.length - 1]
                  ? "active"
                  : ""
              }`}
              onClick={() => selectLastN(1)}
            >
              Latest 1w
            </button>
            {availableWeeks.length >= 4 && (
              <button
                type="button"
                className={`preset-btn ${
                  selectedWeeks.length === 4 &&
                  selectedWeeks.join(",") === availableWeeks.slice(-4).join(",")
                    ? "active"
                    : ""
                }`}
                onClick={() => selectLastN(4)}
              >
                Last 4w
              </button>
            )}
            {availableWeeks.length >= 8 && (
              <button
                type="button"
                className={`preset-btn ${
                  selectedWeeks.length === 8 &&
                  selectedWeeks.join(",") === availableWeeks.slice(-8).join(",")
                    ? "active"
                    : ""
                }`}
                onClick={() => selectLastN(8)}
              >
                Last 8w
              </button>
            )}
          </div>

          <div className="multi-week-list">
            {newestFirst.map((wk) => {
              const checked = selectedSet.has(wk);
              const disabled = checked && selectedWeeks.length === 1;
              return (
                <label
                  key={wk}
                  className={`multi-week-option ${checked ? "is-checked" : ""} ${
                    disabled ? "is-disabled" : ""
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={disabled}
                    onChange={() => toggleWeek(wk)}
                  />
                  <span>{wk}</span>
                </label>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
