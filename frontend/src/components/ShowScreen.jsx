import { useCallback, useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { getScores, getStory, getWhosWho, setEpisode, setStatus } from '../api';
import useDialog from '../useDialog';
import useWakeLock from '../useWakeLock';
import BioSheet from './BioSheet';
import ConfirmFinish from './ConfirmFinish';
import ConfirmVotes from './ConfirmVotes';
import EpisodeBar from './EpisodeBar';
import PicksPanel from './PicksPanel';
import ScoreTable from './ScoreTable';
import StoryList from './StoryList';
import { CastIcon, PicksIcon, PrevIcon, ScoresIcon, StoryIcon } from './icons';

function Face({ person, out, onSelect }) {
  const label = out
    ? person.outcast_from
      ? `${person.name}, out in episode ${person.left_episode}, an Outcast from episode ${person.outcast_from} until episode ${person.outcast_until}`
      : `${person.name}, out in episode ${person.left_episode}`
    : `${person.name}${person.tribe ? `, ${person.tribe.name}` : ''}`;
  return (
    <li className={out ? 'who-face out' : 'who-face'}>
      <button aria-label={label} onClick={(e) => onSelect(person, e.currentTarget)}>
        {person.image
          ? <img src={person.image} alt="" width="66" height="88" loading="lazy" />
          : <span className="silhouette" />}
        <span className="who-name">{person.name.split(' ')[0]}</span>
        {out && <span className="who-ep">Ep {person.left_episode}</span>}
        {out && person.outcast_from && <span className="who-ep who-outcast">Outcast Ep {person.outcast_from} to {person.outcast_until}</span>}
      </button>
    </li>
  );
}

const TABS = [['cast', 'Cast', CastIcon], ['story', 'Story', StoryIcon], ['scores', 'Scores', ScoresIcon], ['picks', 'Picks', PicksIcon]];
const TAB_KEY = 'survivor.tab';

// The tab last used on this device. Storage can be refused (private windows), so it is only a convenience.
function savedTab() {
  try {
    const saved = window.localStorage.getItem(TAB_KEY);
    return TABS.some(([id]) => id === saved) ? saved : 'cast';
  } catch {
    return 'cast';
  }
}
const LOAD_ERROR = {
  cast: 'Could not load who’s who.',
  story: 'Could not load the story.',
  scores: 'Could not load the scores.',
  picks: 'Could not load who’s who.',
};

const NOTICES = {
  missing: 'Episode data isn’t available for this season yet. Open settings and press Refresh data.',
  incomplete: 'Episode data is only partly available: some players could not be matched. The cast is still in the season list on the home screen.',
};

export default function ShowScreen({ season, onClose, onChanged }) {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(null);
  const [complete, setComplete] = useState(false);
  const [asking, setAsking] = useState(false);
  const [confirming, setConfirming] = useState(false); // sure about finishing the episode?
  const [selected, setSelected] = useState(null);
  const [story, setStory] = useState(null);
  const [tab, setShownTab] = useState(savedTab);
  const setTab = (next) => {
    setShownTab(next);
    try { window.localStorage.setItem(TAB_KEY, next); } catch { /* not remembered, nothing more */ }
  };
  const [board, setBoard] = useState(null);
  const [viewEpisode, setViewEpisode] = useState(null); // an episode of a watched season being read back

  const close = useCallback(() => { if (!selected && !asking && !confirming) onClose(); }, [selected, asking, confirming, onClose]);
  const ref = useDialog(close);
  useWakeLock();

  const load = useCallback(async () => {
    const all = () => Promise.all([getWhosWho(season.number, viewEpisode), getStory(season.number, viewEpisode), getScores(season.number, viewEpisode)]);
    let [who, tale, totals] = await all();
    // The requests are separate; if the shared episode moved between them, ask again once.
    if (who && [tale, totals].some((r) => r && r.episode !== who.episode)) [who, tale, totals] = await all();
    setData(who);
    // The season can end while you are ahead of its data.
    if (who?.finished) setComplete(true);
    setStory(tale);
    setBoard(totals);
  }, [season.number, viewEpisode]);
  const first = useCallback(() => { setFailed(false); load().catch(() => setFailed(true)); }, [load]);
  useEffect(() => { first(); }, [first]);

  async function go(target, confirm = false) {
    if (data?.review) { setViewEpisode(target); return; } // reading back changes nothing but the view
    setBusy(true);
    setProblem(null);
    let result;
    try {
      result = await setEpisode(season.number, target, confirm);
    } catch (err) {
      setProblem(/^422/.test(err?.message)
        ? 'That episode isn’t available yet. Check the number, or update the season in settings.'
        : 'Could not save the episode. Check your connection and try again.');
      setBusy(false);
      return;
    }
    // Saved. If the reload fails, say so and offer a reload rather than another save.
    setComplete(result.season_complete);
    try {
      await load();
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  async function markWatched() {
    setAsking(false);
    try {
      await setStatus(season.number, 'watched');
      onChanged();
      onClose();
    } catch {
      setProblem('Could not mark the season watched. Try again.');
    }
  }

  const ready = data?.data === 'ready';
  const review = Boolean(data?.review);
  const shownNow = data?.over && data.episode === data.end ? 'Showing the whole season, through the result.' : `Showing episode ${data?.episode}.`;
  const tabs = review && !data.played ? TABS.filter(([id]) => id !== 'picks') : TABS;
  const current = tabs.some(([id]) => id === tab) ? tab : 'cast'; // a saved Picks tab where no games were played
  // Set only when you have finished episodes whose results have not arrived.
  const through = data?.waiting?.through;
  const missing = through == null ? null
    : data.episode - 1 > through + 1 ? `Episodes ${through + 1} to ${data.episode - 1}` : `Episode ${through + 1}`;
  const faces = ready ? [...data.tribes.flatMap((t) => t.members), ...data.out] : [];
  const storyCount = story?.entries?.length ?? 0;
  // A face tapped in the story or the scores opens its bio alone; one in the cast steps through the cast.
  const alone = Boolean(selected?.person);
  const index = selected && !alone ? faces.findIndex((p) => p.person_key === selected.key) : -1;
  const sheetPerson = alone ? selected.person : faces[index];
  const step = (delta) => {
    const next = faces[index + delta];
    if (next) setSelected({ ...selected, key: next.person_key });
  };
  const choose = (person, trigger, source) =>
    setSelected({ key: person.person_key, trigger, person: source ? person : null });
  const onTabKey = (e) => {
    const at = tabs.findIndex(([id]) => id === current);
    const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    const [next] = tabs[(to + tabs.length) % tabs.length];
    setTab(next);
    document.getElementById(`who-tab-${next}`)?.focus();
  };

  const finish = review ? null : (
    <>
      {problem && <p className="error" role="alert">{problem}</p>}
      {complete ? (
        <>
          <p>That was the last episode.</p>
          <button className="finish" onClick={() => setAsking(true)}>Mark season watched</button>
        </>
      ) : (
        <button className="finish" disabled={!ready || busy || failed} onClick={() => setConfirming(true)}>
          Finished episode {data?.episode ?? ''}
        </button>
      )}
    </>
  );

  return (
    <div className="show" role="dialog" aria-modal="true" aria-label={season.title} tabIndex={-1} ref={ref}>
      <header className="show-head">
        <button className="icon-btn" aria-label="Back to home" onClick={onClose}><PrevIcon /></button>
        <h2>{season.title}</h2>
      </header>
      {data && <EpisodeBar episode={data.episode} through={through} busy={busy || failed} onGo={go} end={review ? data.end : null} over={Boolean(data.over)} />}
      {missing && <p className="who-waiting">{missing} results aren’t in yet. Showing through episode {through}.</p>}
      {ready && (
        <p className="visually-hidden" role="status">
          {current === 'cast' && `${shownNow} ${data.tribes.reduce((n, t) => n + t.members.length, 0)} players left, ${data.out.length} out.`}
          {current === 'story' && `${shownNow} ${storyCount} ${storyCount === 1 ? 'episode' : 'episodes'} in the story.`}
          {current === 'scores' && `${shownNow} Scores for ${board?.players?.length ?? 0} players.`}
          {current === 'picks' && `${shownNow} Votes and the household score.`}
          {missing && ` ${missing} results aren’t in yet.`}
        </p>
      )}
      {ready && current === 'picks' ? (
        <div className="picks-panel" role="tabpanel" id="who-panel" aria-labelledby="who-tab-picks">
          <PicksPanel season={season.number} episode={data.episode} finish={finish} onMoved={load} />
        </div>
      ) : (
        <>
      <div
        className="panel-body who-scroll show-body"
        {...(data ? { role: 'tabpanel', id: 'who-panel', 'aria-labelledby': `who-tab-${current}` } : {})}
      >
        {!data && !failed && <p className="muted">Loading…</p>}
        {failed && (
          <p className="error">
            {LOAD_ERROR[tab]}{' '}
            <button className="chip" onClick={first}>Try again</button>
          </p>
        )}
        {data && !ready && <p className="muted">{NOTICES[data.data]}</p>}
        {ready && current === 'cast' && (
          <div className="who-body">
            {data.tribes.map((t) => (
              <section key={t.name ?? 'none'} className="who-tribe">
                <h3>
                  {t.color && <i aria-hidden="true" style={{ background: t.color }} />}
                  {t.name ?? 'Castaways'}
                  <span>{t.members.length} left</span>
                </h3>
                <ul className="who-faces">
                  {t.members.map((p) => <Face key={p.person_key} person={p} onSelect={choose} />)}
                </ul>
              </section>
            ))}
            {data.out.length > 0 && (
              <section className="who-tribe">
                <h3>Out of the game</h3>
                <ul className="who-faces">
                  {data.out.map((p) => <Face key={p.person_key} person={p} out onSelect={choose} />)}
                </ul>
              </section>
            )}
          </div>
        )}
        {ready && current === 'story' && (
          <StoryList
            entries={story?.entries ?? []}
            episode={through != null ? through + 1 : data.episode}
            onSelect={(person, trigger) => choose(person, trigger, 'story')}
          />
        )}
        {ready && current === 'scores' && (
          <ScoreTable
            players={board?.players ?? []}
            episode={data.episode}
            tallied={Boolean(board?.tallied)}
            onSelect={(person, trigger) => choose(person, trigger, 'scores')}
          />
        )}
      </div>
      {finish && <div className="panel-foot who-foot">{finish}</div>}
        </>
      )}
      {data && (
        <div className="show-tabs" role="tablist" aria-label={`${season.title} view`} onKeyDown={onTabKey}>
          {tabs.map(([id, label, Icon]) => (
            <button
              key={id}
              id={`who-tab-${id}`}
              role="tab"
              aria-selected={current === id}
              tabIndex={current === id ? 0 : -1}
              className="show-tab"
              onClick={() => setTab(id)}
            >
              <Icon />
              <span>{label}</span>
            </button>
          ))}
        </div>
      )}
      {asking && <ConfirmVotes onCancel={() => setAsking(false)} onConfirm={markWatched} />}
      {confirming && <ConfirmFinish episode={data?.episode} onCancel={() => setConfirming(false)} onConfirm={() => { setConfirming(false); go(data.episode + 1); }} />}
      {/* Rendered on <body> so styles from this screen cannot reach the sheet. */}
      {sheetPerson && createPortal(
        <BioSheet
          person={sheetPerson}
          season={{ number: season.number, title: season.title }}
          returnFocusTo={selected.trigger}
          onClose={() => setSelected(null)}
          onPrev={!alone && index > 0 ? () => step(-1) : null}
          onNext={!alone && index < faces.length - 1 ? () => step(1) : null}
          prevName={alone ? undefined : faces[index - 1]?.name}
          nextName={alone ? undefined : faces[index + 1]?.name}
        />,
        document.body,
      )}
    </div>
  );
}
