import { useEffect, useRef, useState } from 'react';

const read = () => {
  const match = /^#season\/(\d+)$/.exec(window.location.hash);
  return match ? Number(match[1]) : null;
};

/**
 * Which season card is open, kept in the address as #season/N so a reload or a shared link opens it again.
 * The address is replaced, never pushed: the back button does not step through cards.
 */
export default function useSeasonHash() {
  const [number, setNumber] = useState(read);
  const latest = useRef(number);
  latest.current = number;

  useEffect(() => {
    const write = () => {
      const { hash, pathname, search } = window.location;
      if (hash.startsWith('#watch/') || hash === '#records') return; // a show or the record book is open over the list, and its address wins
      const want = latest.current == null ? '' : `#season/${latest.current}`;
      // The mark tells our own history entries from one the browser just made for a typed address.
      if (hash !== want || !window.history.state?.card) {
        window.history.replaceState({ ...window.history.state, card: true }, '', pathname + search + want);
      }
    };
    const onPop = () => {
      const typed = read();
      if (typed != null && !window.history.state?.card) {
        latest.current = typed;
        setNumber(typed);
        document.getElementById(`season-${typed}`)?.scrollIntoView?.({ block: 'start' });
      }
      // Otherwise this is a return from a show, to an older address that may name a different card.
      write();
    };
    write();
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, [number]);

  return [number, setNumber];
}
