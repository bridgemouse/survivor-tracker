import { useCallback, useEffect, useState } from 'react';
import { getGame, putFinishStep, putResult, putSteps, putUndo, putVote } from '../api';
import { Urn } from './art';
import Ballot from './Ballot';
import CurveballSheet from './CurveballSheet';
import ResultForm from './ResultForm';
import Scoreboard from './Scoreboard';
import FinishStep from './FinishStep';
import StepForm from './StepForm';

const POLL_MS = 5000;

const REFUSALS = {
  frozen: 'Both votes are in, so yours can’t change.',
  closed: 'Voting has closed for this episode.',
  official: 'The official results just arrived, so there is nothing to type in.',
  not_ready: 'That step isn’t open yet.',
  same_person: 'You already chose them at the other council.',
  no_such_step: 'That step was switched off.',
  already_added: 'That step is already there.',
  already_done: 'That step was already finished.',
  outcome_needed: 'Say what happened first.',
  not_offered: 'That choice isn’t available any more. Pick again.',
  not_reached: 'That episode hasn’t been reached yet.',
  nothing_to_undo: 'There is nothing to undo.',
  two_needed: 'Pick two players for this step.',
  has_votes: 'Someone has already voted in this step, so it can’t change.',
  no_episode_data: 'The season’s episode data isn’t ready.',
};

/** The steps of the episode as torches: lit once read, outlined for the one in play, bare for those still to come. */
function StepTrack({ steps, current }) {
  return (
    <ol className="step-track" aria-label="Steps">
      {steps.map((s) => {
        const state = s.done ? 'done' : s.opened ? 'now' : 'next';
        return (
          <li key={s.key} className={state} aria-current={s === current ? 'step' : undefined}>
            <span className="mark" aria-hidden="true"><i className={state === 'next' ? 'stick' : `flame ${state}`} /></span>
            <span>{s.label}</span>
            {state === 'next' && <small className="visually-hidden">Opens after the last step</small>}
          </li>
        );
      })}
    </ol>
  );
}

/**
 * The Picks tab: vote a step at a time while you watch, type in what happened when the results are not out,
 * and the household's score. It fills both slots of the show screen, the body and the foot.
 */
export default function PicksPanel({ season, episode, finish, onMoved }) {
  const [game, setGame] = useState(null);
  const [failed, setFailed] = useState(false);
  const [view, setView] = useState('episode');
  const [changing, setChanging] = useState(false);
  const [typing, setTyping] = useState(null); // an earlier episode whose results are being typed in
  const [finishing, setFinishing] = useState(null); // the step being finished
  const [sheet, setSheet] = useState(false);
  const [byPlayer, setByPlayer] = useState([]); // the steps where one player won instead of a tribe
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(null);

  const load = useCallback(
    () => getGame(season).then((result) => { setGame(result); setFailed(false); return result; }).catch(() => setFailed(true)),
    [season],
  );
  useEffect(() => { setChanging(false); setTyping(null); setFinishing(null); setSheet(false); setByPlayer([]); setProblem(null); load(); }, [load, episode]);

  // Another phone may have voted or opened the next step.
  useEffect(() => {
    window.addEventListener('focus', load);
    return () => window.removeEventListener('focus', load);
  }, [load]);
  const playing = Boolean(game && game.me && game.open && game.members.length > 1);
  useEffect(() => {
    if (!playing) return undefined;
    // A hidden tab waits quietly; coming back to it reads the game again.
    const timer = setInterval(() => { if (document.visibilityState !== 'hidden') load(); }, POLL_MS);
    const shown = () => { if (document.visibilityState === 'visible') load(); };
    document.addEventListener('visibilitychange', shown);
    return () => { clearInterval(timer); document.removeEventListener('visibilitychange', shown); };
  }, [playing, load]);

  async function send(request, onDone) {
    setBusy(true);
    setProblem(null);
    try {
      onDone(await request());
    } catch (error) {
      setProblem(REFUSALS[error.code] ?? 'Could not save that. Check your connection and try again.');
      if (error.code) load();
    } finally {
      setBusy(false);
    }
  }

  if (failed && !game) {
    return (
      <>
        <div className="panel-body who-scroll show-body">
          <p className="error">Could not load the picks. <button className="chip" onClick={load}>Try again</button></p>
        </div>
        <div className="panel-foot who-foot">{finish}</div>
      </>
    );
  }
  if (!game) return <div className="panel-body who-scroll show-body"><p className="muted">Loading…</p></div>;

  if (game.data !== 'ready') {
    return (
      <>
        <div className="panel-body who-scroll show-body"><p className="muted">Voting needs the season’s episode data. Open settings and press Refresh data.</p></div>
        <div className="panel-foot who-foot">{finish}</div>
      </>
    );
  }

  // A watched season: what was played and the score, with nothing left to vote on.
  if (game.review) {
    return (
      <div className="panel-body who-scroll show-body">
        <Scoreboard game={game} onTap={() => {}} />
      </div>
    );
  }

  const { me, steps, members } = game;
  const name = (m) => (m.id === me ? 'You' : m.name);
  const switcher = (
    <div className="segmented picks-view" role="group" aria-label="Picks view">
      {[['episode', 'This episode'], ['score', 'Score']].map(([id, label]) => (
        <button key={id} className={view === id ? 'active' : ''} aria-pressed={view === id} onClick={() => setView(id)}>{label}</button>
      ))}
    </div>
  );
  const lastScored = game.history.find((e) => e.episode === game.episode - 1 && e.points[me] != null);
  const recap = lastScored && (
    <button className="vote-alt last-points" aria-label={`Episode ${lastScored.episode}: you got ${lastScored.points[me]} right. See the score`}
      onClick={() => setView('score')}>
      Episode {lastScored.episode}: you got {lastScored.points[me]} right. See the score
    </button>
  );

  // The finished button pressed too soon: the episode just finished can be reopened until the next is played.
  const undo = game.undo && me && (
    <div className="undo">
      {game.undo.kind === 'reopen' && (
        <p className="muted">Voting closed because episode {game.undo.episode} was already finished.</p>
      )}
      <button className="vote-alt" disabled={busy}
        onClick={() => send(() => putUndo(season), (next) => { setGame(next); onMoved(); })}>
        {game.undo.kind === 'reopen'
          ? `Reopen voting for episode ${game.undo.episode}`
          : `Undo finishing episode ${game.undo.episode}`}
      </button>
    </div>
  );

  if (view === 'score') {
    return (
      <>
        <div className="panel-body who-scroll show-body">
          {switcher}
          <Scoreboard game={game} onTap={(entry) => { setTyping(entry.episode); setView('episode'); }} />
        </div>
        <div className="panel-foot who-foot">{finish}</div>
      </>
    );
  }

  // Results typed in for an earlier episode, from the score. Official results can arrive meanwhile; then there is
  // nothing left to type.
  const entry = typing != null ? game.history.find((e) => e.episode === typing) : null;
  if (entry?.tribes) {
    return (
      <ResultForm
        tribes={entry.tribes} episode={typing} busy={busy} problem={problem}
        withWinner={entry.steps.some((k) => k === 'final')}
        action={`Save episode ${typing}`}
        onCancel={() => { setTyping(null); setProblem(null); }}
        onSubmit={(body) => send(
          () => putResult(season, { episode: typing, ...body }),
          (next) => { setGame(next); setTyping(null); },
        )}
      />
    );
  }

  const current = steps.find((s) => s.opened && !s.done);
  const mine = (step) => game.votes[step.key]?.[me];
  const votesOf = (s) => members.map((m) => {
    const vote = game.votes[s.key]?.[m.id];
    return `${name(m)}: ${vote ? vote.label : 'no vote'}`;
  }).join(', ');
  // What has happened so far in the episode: each finished step with its result and who voted what.
  const recapLine = (s) => {
    const who = s.result.join(' and ');
    const kind = s.key.replace(/\d+$/, '');
    if (!who) return 'Finished.';
    return {
      reward: `${who} won the reward.`, immunity: `${who} won immunity.`, tribal: `${who} went home.`,
      choice: `${who} was saved from fire-making.`, fire: `${who} lost fire-making and went home.`,
      final: `${who} won Sole Survivor.`,
    }[kind] ?? who;
  };
  const finishedSteps = steps.filter((s) => s.done);
  const sofar = finishedSteps.length > 0 && (
    <section className="so-far" aria-label="So far this episode">
      <h3>So far this episode</h3>
      {finishedSteps.map((s) => (
        <div key={s.key} className="so-far-step">
          <p><b>{s.label}.</b> {recapLine(s)}</p>
          <small className="muted">{votesOf(s)}</small>
        </div>
      ))}
    </section>
  );
  const top = (
    <>
      {switcher}
      {undo}
      {recap}
      <StepTrack steps={steps} current={current} />
      {sofar}
    </>
  );
  // Who is offered at a step: not those who went home, are immune or were saved by what earlier steps settled.
  const offered = (step) => game.tribes
    .map((t) => ({ ...t, members: t.members.filter((p) => !step.excluded.includes(p.person_key)) }))
    .filter((t) => t.members.length > 0);

  // A vote for one player is changed among the players, not behind a tribe the vote never named.
  const change = (step) => {
    if (mine(step).kind === 'person') setByPlayer((was) => (was.includes(step.key) ? was : [...was, step.key]));
    setChanging(true);
  };
  const toggle = (key, value) => send(
    () => putSteps(season, { episode: game.episode, [key]: value }),
    (next) => setGame(next),
  );
  // Two players won this immunity: each person picks two. It is kept for the step, so it holds for the others too.
  const setTwo = (key, on) => {
    if (on) setByPlayer((was) => (was.includes(key) ? was : [...was, key]));
    const others = steps.filter((s) => s.two && s.key !== key).map((s) => s.key);
    return send(() => putSteps(season, { episode: game.episode, two_winners: on ? [...others, key] : others }), (next) => setGame(next));
  };
  const sheetNode = sheet && (
    <CurveballSheet
      flags={game.flags} busy={busy}
      canSwitchImmunity={/^immunity\d*$/.test(current?.key ?? '') && game.tribes.length > 1 && !byPlayer.includes(current.key)}
      onSwitchImmunity={() => { setByPlayer([...byPlayer, current.key]); setSheet(false); }}
      onToggle={toggle} onClose={() => setSheet(false)}
      onAdd={(kind) => send(() => putSteps(season, { episode: game.episode, add: kind }), (next) => { setGame(next); setSheet(false); })}
      onRemoveLast={() => send(() => putSteps(season, { episode: game.episode, remove_last: true }), (next) => { setGame(next); setSheet(false); })}
    />
  );

  if (me && game.open) {
    if (current && finishing === current.key) {
      return (
        <>
          <FinishStep
            key={`${current.key}-${current.known}`} step={current} tribes={offered(current)} busy={busy} problem={problem} top={top}
            onCancel={() => { setFinishing(null); setProblem(null); }}
            onFinish={(result) => send(
              () => putFinishStep(season, { episode: game.episode, step: current.key, ...result }),
              (next) => { setGame(next); setFinishing(null); },
            )}
          />
          {sheetNode}
        </>
      );
    }
    if (current && (!mine(current) || changing)) {
      const initial = changing ? mine(current) : null;
      return (
        <>
          <StepForm
            key={`${current.key}-${changing}`} step={current} fireWins={steps.some((s) => s.key === 'choice')} tribes={offered(current)} initial={initial} busy={busy} problem={problem}
            byPlayer={byPlayer.includes(current.key)}
            onSwitch={(to) => setByPlayer(to ? [...byPlayer, current.key] : byPlayer.filter((k) => k !== current.key))}
            onTwo={(on) => setTwo(current.key, on)}
            top={top} finish={finish} onCurveball={() => setSheet(true)}
            onNoReward={() => toggle('no_reward', true)}
            onAddReward={game.flags.no_reward ? () => toggle('no_reward', false) : undefined}
            onCancel={changing ? () => { setChanging(false); setProblem(null); } : undefined}
            onLock={(choice) => send(
              () => putVote(season, { episode: game.episode, step: current.key, choice }),
              (next) => { setGame(next); setChanging(false); },
            )}
          />
          {sheetNode}
        </>
      );
    }
    if (current && !current.read) {
      const others = members.filter((m) => m.id !== me);
      return (
        <>
          <div className="panel-body who-scroll show-body">
            {top}
            <p className="visually-hidden" role="status">Your vote is locked in.</p>
            <section className="vote-row">
              <h3>Your vote</h3>
              <Ballot label="Your vote" rows={[[current.label, mine(current).label]]} />
            </section>
            {others.map((m) => (
              <section key={m.id} className="vote-row">
                <h3>{m.name}’s vote</h3>
                <div className="sealed"><Urn /><p>In the urn until {m.name} locks.</p></div>
              </section>
            ))}
            {problem && <p className="vote-problem" role="alert">{problem}</p>}
          </div>
          <div className="panel-foot who-foot">
            <div className="under-row">
              <button className="vote-alt" onClick={() => change(current)}>Change my vote</button>
              <button className="vote-alt" onClick={() => setSheet(true)}>Change the steps</button>
              <div className="finish-alt">{finish}</div>
            </div>
          </div>
          {sheetNode}
        </>
      );
    }
    if (current) {
      // Everyone has locked: the votes are read out, and the step is finished when it has been seen.
      return (
        <>
          <div className="panel-body who-scroll show-body">
            {top}
            <section className="done-step">
              <h3>{current.label}</h3>
              {members.map((m) => {
                const vote = game.votes[current.key]?.[m.id];
                return <div key={m.id} className="step-read"><span>{name(m)}</span><b>{vote ? vote.label : 'No vote'}</b></div>;
              })}
            </section>
            <p className="vote-lead">Finish this step when you have seen how it ended.</p>
            {problem && <p className="vote-problem" role="alert">{problem}</p>}
          </div>
          <div className="panel-foot who-foot">
            <button className="finish" disabled={busy} onClick={() => setFinishing(current.key)}>Finish {current.label}</button>
            <div className="under-row">
              <button className="vote-alt" onClick={() => setSheet(true)}>Change the steps</button>
              <div className="finish-alt">{finish}</div>
            </div>
          </div>
          {sheetNode}
        </>
      );
    }
    return (
      <>
        <div className="panel-body who-scroll show-body">
          {top}
          <p className="vote-lead">Every step is finished. Finish the episode when it is over.</p>
          {problem && <p className="vote-problem" role="alert">{problem}</p>}
        </div>
        <div className="panel-foot who-foot">
          {finish}
          <div className="under-row"><button className="vote-alt" onClick={() => setSheet(true)}>Change the steps</button></div>
        </div>
        {sheetNode}
      </>
    );
  }

  return (
    <>
      <div className="panel-body who-scroll show-body">
        {switcher}
        {undo}
        {recap}
        {finishedSteps.length === 0 && <p className="muted">Voting is closed for this episode.</p>}
        {sofar}
      </div>
      <div className="panel-foot who-foot">{finish}</div>
    </>
  );
}
