import { useEffect, useRef, useState } from 'react';
import { CloseIcon, NextIcon, PrevIcon } from './icons';

const SWIPE_PX = 50;

/**
 * A photo full screen. With several (`photos`: { thumb, fullSrc, label }), arrows, the arrow keys and a swipe go
 * through them; `start` is the one opened on.
 */
export default function Lightbox({ photos, start = 0, name, onClose }) {
  const [at, setAt] = useState(start);
  const photo = photos[at];
  const [src, setSrc] = useState(photo.thumb);
  const [zoomed, setZoomed] = useState(false);
  const closeRef = useRef(null);
  const swipe = useRef(null);
  const many = photos.length > 1;

  useEffect(() => { closeRef.current?.focus(); }, []);

  useEffect(() => {
    setSrc(photo.thumb);
    setZoomed(false);
    const full = new Image();
    full.onload = () => setSrc(photo.fullSrc);
    full.src = photo.fullSrc;
    return () => { full.onload = null; };
  }, [photo.thumb, photo.fullSrc]);

  const step = (delta) => setAt((was) => Math.max(0, Math.min(photos.length - 1, was + delta)));

  useEffect(() => {
    if (!many) return undefined;
    const onKey = (e) => {
      if (e.key === 'ArrowLeft') step(-1);
      if (e.key === 'ArrowRight') step(1);
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [many, photos.length]);

  const heading = many ? `${name}, ${photo.label}, photo ${at + 1} of ${photos.length}` : name;
  return (
    <div className="lightbox" role="dialog" aria-label={`Photo of ${heading}`} onClick={(e) => { e.stopPropagation(); onClose(); }}>
      <div
        className={zoomed ? 'lightbox-stage zoomed' : 'lightbox-stage'}
        onPointerDown={(e) => { swipe.current = e.clientX; }}
        onPointerUp={(e) => {
          const from = swipe.current;
          swipe.current = null;
          if (many && !zoomed && from != null && Math.abs(e.clientX - from) > SWIPE_PX) step(e.clientX < from ? 1 : -1);
        }}
      >
        <img src={src} alt={name} onClick={(e) => { e.stopPropagation(); setZoomed(!zoomed); }} />
      </div>
      <button ref={closeRef} className="lightbox-close" aria-label="Close photo" onClick={(e) => { e.stopPropagation(); onClose(); }}>
        <CloseIcon />
      </button>
      {many && (
        <>
          <button className="lightbox-arrow prev" aria-label="Previous photo" disabled={at === 0} onClick={(e) => { e.stopPropagation(); step(-1); }}><PrevIcon /></button>
          <button className="lightbox-arrow next" aria-label="Next photo" disabled={at === photos.length - 1} onClick={(e) => { e.stopPropagation(); step(1); }}><NextIcon /></button>
        </>
      )}
      <p className="lightbox-hint">
        {many && <b>{photo.label}, {at + 1} of {photos.length}. </b>}
        {zoomed ? 'Tap the photo to fit it' : 'Tap the photo to zoom in'}
      </p>
    </div>
  );
}
