import { useEffect, useRef, useState } from 'react';
import Ballot from './Ballot';
import Faces from './Faces';
import Page from './Page';

const toggled = (list, item) => (list.includes(item) ? list.filter((x) => x !== item) : [...list, item]);
const kindOf = (key) => key.replace(/\d+$/, '');

// What is asked when the data has no result for the step, and what the result is called once it is in.
const ASK = {
  reward: 'Who won the reward?',
  immunity: 'Who won immunity?',
  tribal: 'Who went home?',
  choice: 'Who was saved from fire-making?',
  fire: 'Who lost fire-making?',
  final: 'Who won Sole Survivor?',
};
const ROW = { reward: 'Reward', immunity: 'Immunity', tribal: 'Went home', choice: 'Saved', fire: 'Went home', final: 'Sole Survivor' };

/**
 * Finishing one step. When the data already has its result, there is only the question of being sure. When it does
 * not, the result is asked for here, then confirmed. Nothing is saved until the person says yes.
 */
export default function FinishStep({ step, tribes, busy, problem, onFinish, onCancel, top, follow = false, preview = null, summary = '', members = [], me = null }) {
  const kind = kindOf(step.key);
  const two = Boolean(step.two);
  const byTribe = (kind === 'reward' || kind === 'immunity') && tribes.length > 1 && !two;
  const single = kind === 'choice' || kind === 'fire' || kind === 'final';
  const [phase, setPhase] = useState(step.known ? 'confirm' : 'form');
  const [asPlayer, setAsPlayer] = useState(!byTribe);
  const [wonTribes, setWonTribes] = useState([]);
  const [people, setPeople] = useState([]);

  const everyone = tribes.flatMap((t) => t.members);
  const first = (k) => everyone.find((p) => p.person_key === k)?.name.split(' ')[0];
  const tribeName = (k) => tribes.find((t) => t.key === k)?.name;
  const shown = [...wonTribes.map(tribeName), ...people.map(first)].filter(Boolean).join(' and ');
  const complete = two ? people.length === 2 : wonTribes.length + people.length > 0;

  // Two winners: a third pick takes the first one off.
  const pickPerson = (k) => setPeople(single ? (people.includes(k) ? [] : [k])
    : two ? (people.includes(k) ? people.filter((x) => x !== k) : [...people, k].slice(-2)) : toggled(people, k));
  const switchTo = (toPlayer) => { setAsPlayer(toPlayer); setWonTribes([]); setPeople([]); };
  const heading = `ask-finish-${step.key}`;
  const ask = useRef(null);
  const end = useRef(null);
  useEffect(() => { if (follow) ask.current?.scrollIntoView?.({ block: 'start' }); }, [follow, phase]);
  // Choosing the winners brings the button up, so it is never off the bottom of the screen.
  const was = useRef(shown);
  useEffect(() => {
    if (shown && shown !== was.current) end.current?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' });
    was.current = shown;
  }, [shown]);

  const ending = (
    <>
      {phase === 'form' ? (
        <Ballot label="What happened" rows={[[ROW[kind], shown || undefined]]}>
          {problem && <p className="vote-problem" role="alert">{problem}</p>}
          <button className="bold" disabled={!complete} onClick={() => setPhase('confirm')}>Continue</button>
        </Ballot>
      ) : (
        <>
          {problem && <p className="vote-problem" role="alert">{problem}</p>}
          <button className="finish" disabled={busy}
            onClick={() => onFinish(step.known ? {} : { tribes: wonTribes, people })}>Yes, finish {step.label}</button>
        </>
      )}
      <div className="under-row">
        {phase === 'confirm' && !step.known && <button className="vote-alt" onClick={() => setPhase('form')}>Change the result</button>}
        <button className="vote-alt" onClick={onCancel}>Go back</button>
      </div>
    </>
  );

  return (
    <Page ref={end} end={ending}>
        {top}
        {phase === 'form' ? (
          <section className="ask" aria-labelledby={heading} ref={ask}>
            <h3 id={heading}>{ASK[kind]}{two && ' Pick two.'}</h3>
            {byTribe && !asPlayer ? (
              <div className="segmented" role="group" aria-label="Tribes">
                {tribes.map((t) => (
                  <button key={t.key} className={wonTribes.includes(t.key) ? 'active' : ''} aria-pressed={wonTribes.includes(t.key)}
                    onClick={() => setWonTribes(toggled(wonTribes, t.key))}>
                    <i aria-hidden="true" style={{ background: t.color }} />{t.name}
                  </button>
                ))}
              </div>
            ) : (
              <div className="who-body"><Faces tribes={tribes} pressed={(k) => people.includes(k)} onPick={pickPerson} /></div>
            )}
            {byTribe && (
              <button className="vote-alt" onClick={() => switchTo(!asPlayer)}>
                {asPlayer ? 'A tribe won instead' : 'One player won instead'}
              </button>
            )}
          </section>
        ) : (
          <section className="ask" aria-labelledby={heading} ref={ask}>
            <h3 id={heading}>Finish {step.label}?</h3>
            {preview ? (
              <>
                <p className="how-ended">{summary}</p>
                <ul className="step-points" aria-label="Points for this step">
                  {members.map((m) => {
                    const call = preview.calls[m.id];
                    return (
                      <li key={m.id} className={call?.right ? 'right' : ''}>
                        <span>{m.id === me ? 'You' : m.name}</span>
                        <b>{call ? call.label : 'No vote'}</b>
                        <em>{call?.right ? '1 point' : 'No point'}</em>
                      </li>
                    );
                  })}
                </ul>
              </>
            ) : (
              <p className="vote-lead">
                {step.known
                  ? 'The result comes from the data, and your votes for this step are scored.'
                  : `${ROW[kind]}: ${shown}. Your votes for this step are scored against it.`}
              </p>
            )}
          </section>
        )}
    </Page>
  );
}
