import { useEffect, useState } from 'react';
import Ballot from './Ballot';
import Faces from './Faces';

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

/**
 * One vote for one step. The Reward and Immunity Challenges are won by a tribe unless one player won
 * instead; the Tribal Councils, the fire-making and the final each name a single player. It fills the show
 * screen's body and its parchment dock.
 */
export default function StepForm({ fireWins = false, step, tribes, initial, busy, problem, byPlayer, onSwitch, onLock, onCurveball, onNoReward, onAddReward, onCancel, aside, top, finish }) {
  const [tribe, setTribe] = useState(initial?.kind === 'tribe' ? initial.key : null);
  const [person, setPerson] = useState(initial?.kind === 'person' ? initial.key : null);

  // A refresh can take someone out of the list while you choose.
  useEffect(() => {
    const here = new Set(tribes.flatMap((t) => t.members.map((p) => p.person_key)));
    setTribe((was) => (was && tribes.some((t) => t.key === was) ? was : null));
    setPerson((was) => (was && here.has(was) ? was : null));
  }, [tribes]);

  const kind = kindOf(step.key);
  const council = kind !== 'reward' && kind !== 'immunity';
  const asTribe = !council && !byPlayer && tribes.length > 1;
  const everyone = tribes.flatMap((t) => t.members);
  const value = asTribe ? tribes.find((t) => t.key === tribe)?.name : everyone.find((p) => p.person_key === person)?.name.split(' ')[0];
  const lock = () => onLock(asTribe ? { tribe } : { person });
  const chosen = asTribe ? tribe != null : person != null;
  const headingId = `ask-${step.key}`;

  return (
    <>
      <div className="panel-body who-scroll show-body">
        {top}
        <section className="ask" aria-labelledby={headingId}>
          <h3 id={headingId}>{kind === 'fire' && !fireWins ? 'Who goes home?' : QUESTION[kind]}</h3>
          {asTribe ? (
            <div className="segmented" role="group" aria-label="Tribes">
              {tribes.map((t) => (
                <button key={t.key} className={tribe === t.key ? 'active' : ''} aria-pressed={tribe === t.key} onClick={() => setTribe(t.key)}>
                  <i aria-hidden="true" style={{ background: t.color }} />{t.name}
                </button>
              ))}
            </div>
          ) : (
            <div className="who-body"><Faces tribes={tribes} pressed={(k) => person === k} onPick={setPerson} /></div>
          )}
          <div className="alt-row">
          {!council && tribes.length > 1 && (
            <button className="vote-alt" onClick={() => onSwitch(!byPlayer)}>
              {byPlayer ? 'A tribe won instead' : 'One player won instead'}
            </button>
          )}
          {step.key === 'reward' && onNoReward && (
            <button className="vote-alt" onClick={onNoReward}>There was no reward challenge</button>
          )}
          {step.key === 'immunity' && onAddReward && (
            <button className="vote-alt" onClick={onAddReward}>There was a reward challenge</button>
          )}
          </div>
        </section>
      </div>
      <div className="panel-foot who-foot">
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
      </div>
    </>
  );
}
