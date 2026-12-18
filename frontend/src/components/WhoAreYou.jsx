import { useRef, useState } from 'react';
import { addViewer, pickViewer } from '../api';
import { listNames } from '../session';
import title from '../assets/title.webp';

const REFUSALS = {
  bad_name: 'Enter a name of up to 24 characters.',
  name_taken: 'That name is taken. If it’s you, tap it above.',
  no_such_household: 'That group is gone. Choose again.',
};

/** First visit on a device: tap your name, or add yourself. A name is not a password. */
export default function WhoAreYou({ households, onDone }) {
  const [name, setName] = useState('');
  const [join, setJoin] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const input = useRef(null);
  // A group that has since gone falls back to a list of your own, and shows as chosen.
  const joining = households.some((h) => h.id === join) ? join : null;

  async function send(request, refusal) {
    setBusy(true);
    setError(null);
    try {
      await request();
      await onDone();
    } catch (failure) {
      setError(refusal(failure));
    } finally {
      setBusy(false); // if the app could not be reloaded, the page is still here and must work
    }
  }

  const pick = (id) => send(() => pickViewer(id), () => {
    onDone(); // the names on screen may be out of date
    return 'Could not sign you in. Try again.';
  });

  function add(event) {
    event.preventDefault();
    if (!name.trim()) {
      setError(REFUSALS.bad_name);
      input.current.focus();
      return;
    }
    send(() => addViewer(name.trim(), joining), (failure) => {
      if (failure.code === 'no_such_household') onDone();
      return REFUSALS[failure.code] ?? 'Could not save. Try again.';
    });
  }

  return (
    <main className="app who-gate">
      <img className="gate-title" src={title} alt="Survivor Tracker" width="1080" height="122" />
      <h1>Who are you?</h1>
      {households.map((household) => (
        <ul key={household.id} className="gate-group" aria-label={listNames(household.viewers)}>
          {household.viewers.map((v) => (
            <li key={v.id}><button onClick={() => pick(v.id)} disabled={busy}>{v.name}</button></li>
          ))}
        </ul>
      ))}
      <form onSubmit={add} noValidate>
        {households.length > 0 && <h2>New here?</h2>}
        <label htmlFor="viewer-name">Your name</label>
        <input id="viewer-name" ref={input} name="name" autoComplete="given-name" maxLength={24} enterKeyHint="go"
          value={name} onChange={(e) => setName(e.target.value)} />
        {households.length > 0 && (
          <fieldset>
            <legend>Your watched list</legend>
            {[{ id: null, label: 'Start my own list' },
              ...households.map((h) => ({ id: h.id, label: `Watch with ${listNames(h.viewers)}` }))].map((choice) => (
                <label key={choice.id ?? 'own'}>
                  <input type="radio" name="join" checked={joining === choice.id} onChange={() => setJoin(choice.id)} />
                  {choice.label}
                </label>
            ))}
          </fieldset>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        <button className="bold" type="submit" disabled={busy}>Continue</button>
      </form>
    </main>
  );
}
