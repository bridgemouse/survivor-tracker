import { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';

/** The warning before spoilers are turned off: the record book would then count seasons that have not been watched. */
export default function ConfirmSpoilers({ onConfirm, onCancel }) {
  const keep = useRef(null);

  useEffect(() => {
    keep.current?.focus();
    const onKey = (e) => { if (e.key === 'Escape') { e.stopPropagation(); onCancel(); } };
    document.addEventListener('keydown', onKey, true);
    return () => document.removeEventListener('keydown', onKey, true);
  }, [onCancel]);

  return createPortal(
    <div className="council-backdrop" onClick={onCancel}>
      <div className="parchment" role="alertdialog" aria-modal="true" aria-label="Show spoilers?" onClick={(e) => e.stopPropagation()}>
        <h2>Show spoilers?</h2>
        <p>The records will count every season, including the ones you haven’t watched. They can show who won, who went home and how a season ends, and you can’t un-see it.</p>
        <div className="council-actions">
          <button ref={keep} className="quiet" onClick={onCancel}>Keep spoilers hidden</button>
          <button className="bold" onClick={onConfirm}>Show spoilers</button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
