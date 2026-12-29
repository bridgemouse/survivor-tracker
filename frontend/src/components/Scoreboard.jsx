import StepTable from './StepTable';

/** One torch for a person's episode, as tall as the number of votes they got right; unlit for none. */
function Torch({ episode, calls }) {
  const right = calls ? Object.values(calls).filter((c) => c.right).length : null;
  const label = right == null ? 'no vote' : `${right} right`;
  return <i className={`pt n${Math.min(right ?? 0, 4)}`} role="img" aria-label={`Episode ${episode}: ${label}`} />;
}

function Flame() {
  return <i className="flame" aria-hidden="true" />;
}

function Call({ call }) {
  if (call.picks) {
    // Two winners: a vote is right when either pick won; each pick shows how it did.
    return (
      <td className={call.right ? 'right' : ''}>
        {call.picks.map((pick, i) => (
          <span key={pick.label} className={pick.right ? 'pick won' : 'pick'}>
            {i > 0 && <span className="visually-hidden">and </span>}
            {pick.right && <Flame />}
            {pick.label}
            {pick.right && <span className="visually-hidden"> (won)</span>}
          </span>
        ))}
      </td>
    );
  }
  return (
    <td className={call.right ? 'right' : ''}>
      {call.right && <Flame />}
      {call.label}
      {call.right && <span className="visually-hidden"> (right)</span>}
    </td>
  );
}

const COLUMN = { reward: 'Reward', immunity: 'Immunity', tribal: 'Home', fire: 'Fire', final: 'Winner' };

// 'immunity2' -> 'Immunity 2'
function column(step) {
  const kind = step.replace(/\d+$/, '');
  const n = step.slice(kind.length);
  return n ? `${COLUMN[kind]} ${n}` : COLUMN[kind];
}

function happened(entry) {
  if (entry.source === null) return 'Waiting for results.';
  if (entry.live) {
    // Only what the finished steps have settled so far: no claim that nobody went home.
    const parts = [
      entry.reward.length && `${entry.reward.join(' and ')} won the reward.`,
      entry.immunity.length && `${entry.immunity.join(' and ')} won immunity.`,
      entry.exits.length && `${entry.exits.join(' and ')} went home.`,
      entry.winner && `${entry.winner} won Sole Survivor.`,
    ].filter(Boolean);
    return parts.length ? parts.join(' ') : 'Steps finished so far are scored.';
  }
  const reward = entry.reward.length ? `${entry.reward.join(' and ')} won the reward. ` : '';
  const won = entry.immunity.length ? `${entry.immunity.join(' and ')} won immunity.` : 'No immunity winner recorded.';
  const left = entry.exits.length ? `${entry.exits.join(' and ')} went home.` : 'Nobody went home.';
  const sole = entry.winner ? ` ${entry.winner} won Sole Survivor.` : '';
  return `${reward}${won} ${left}${sole}`;
}

/** The household's score: a torch per episode for each person, then what happened and who called it. */
export default function Scoreboard({ game, onTap }) {
  const { members, totals, history, me } = game;
  const scored = history.filter((e) => e.source !== null).reverse(); // oldest first, along the row
  const ranked = [...members].sort((a, b) => totals[b.id] - totals[a.id] || a.id - b.id);
  const name = (m) => (m.id === me ? 'You' : m.name);

  if (history.length === 0) {
    return <p className="muted">No episodes scored yet. Vote before your next episode.</p>;
  }
  return (
    <>
      {scored.length > 0 && (
        <>
          <table className="torch-tally">
            <caption className="visually-hidden">Season score</caption>
            <colgroup><col className="tally-name" /><col span={scored.length} /><col className="tally-total" /></colgroup>
            <tbody>
              {ranked.map((m) => (
                <tr key={m.id}>
                  <th scope="row">{name(m)}</th>
                  {scored.map((e) => <td key={e.episode}><Torch episode={e.episode} calls={e.votes[m.id]} /></td>)}
                  <td className="total">{totals[m.id]}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <th scope="row">Episode</th>
                {scored.map((e) => <td key={e.episode}>{e.episode}</td>)}
                <td />
              </tr>
            </tfoot>
          </table>
          <p className="tally-key">A torch for each episode: the taller the flame, the more votes were right.</p>
          <StepTable members={ranked} kinds={game.kinds} me={me} />
        </>
      )}
      {history.map((entry) => (
        <section key={entry.episode} className="called">
          <h3>Episode {entry.episode}{entry.live ? ', so far' : ''}</h3>
          <p>{happened(entry)}</p>
          {entry.source === 'tapped' && <p className="from">Tapped in by your household</p>}
          {Object.keys(entry.votes).length > 0 && (
            <table>
              <thead>
                <tr><td />{entry.steps.map((step) => <th key={step} scope="col">{column(step)}</th>)}</tr>
              </thead>
              <tbody>
                {members.filter((m) => entry.votes[m.id]).map((m) => (
                  <tr key={m.id}>
                    <th scope="row">{name(m)}</th>
                    {entry.steps.map((step) => (
                      entry.votes[m.id][step] ? <Call key={step} call={entry.votes[m.id][step]} /> : <td key={step}>No vote</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {entry.can_tap && (
            <button className="vote-alt" onClick={() => onTap(entry)}>
              {entry.source === 'tapped' ? `Correct episode ${entry.episode}` : `Tap in episode ${entry.episode}`}
            </button>
          )}
        </section>
      ))}
    </>
  );
}
