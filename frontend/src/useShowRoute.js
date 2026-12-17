import { useCallback, useEffect, useRef, useState } from 'react';

const read = () => {
  const match = /^#watch\/(\d+)$/.exec(window.location.hash);
  return match ? Number(match[1]) : null;
};

/**
 * Which show is open, kept in the address as #watch/N so the phone's back button closes it
 * and a reload reopens it. Call opened() when a link in the app leads there.
 */
export default function useShowRoute() {
  const [number, setNumber] = useState(read);
  const fromHere = useRef(false); // set when a link here is about to open a show

  useEffect(() => {
    const sync = () => {
      const next = read();
      // Note on the history entry itself that home is behind it: this survives a reload, a ref would not.
      if (next != null && fromHere.current) window.history.replaceState({ fromHome: true }, '');
      fromHere.current = false;
      setNumber(next);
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
      // Arrived by address: going back would leave the app, so only the address is cleared.
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
    }
    setNumber(null);
  }, []);

  return { number, opened, close };
}
