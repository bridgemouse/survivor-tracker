import { useLayoutEffect, useRef, useState } from 'react';

const label = (p) => `Season ${p.season}`;

/**
 * A player's headshots, one per season they played, to scroll through. It opens on `first`, the season being looked
 * at. A tap opens the photo full screen; the dots and the caption say which season it is from.
 */
export default function PhotoStrip({ name, photos, first, onZoom }) {
  const strip = useRef(null);
  const [index, setIndex] = useState(first);

  useLayoutEffect(() => {
    const el = strip.current;
    if (el) el.scrollLeft = first * el.clientWidth;
    setIndex(first);
  }, [first]);

  const seen = () => {
    const el = strip.current;
    if (el?.clientWidth) setIndex(Math.max(0, Math.min(photos.length - 1, Math.round(el.scrollLeft / el.clientWidth))));
  };
  const go = (i) => {
    strip.current?.scrollTo?.({ left: i * strip.current.clientWidth, behavior: 'smooth' });
    setIndex(i);
  };

  return (
    <div className="snap">
      <div className="snap-strip" ref={strip} onScroll={seen} role="group" aria-label={`${name}, ${photos.length} photos`}>
        {photos.map((p, i) => (
          <button key={p.season} className="snapshot snap-slide" aria-label={`View full photo of ${name}, ${label(p)}`} onClick={() => onZoom(i)}>
            <img src={p.image} alt="" width="102" height="134" loading={i === first ? 'eager' : 'lazy'} />
          </button>
        ))}
      </div>
      <div className="snap-dots" role="group" aria-label="Photos">
        {photos.map((p, i) => (
          <button key={p.season} className={i === index ? 'on' : ''} aria-label={`Show the photo from ${label(p)}`}
            aria-current={i === index ? 'true' : undefined} onClick={() => go(i)} />
        ))}
      </div>
      <span className="snap-label" aria-live="polite">{label(photos[index] ?? photos[first])}</span>
    </div>
  );
}
