import { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';

export default function ConfirmVotes({ onConfirm, onCancel }) {
  const cancel = useRef(null);

  useEffect(() => {
    cancel.current?.focus();
    const onKey = (e) => { if (e.key === 'Escape') onCancel(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onCancel]);

  return createPortal(
    <div className="council-backdrop" onClick={onCancel}>
      <div className="parchment" role="alertdialog" aria-modal="true" aria-label="Read the votes?" onClick={(e) => e.stopPropagation()}>
        <h2>Read the votes?</h2>
        <p>Marking this season watched shows who won and the finish order, to everyone using the app.</p>
        <div className="council-actions">
          <button ref={cancel} className="quiet" onClick={onCancel}>Not yet</button>
          <button className="bold" onClick={onConfirm}>Read the votes</button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
