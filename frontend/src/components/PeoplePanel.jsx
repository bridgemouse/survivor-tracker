import { useContext, useRef, useState } from 'react';
import { removeViewer } from '../api';
import { Session } from '../session';

/** For the first household: take out a name added by mistake. */
export default function PeoplePanel() {
  const { viewer, households, reload } = useContext(Session);
  const [asking, setAsking] = useState(null);
  const [failed, setFailed] = useState(null);
  const returnTo = useRef(null); // the button to focus again after "Keep"

  async function remove(person) {
    setFailed(null);
    try {
      await removeViewer(person.id);
      setAsking(null);
      await reload();
    } catch {
      setFailed(person.name);
      reload?.(); // the list may be what was wrong, such as someone already gone
    }
  }

  function keep(id) {
    returnTo.current = id;
    setAsking(null);
    setFailed(null);
  }

  return (
    <section aria-labelledby="people-heading">
      <h3 id="people-heading">People</h3>
      <ul className="people">
        {households.flatMap((household) => household.viewers.map((person) => (
          <li key={person.id}>
            <span>{person.name}</span>
            {person.id === viewer.id && <span className="muted">You</span>}
            {person.id !== viewer.id && person.owner && <span className="muted">Owner</span>}
            {person.id !== viewer.id && !person.owner && asking !== person.id && (
              <button className="chip" aria-label={`Remove ${person.name}`} onClick={() => setAsking(person.id)}
                ref={(node) => { if (node && returnTo.current === person.id) { node.focus(); returnTo.current = null; } }}>
                Remove
              </button>
            )}
            {asking === person.id && (
              <div className="confirm">
                {household.viewers.length === 1 && household.id !== viewer.household_id && (
                  <p className="muted">Their watched list is deleted too.</p>
                )}
                <button className="chip" autoFocus onClick={() => remove(person)}>Yes, remove {person.name}</button>
                <button className="chip" onClick={() => keep(person.id)}>Keep</button>
              </div>
            )}
          </li>
        )))}
      </ul>
      {failed && <p className="error" role="alert">Could not remove {failed}. Try again.</p>}
    </section>
  );
}
