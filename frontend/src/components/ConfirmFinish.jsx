import { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';

/** The last question before an episode is finished: voting for it closes. */
export default function ConfirmFinish({ episode, onConfirm, onCancel }) {
  const cancel = useRef(null);

  useEffect(() => {
    cancel.current?.focus();
    const onKey = (e) => { if (e.key === 'Escape') onCancel(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onCancel]);

  return createPortal(
    <div className="council-backdrop" onClick={onCancel}>
      <div className="parchment" role="alertdialog" aria-modal="true" aria-label={`Finish episode ${episode}?`} onClick={(e) => e.stopPropagation()}>
        <h2>Finish episode {episode}?</h2>
        <p>Voting for it closes. If it was a mistake, it can be reopened from the Picks tab.</p>
        <div className="council-actions">
          <button ref={cancel} className="quiet" onClick={onCancel}>Not yet</button>
          <button className="bold" onClick={onConfirm}>Finish episode {episode}</button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
