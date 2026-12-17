import { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { Torch } from './art';

export default function WinnerReveal({ winner, season, onClose }) {
  const button = useRef(null);

  useEffect(() => {
    button.current?.focus();
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  return createPortal(
    <div className="council-backdrop reveal" role="dialog" aria-modal="true" aria-label="Sole Survivor">
      <div className="reveal-stage">
        <Torch />
        <div className="parchment vote">
          {season.logo && <img className="vote-logo" src={season.logo} alt="" width="170" height="113" />}
          {winner.image && <img className="vote-photo" src={winner.image} alt="" width="180" height="230" />}
          <h2>{winner.name}</h2>
          <p>Sole Survivor of {season.title}</p>
        </div>
        <Torch />
      </div>
      <button ref={button} className="bold" onClick={onClose}>Continue</button>
    </div>,
    document.body,
  );
}
