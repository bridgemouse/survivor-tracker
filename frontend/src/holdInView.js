const HOLD_MS = 5000;
const INPUT = ['pointerdown', 'wheel', 'touchstart', 'keydown'];

/**
 * Scroll an element to the top, and keep it there while what is `above` it is still arriving.
 * Lets go at the first touch or key, or after a few seconds.
 */
export default function holdInView(element, above) {
  const show = () => element.scrollIntoView?.({ block: 'start' });
  show();
  if (!window.ResizeObserver || !above) return;
  const observer = new ResizeObserver(show);
  let timer;
  const stop = () => {
    observer.disconnect();
    clearTimeout(timer);
    INPUT.forEach((type) => window.removeEventListener(type, stop));
  };
  observer.observe(above);
  timer = setTimeout(stop, HOLD_MS);
  INPUT.forEach((type) => window.addEventListener(type, stop, { passive: true }));
}
