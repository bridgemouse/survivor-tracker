import { useEffect, useRef } from 'react';

const SWITCHES = [
  ['nobody_home', 'Nobody went home'],
];

// Steps that can be added at the end, as they happen. Fire-making and the final come once a season.
const ADDS = [
  ['immunity', 'Add an Immunity Challenge'],
  ['tribal', 'Add a Tribal Council'],
  ['fire', 'Add Fire-making'],
  ['final', 'Add Final Tribal Council'],
];

/** Failsafes for when Survivor does something the steps did not expect: switches, and steps to add at the end. */
export default function CurveballSheet({ flags, busy, canSwitchImmunity, onSwitchImmunity, onToggle, onAdd, onRemoveLast, onClose }) {
  const extra = flags.extra ?? [];
  const ref = useRef(null);

  useEffect(() => {
    ref.current?.focus();
    // Capture, so this sheet takes the Escape and the show screen behind it stays open.
    const onKey = (e) => {
      if (e.key === 'Escape') { e.stopPropagation(); onClose(); return; }
      if (e.key !== 'Tab' || !ref.current) return;
      // The sheet is modal: keep Tab on its own buttons.
      const inside = [...ref.current.querySelectorAll('button:not(:disabled)')];
      const first = inside[0], last = inside[inside.length - 1];
      if (e.shiftKey && (document.activeElement === first || document.activeElement === ref.current)) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [onClose]);

  return (
    <>
      <div className="curve-scrim" onClick={onClose} />
      <div className="curve-sheet" role="dialog" aria-modal="true" aria-label="Change the steps" tabIndex={-1} ref={ref}>
        <h3>Change the steps</h3>
        <p className="curve-sub">Tell the app what Survivor did and the steps will change to match.</p>
        {SWITCHES.map(([key, label]) => (
          <button key={key} aria-pressed={flags[key]} disabled={busy} onClick={() => onToggle(key, !flags[key])}>{label}</button>
        ))}
        {canSwitchImmunity && <button onClick={onSwitchImmunity}>One player won immunity, not a tribe</button>}
        {ADDS.map(([kind, label]) => (
          <button key={kind} disabled={busy || ((kind === 'fire' || kind === 'final') && extra.includes(kind)) || (kind === 'tribal' && flags.nobody_home)}
            onClick={() => onAdd(kind)}>{label}</button>
        ))}
        {extra.length > 0 && <button disabled={busy} onClick={onRemoveLast}>Remove the last step</button>}
        <button className="curve-done" onClick={onClose}>Done</button>
      </div>
    </>
  );
}
