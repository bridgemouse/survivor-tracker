import { useCallback, useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { getStory, getWhosWho, setEpisode, setStatus } from '../api';
import useDialog from '../useDialog';
import useWakeLock from '../useWakeLock';
import BioSheet from './BioSheet';
import ConfirmVotes from './ConfirmVotes';
import EpisodeBar from './EpisodeBar';
import StoryList from './StoryList';
import { CloseIcon } from './icons';

function Face({ person, out, onSelect }) {
  const label = out
    ? `${person.name}, out in episode ${person.left_episode}`
    : `${person.name}${person.tribe ? `, ${person.tribe.name}` : ''}`;
  return (
    <li className={out ? 'who-face out' : 'who-face'}>
      <button aria-label={label} onClick={(e) => onSelect(person, e.currentTarget)}>
        {person.image
          ? <img src={person.image} alt="" width="66" height="88" loading="lazy" />
          : <span className="silhouette" />}
        <span className="who-name">{person.name.split(' ')[0]}</span>
        {out && <span className="who-ep">Ep {person.left_episode}</span>}
      </button>
    </li>
  );
}

const TABS = [['cast', 'Cast'], ['story', 'Story']];

const NOTICES = {
  missing: 'Episode data isn’t available for this season yet. Open settings and press Refresh data.',
  incomplete: 'Episode data is only partly available: some players could not be matched. The cast strip still works.',
};

export default function WhosWho({ season, onClose, onChanged }) {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(null);
  const [complete, setComplete] = useState(false);
  const [asking, setAsking] = useState(false);
  const [selected, setSelected] = useState(null);
  const [story, setStory] = useState(null);
  const [tab, setTab] = useState('cast');

  const close = useCallback(() => { if (!selected && !asking) onClose(); }, [selected, asking, onClose]);
  const ref = useDialog(close);
  useWakeLock();

  const load = useCallback(async () => {
    const both = () => Promise.all([getWhosWho(season.number), getStory(season.number)]);
    let [who, tale] = await both();
    // The two requests are separate; if the shared episode moved between them, ask again once.
    if (who && tale && who.episode !== tale.episode) [who, tale] = await both();
    setData(who);
    setStory(tale);
  }, [season.number]);
  const first = useCallback(() => { setFailed(false); load().catch(() => setFailed(true)); }, [load]);
  useEffect(() => { first(); }, [first]);

  async function go(target, confirm = false) {
    setBusy(true);
    setProblem(null);
    let result;
    try {
      result = await setEpisode(season.number, target, confirm);
    } catch (err) {
      setProblem(/^422/.test(err?.message)
        ? 'That episode doesn’t exist. Check the number and try again.'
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
  const faces = ready ? [...data.tribes.flatMap((t) => t.members), ...data.out] : [];
  const storyCount = story?.entries?.length ?? 0;
  // A face tapped in the story opens its bio alone; one tapped in the cast steps through the cast.
  const fromStory = Boolean(selected?.person);
  const index = selected && !fromStory ? faces.findIndex((p) => p.person_key === selected.key) : -1;
  const sheetPerson = fromStory ? selected.person : faces[index];
  const step = (delta) => {
    const next = faces[index + delta];
    if (next) setSelected({ ...selected, key: next.person_key });
  };
  const choose = (person, trigger, source) =>
    setSelected({ key: person.person_key, trigger, person: source === 'story' ? person : null });
  const onTabKey = (e) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    const next = tab === 'cast' ? 'story' : 'cast';
    setTab(next);
    document.getElementById(`who-tab-${next}`)?.focus();
  };

  return (
    // Taps inside the bio sheet and the votes prompt bubble up here through their portals, so only react to the backdrop itself.
    <div className="panel-backdrop" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="panel who" role="dialog" aria-modal="true" aria-label={`Who’s who, ${season.title}`} tabIndex={-1} ref={ref} onClick={(e) => e.stopPropagation()}>
        <div className="panel-head">
          <h2>{season.title}</h2>
          <button className="icon-btn" aria-label="Close who’s who" onClick={onClose}><CloseIcon /></button>
        </div>
        {data && <EpisodeBar episode={data.episode} busy={busy || failed} onGo={go} />}
        {data && (
          <div className="who-tabs" role="tablist" aria-label="Who’s who view" onKeyDown={onTabKey}>
            {TABS.map(([id, label]) => (
              <button
                key={id}
                id={`who-tab-${id}`}
                role="tab"
                aria-selected={tab === id}
                tabIndex={tab === id ? 0 : -1}
                className="who-tab"
                onClick={() => setTab(id)}
              >
                {label}
              </button>
            ))}
          </div>
        )}
        {ready && (
          <p className="visually-hidden" role="status">
            {tab === 'story'
              ? `Showing episode ${data.episode}. ${storyCount} ${storyCount === 1 ? 'episode' : 'episodes'} in the story.`
              : `Showing episode ${data.episode}. ${data.tribes.reduce((n, t) => n + t.members.length, 0)} players left, ${data.out.length} out.`}
          </p>
        )}
        <div
          className="panel-body who-scroll"
          {...(data ? { role: 'tabpanel', id: 'who-panel', 'aria-labelledby': `who-tab-${tab}` } : {})}
        >
          {!data && !failed && <p className="muted">Loading…</p>}
          {failed && (
            <p className="error">
              {tab === 'story' ? 'Could not load the story.' : 'Could not load who’s who.'}{' '}
              <button className="chip" onClick={first}>Try again</button>
            </p>
          )}
          {data && !ready && <p className="muted">{NOTICES[data.data]}</p>}
          {ready && tab === 'cast' && (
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
          {ready && tab === 'story' && (
            <StoryList
              entries={story?.entries ?? []}
              episode={data.episode}
              onSelect={(person, trigger) => choose(person, trigger, 'story')}
            />
          )}
        </div>
        <div className="panel-foot who-foot">
          {problem && <p className="error" role="alert">{problem}</p>}
          {complete ? (
            <>
              <p>That was the last episode.</p>
              <button className="finish" onClick={() => setAsking(true)}>Mark season watched</button>
            </>
          ) : (
            <button className="finish" disabled={!ready || busy || failed} onClick={() => go(data.episode + 1)}>
              Finished episode {data?.episode ?? ''}
            </button>
          )}
        </div>
      </div>
      {asking && <ConfirmVotes onCancel={() => setAsking(false)} onConfirm={markWatched} />}
      {/* Rendered on <body> so styles from the dialog cannot reach the sheet. */}
      {sheetPerson && createPortal(
        <BioSheet
          person={sheetPerson}
          season={{ number: season.number, title: season.title }}
          returnFocusTo={selected.trigger}
          onClose={() => setSelected(null)}
          onPrev={!fromStory && index > 0 ? () => step(-1) : null}
          onNext={!fromStory && index < faces.length - 1 ? () => step(1) : null}
          prevName={fromStory ? undefined : faces[index - 1]?.name}
          nextName={fromStory ? undefined : faces[index + 1]?.name}
        />,
        document.body,
      )}
    </div>
  );
}
