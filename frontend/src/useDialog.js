import { useEffect, useRef } from 'react';
import lockScroll from './scrollLock';

/** Escape to close, no page scrolling behind, focus moved in and handed back. */
export default function useDialog(onClose) {
  const ref = useRef(null);

  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  useEffect(() => {
    const opener = document.activeElement;
    const release = lockScroll();
    ref.current?.focus();
    return () => { release(); opener?.focus?.({ preventScroll: true }); };
  }, []);

  return ref;
}
