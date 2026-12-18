import { useEffect, useState } from 'react';
import Ballot from './Ballot';
import Faces from './Faces';

const toggled = (list, item) => (list.includes(item) ? list.filter((x) => x !== item) : [...list, item]);

function Question({ id, title, tribes, byPlayer, onSwitch, wonTribes, wonPeople, onTribe, onPerson }) {
  return (
    <section className="ask" aria-labelledby={id}>
      <h3 id={id}>{title}</h3>
      {!byPlayer ? (
        <div className="segmented" role="group" aria-label="Tribes">
          {tribes.map((t) => (
            <button key={t.key} className={wonTribes.includes(t.key) ? 'active' : ''} aria-pressed={wonTribes.includes(t.key)}
              onClick={() => onTribe(t.key)}>
              <i aria-hidden="true" style={{ background: t.color }} />{t.name}
            </button>
          ))}
        </div>
      ) : (
        <div className="who-body"><Faces tribes={tribes} pressed={(k) => wonPeople.includes(k)} onPick={onPerson} /></div>
      )}
      {tribes.length > 1 && (
        <button className="vote-alt" onClick={() => onSwitch(!byPlayer)}>{byPlayer ? 'A tribe won instead' : 'One player won instead'}</button>
      )}
    </section>
  );
}

/**
 * What happened in an episode the official results do not cover yet. Several tribes or players may have won,
 * and any number (or nobody) may have gone home. A Reward Challenge section is there when there was one.
 */
export default function ResultForm({ tribes, episode, busy, problem, action, withReward = false, withWinner = false, onSubmit, onCancel }) {
  const [reward, setReward] = useState(withReward);
  const [winner, setWinner] = useState(null); // the Sole Survivor, when the episode had a Final Tribal Council
  const [rewardByPlayer, setRewardByPlayer] = useState(tribes.length < 2);
  const [immunityByPlayer, setImmunityByPlayer] = useState(tribes.length < 2);
  const [rewardTribes, setRewardTribes] = useState([]);
  const [rewardPeople, setRewardPeople] = useState([]);
  const [wonTribes, setWonTribes] = useState([]);
  const [wonPeople, setWonPeople] = useState([]);
  const [leaving, setLeaving] = useState([]);
  // Nobody going home must be said, so that forgetting to choose is not saved as it.
  const [nobody, setNobody] = useState(false);

  // A refresh can take someone out of the list while you choose.
  useEffect(() => {
    const here = new Set(tribes.flatMap((t) => t.members.map((p) => p.person_key)));
    const keys = (list) => list.filter((k) => tribes.some((t) => t.key === k));
    const people = (list) => list.filter((k) => here.has(k));
    setRewardTribes(keys);
    setWonTribes(keys);
    setRewardPeople(people);
    setWonPeople(people);
    setLeaving(people);
    setWinner((was) => (was && here.has(was) ? was : null));
  }, [tribes]);

  const everyone = tribes.flatMap((t) => t.members);
  const first = (key) => everyone.find((p) => p.person_key === key)?.name.split(' ')[0];
  const tribeName = (key) => tribes.find((t) => t.key === key)?.name;
  const list = (parts) => parts.filter(Boolean).join(' and ');
  const switchReward = (toPlayer) => { setRewardByPlayer(toPlayer); setRewardTribes([]); setRewardPeople([]); };
  const switchImmunity = (toPlayer) => { setImmunityByPlayer(toPlayer); setWonTribes([]); setWonPeople([]); };

  const rewardDone = !reward || rewardTribes.length + rewardPeople.length > 0;
  const complete = wonTribes.length + wonPeople.length > 0 && rewardDone && (leaving.length > 0 || nobody);
  const rows = [
    ...(reward ? [['Reward', list([...rewardTribes.map(tribeName), ...rewardPeople.map(first)])]] : []),
    ['Immunity', list([...wonTribes.map(tribeName), ...wonPeople.map(first)])],
    ['Went home', nobody ? 'Nobody' : list(leaving.map(first))],
    ...(withWinner ? [['Sole Survivor', winner ? first(winner) : undefined]] : []),
  ];
  const submit = () => onSubmit({
    tribes: wonTribes, people: wonPeople, exits: leaving,
    reward_tribes: reward ? rewardTribes : [], reward_people: reward ? rewardPeople : [],
    ...(withWinner && winner ? { winner } : {}),
  });

  return (
    <>
      <div className="panel-body who-scroll show-body">
        <p className="vote-lead">Results aren’t out yet. Tap what you saw, and the official results replace it when they arrive.</p>
        {reward ? (
          <>
            <Question id="ask-reward" title="Who won the reward?" tribes={tribes} byPlayer={rewardByPlayer} onSwitch={switchReward}
              wonTribes={rewardTribes} wonPeople={rewardPeople}
              onTribe={(k) => setRewardTribes(toggled(rewardTribes, k))} onPerson={(k) => setRewardPeople(toggled(rewardPeople, k))} />
            <button className="vote-alt" onClick={() => setReward(false)}>There was no reward challenge</button>
          </>
        ) : (
          <button className="vote-alt" onClick={() => setReward(true)}>There was a reward challenge</button>
        )}
        <Question id="ask-immunity" title="Who won immunity?" tribes={tribes} byPlayer={immunityByPlayer} onSwitch={switchImmunity}
          wonTribes={wonTribes} wonPeople={wonPeople}
          onTribe={(k) => setWonTribes(toggled(wonTribes, k))} onPerson={(k) => setWonPeople(toggled(wonPeople, k))} />
        <section className="ask" aria-labelledby="ask-home">
          <h3 id="ask-home">Who went home?</h3>
          <div className="who-body">
            <Faces tribes={tribes} pressed={(k) => leaving.includes(k)}
              onPick={(k) => { setNobody(false); setLeaving(toggled(leaving, k)); }} />
          </div>
          <button className="vote-alt" onClick={() => { setNobody(true); setLeaving([]); }}>Nobody went home</button>
        </section>
        {withWinner && (
          <section className="ask" aria-labelledby="ask-winner">
            <h3 id="ask-winner">Who won Sole Survivor?</h3>
            <div className="who-body">
              <Faces tribes={tribes} pressed={(k) => winner === k} onPick={(k) => setWinner(winner === k ? null : k)} />
            </div>
          </section>
        )}
      </div>
      <div className="panel-foot who-foot">
        <Ballot label="What happened" rows={rows}>
          {problem && <p className="vote-problem" role="alert">{problem}</p>}
          <button className="bold" disabled={!complete || busy} onClick={submit}>{action ?? `Save and finish episode ${episode}`}</button>
        </Ballot>
        {onCancel && <button className="vote-alt" onClick={onCancel}>Cancel</button>}
      </div>
    </>
  );
}
