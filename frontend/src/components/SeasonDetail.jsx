import { useCallback, useEffect, useState } from 'react';
import { getSeason } from '../api';
import CastWithSheet from './CastWithSheet';
import StatusControl from './StatusControl';
import WinnerReveal from './WinnerReveal';
import { Urn } from './art';

export default function SeasonDetail({ number, onStatusChanged }) {
  const [season, setSeason] = useState(null);
  const [error, setError] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [winner, setWinner] = useState(null);
  const closeReveal = useCallback(() => setWinner(null), []);

  useEffect(() => {
    let live = true;
    getSeason(number).then((s) => live && setSeason(s)).catch((e) => live && setError(e.message));
    return () => { live = false; };
  }, [number]);

  async function changed(updated) {
    setActionError(null);
    try {
      const fresh = await getSeason(number);
      setSeason(fresh);
      if (updated?.status === 'watched') setWinner(fresh.cast.find((c) => c.is_winner) ?? null);
      onStatusChanged();
    } catch {
      setActionError('Could not refresh this season. Reload the page.');
    }
  }

  if (error) return <p className="muted">Could not load: {error}</p>;
  if (!season) return <p className="muted">Loading…</p>;
  const where = [season.location, season.status === 'watched' && 'Cast in finish order'].filter(Boolean).join('. ');
  return (
    <div className="detail">
      {season.themes?.includes('returnee') && <span className="badge returnee">Returnee season</span>}
      {!season.locked && where && <p className="muted where">{where}</p>}
      {season.locked ? (
        <div className="locked-card">
          <Urn />
          <h3>The votes are sealed</h3>
          <p>Cast hidden until watched. This season's cast would reveal winners of other seasons.</p>
        </div>
      ) : (
        <CastWithSheet season={season} />
      )}
      <StatusControl number={number} status={season.status} onChanged={changed} />
      {actionError && <p className="error">{actionError}</p>}
      {winner && <WinnerReveal winner={winner} season={season} onClose={closeReveal} />}
    </div>
  );
}
