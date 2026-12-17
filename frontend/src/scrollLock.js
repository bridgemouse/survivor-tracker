let holders = 0;
let previous = '';

/**
 * Stops the page scrolling behind an overlay. Returns the release function.
 * Counted, so overlays that close together in any order leave the page as they found it.
 */
export default function lockScroll() {
  if (holders === 0) previous = document.body.style.overflow;
  holders += 1;
  document.body.style.overflow = 'hidden';
  let held = true;
  return () => {
    if (!held) return;
    held = false;
    holders -= 1;
    if (holders === 0) document.body.style.overflow = previous;
  };
}
