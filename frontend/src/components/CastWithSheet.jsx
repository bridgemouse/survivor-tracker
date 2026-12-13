import { useState } from 'react';
import { createPortal } from 'react-dom';
import { orderCast } from '../cast';
import BioSheet from './BioSheet';
import CastStrip from './CastStrip';

export default function CastWithSheet({ season }) {
  const [selected, setSelected] = useState(null);
  const cast = orderCast(season);
  const index = selected ? cast.findIndex((c) => c.person_key === selected.key) : -1;

  function step(delta) {
    const next = cast[index + delta];
    if (next) setSelected({ ...selected, key: next.person_key });
  }

  return (
    <>
      <CastStrip cast={cast} ranked={season.status === 'watched'} onSelect={(person, trigger) => setSelected({ key: person.person_key, trigger })} />
      {/* Rendered on <body> so styles from the surrounding section cannot reach the sheet. */}
      {index >= 0 && createPortal(
        <BioSheet
          person={cast[index]}
          season={{ number: season.number, title: season.title }}
          returnFocusTo={selected.trigger}
          onClose={() => setSelected(null)}
          onPrev={index > 0 ? () => step(-1) : null}
          onNext={index < cast.length - 1 ? () => step(1) : null}
          prevName={cast[index - 1]?.name}
          nextName={cast[index + 1]?.name}
        />,
        document.body,
      )}
    </>
  );
}
