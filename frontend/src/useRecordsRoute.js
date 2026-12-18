import { useCallback, useEffect, useRef, useState } from 'react';

const read = () => window.location.hash === '#records';

/**
 * Whether the record book is open, kept in the address as #records so the phone's back button closes it and a reload
 * reopens it. Call opened() when a link in the app leads there.
 */
export default function useRecordsRoute() {
  const [open, setOpen] = useState(read);
  const fromHere = useRef(false);

  useEffect(() => {
    const sync = () => {
      const next = read();
      if (next && fromHere.current) window.history.replaceState({ fromHome: true }, '');
      fromHere.current = false;
      setOpen(next);
    };
    window.addEventListener('hashchange', sync);
    window.addEventListener('popstate', sync);
    return () => {
      window.removeEventListener('hashchange', sync);
      window.removeEventListener('popstate', sync);
    };
  }, []);

  const opened = useCallback(() => { fromHere.current = true; }, []);

  const close = useCallback(() => {
    if (window.history.state?.fromHome) {
      window.history.back();
    } else {
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
    }
    setOpen(false);
  }, []);

  return { open, opened, close };
}
