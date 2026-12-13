import { useEffect, useRef } from 'react';

/** Escape to close, no page scrolling behind, focus moved in and handed back. */
export default function useDialog(onClose) {
  const ref = useRef(null);

  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  useEffect(() => {
    const previous = document.body.style.overflow;
    const opener = document.activeElement;
    document.body.style.overflow = 'hidden';
    ref.current?.focus();
    return () => { document.body.style.overflow = previous; opener?.focus?.({ preventScroll: true }); };
  }, []);

  return ref;
}
