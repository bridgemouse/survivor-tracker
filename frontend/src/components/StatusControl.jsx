import { useCallback, useState } from 'react';
import { setStatus } from '../api';
import ConfirmVotes from './ConfirmVotes';

const OPTIONS = [
  ['unwatched', 'Not seen'],
  ['in_progress', 'Watching'],
  ['watched', 'Watched'],
];

export default function StatusControl({ number, status, onChanged }) {
  const [error, setError] = useState(null);
  const [asking, setAsking] = useState(false);

  async function save(next) {
    setError(null);
    try {
      const updated = await setStatus(number, next);
      await onChanged(updated);
    } catch {
      setError('Could not update status. Try again.');
    }
  }

  function choose(next) {
    if (next === status) return;
    if (next === 'watched') setAsking(true);
    else save(next);
  }

  const cancel = useCallback(() => setAsking(false), []);

  return (
    <div>
      <div className="segmented" role="group" aria-label="Watch status">
        {OPTIONS.map(([value, label]) => (
          <button key={value} className={value === status ? 'active' : ''} onClick={() => choose(value)}>
            {label}
          </button>
        ))}
      </div>
      {error && <p className="error">{error}</p>}
      {asking && <ConfirmVotes onCancel={cancel} onConfirm={() => { setAsking(false); save('watched'); }} />}
    </div>
  );
}
