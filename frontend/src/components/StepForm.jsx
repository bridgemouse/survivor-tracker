import { useEffect, useRef, useState } from 'react';
import Ballot from './Ballot';
import Faces from './Faces';
import Page from './Page';

const QUESTION = {
  reward: 'Who wins the reward?',
  immunity: 'Who wins immunity?',
  tribal: 'Who goes home?',
  choice: 'Who will they save from fire-making?',
  fire: 'Who wins fire-making?',
  final: 'Who wins Sole Survivor?',
};

// The step key without its number: 'immunity2' is the second immunity challenge.
const kindOf = (key) => key.replace(/\d+$/, '');

// Two picks at most: choosing a third takes the first one off.
const withPick = (list, key) => (list.includes(key) ? list.filter((k) => k !== key) : [...list, key].slice(-2));

/**
 * One vote for one step. The Reward and Immunity Challenges are won by a tribe unless one player won
 * instead; the Tribal Councils, the fire-making and the final each name a single player. It fills the show
 * screen's body and its parchment dock.
 */
export default function StepForm({ fireWins = false, step, tribes, initial, busy, problem, byPlayer, onSwitch, onTwo, onLock, onCurveball, onNoReward, onAddReward, onCancel, aside, top, finish, follow = false }) {
  const [tribe, setTribe] = useState(initial?.kind === 'tribe' ? initial.key : null);
  const [person, setPerson] = useState(initial?.kind === 'person' ? initial.key : null);
  const [pair, setPair] = useState(initial?.kind === 'people' ? initial.keys : []);

  // A refresh can take someone out of the list while you choose.
  useEffect(() => {
    const here = new Set(tribes.flatMap((t) => t.members.map((p) => p.person_key)));
    setTribe((was) => (was && tribes.some((t) => t.key === was) ? was : null));
    setPerson((was) => (was && here.has(was) ? was : null));
    setPair((was) => was.filter((k) => here.has(k)));
  }, [tribes]);

  const kind = kindOf(step.key);
  const council = kind !== 'reward' && kind !== 'immunity';
  const two = Boolean(step.two);
  const asTribe = !council && !byPlayer && !two && tribes.length > 1;
  const everyone = tribes.flatMap((t) => t.members);
  const first = (k) => everyone.find((p) => p.person_key === k)?.name.split(' ')[0];
  const value = asTribe ? tribes.find((t) => t.key === tribe)?.name : two ? pair.map(first).join(' and ') : first(person);
  const lock = () => onLock(asTribe ? { tribe } : two ? { people: pair } : { person });
  const chosen = asTribe ? tribe != null : two ? pair.length === 2 : person != null;
  const headingId = `ask-${step.key}`;
  const ask = useRef(null);
  const end = useRef(null);

  // A step that follows finished ones starts at its question, with what has happened above it.
  useEffect(() => { if (follow) ask.current?.scrollIntoView?.({ block: 'start' }); }, [follow]);
  // Choosing someone brings the ballot up, so the lock is never off the bottom of the screen.
  const was = useRef(value);
  useEffect(() => {
    if (value && value !== was.current) end.current?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' });
    was.current = value;
  }, [value]);

  const ending = (
    <>
      <Ballot label="Your vote" rows={[[step.label, value]]}>
        {problem && <p className="vote-problem" role="alert">{problem}</p>}
        <button className="bold" disabled={!chosen || busy} onClick={lock}>Lock in my vote</button>
      </Ballot>
      <div className="under-row">
        <button className="vote-alt" onClick={onCurveball}>Change the steps</button>
        {aside}
        {onCancel && <button className="vote-alt" onClick={onCancel}>Cancel</button>}
        {finish && <div className="finish-alt">{finish}</div>}
      </div>
    </>
  );

  return (
    <Page ref={end} end={ending}>
        {top}
        <section className="ask" aria-labelledby={headingId} ref={ask}>
          <h3 id={headingId}>{kind === 'fire' && !fireWins ? 'Who goes home?' : QUESTION[kind]}{two && ' Pick two.'}</h3>
          {asTribe ? (
            <div className="segmented" role="group" aria-label="Tribes">
              {tribes.map((t) => (
                <button key={t.key} className={tribe === t.key ? 'active' : ''} aria-pressed={tribe === t.key} onClick={() => setTribe(t.key)}>
                  <i aria-hidden="true" style={{ background: t.color }} />{t.name}
                </button>
              ))}
            </div>
          ) : (
            <div className="who-body">
              <Faces tribes={tribes} pressed={(k) => (two ? pair.includes(k) : person === k)}
                onPick={two ? (k) => setPair((was) => withPick(was, k)) : setPerson} />
            </div>
          )}
          <div className="alt-row">
          {!council && tribes.length > 1 && !two && (
            <button className="vote-alt" onClick={() => onSwitch(!byPlayer)}>
              {byPlayer ? 'A tribe won instead' : 'One player won instead'}
            </button>
          )}
          {kind === 'immunity' && onTwo && (byPlayer || two || tribes.length < 2) && (
            <button className="vote-alt" onClick={() => onTwo(!two)}>{two ? 'Only one player won' : 'Two players won'}</button>
          )}
          {step.key === 'reward' && onNoReward && (
            <button className="vote-alt" onClick={onNoReward}>There was no reward challenge</button>
          )}
          {step.key === 'immunity' && onAddReward && (
            <button className="vote-alt" onClick={onAddReward}>There was a reward challenge</button>
          )}
          </div>
        </section>
    </Page>
  );
}
