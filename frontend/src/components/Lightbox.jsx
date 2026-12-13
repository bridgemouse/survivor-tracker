import { useEffect, useRef, useState } from 'react';
import { CloseIcon } from './icons';

export default function Lightbox({ thumb, fullSrc, name, onClose }) {
  const [src, setSrc] = useState(thumb);
  const [zoomed, setZoomed] = useState(false);
  const closeRef = useRef(null);

  useEffect(() => {
    closeRef.current?.focus();
    const full = new Image();
    full.onload = () => setSrc(fullSrc);
    full.src = fullSrc;
    return () => { full.onload = null; };
  }, [fullSrc]);

  return (
    <div className="lightbox" role="dialog" aria-label={`Photo of ${name}`} onClick={(e) => { e.stopPropagation(); onClose(); }}>
      <div className={zoomed ? 'lightbox-stage zoomed' : 'lightbox-stage'}>
        <img src={src} alt={name} onClick={(e) => { e.stopPropagation(); setZoomed(!zoomed); }} />
      </div>
      <button ref={closeRef} className="lightbox-close" aria-label="Close photo" onClick={(e) => { e.stopPropagation(); onClose(); }}>
        <CloseIcon />
      </button>
      <p className="lightbox-hint">{zoomed ? 'Tap the photo to fit it' : 'Tap the photo to zoom in'}</p>
    </div>
  );
}
