import { forwardRef } from 'react';

/**
 * The Picks tab is one page that scrolls: what has happened and what is being asked come first, and `end` (the
 * parchment ballot, its buttons and the quiet links) comes last on it. Nothing is docked above the tab bar, so
 * the page just grows downward as the episode is played.
 */
const Page = forwardRef(function Page({ children, end }, endRef) {
  return (
    <div className="panel-body who-scroll show-body">
      {children}
      {end && <div className="page-end" ref={endRef}>{end}</div>}
    </div>
  );
});

export default Page;
