import { useCallback, useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { getRecords } from '../api';
import useDialog from '../useDialog';
import BioSheet from './BioSheet';
import ConfirmSpoilers from './ConfirmSpoilers';
import { AdvantageIcon, PicksIcon, PrevIcon, ScoresIcon, SeasonsIcon, StoryIcon } from './icons';

const TABS = [['players', 'Players', ScoresIcon], ['votes', 'Votes', StoryIcon], ['finales', 'Finales', PicksIcon], ['seasons', 'Seasons', SeasonsIcon], ['advantages', 'Advantages', AdvantageIcon]];
const SHOWN = 5; // entries before "See all"

function Record({ record, onPerson }) {
  const [all, setAll] = useState(false);
  const entries = all ? record.entries : record.entries.slice(0, SHOWN);
  const id = `record-${record.id}`;
  return (
    <section className="record" aria-labelledby={id}>
      <h3 id={id}>{record.title}</h3>
      {record.blurb && <p className="rec-blurb">{record.blurb}</p>}
      {record.entries.length === 0 ? (
        <p className="muted">Nothing yet. It fills in as you watch more seasons.</p>
      ) : (
        <ol className="rec-list">
          {entries.map((e, i) => (
            <li key={`${e.person_key}-${e.season}-${e.episode}-${i}`}>
              <span className="rec-rank">{e.rank}</span>
              {e.person_key ? (
                <button className="rec-person" onClick={(ev) => onPerson(e, ev.currentTarget)}>
                  {e.image ? <img src={e.image} alt="" width="40" height="40" loading="lazy" /> : <i className="silhouette small" />}
                  <span className="rec-name"><b>{e.name}</b>{e.detail && <small>{e.detail}</small>}</span>
                </button>
              ) : (
                // A season, or an episode of one: there is no one to open, so it is a plain row with a season badge.
                <div className="rec-person static">
                  <span className="rec-badge" aria-hidden="true">S{e.season}</span>
                  <span className="rec-name"><b>{e.name}</b>{e.detail && <small>{e.detail}</small>}</span>
                </div>
              )}
              <span className="rec-value">{e.label}</span>
            </li>
          ))}
        </ol>
      )}
      {record.entries.length > SHOWN && (
        <button className="vote-alt" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? 'Show fewer' : `See all ${record.entries.length}`}
        </button>
      )}
    </section>
  );
}

/**
 * The record book, full screen. With spoilers on (the default, every time it opens) it counts only the seasons that
 * have been watched. Turning them off asks first, and counts every season.
 */
export default function RecordBook({ onClose }) {
  const [spoilers, setSpoilers] = useState(true);
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  const [tab, setTab] = useState('players');
  const [asking, setAsking] = useState(false);
  const [person, setPerson] = useState(null);

  const close = useCallback(() => { if (!asking && !person) onClose(); }, [asking, person, onClose]);
  const ref = useDialog(close);

  const load = useCallback(() => {
    setFailed(false);
    setData(null);
    getRecords(spoilers ? 'on' : 'off').then(setData).catch(() => setFailed(true));
  }, [spoilers]);
  useEffect(() => { load(); }, [load]);

  const records = (data?.records ?? []).filter((r) => r.tab === tab);
  const open = (entry, trigger) => {
    if (!entry.bio_season) return;
    setPerson({ trigger, season: entry.bio_season, person: { person_key: entry.person_key, name: entry.name, image: entry.image, other_watched_seasons: [] } });
  };

  return (
    <div className="show record-book" role="dialog" aria-modal="true" aria-label="Record book" tabIndex={-1} ref={ref}>
      <header className="show-head">
        <button className="icon-btn" aria-label="Back to home" onClick={onClose}><PrevIcon /></button>
        <h2>Record book</h2>
      </header>
      <div className={spoilers ? 'spoiler-bar' : 'spoiler-bar showing'}>
        <button role="switch" aria-checked={spoilers} className="spoiler-switch"
          onClick={() => (spoilers ? setAsking(true) : setSpoilers(true))}>
          <span className="spoiler-knob" aria-hidden="true" />
          <span>Spoiler protection {spoilers ? 'on' : 'off'}</span>
        </button>
        {data && (
          <p>
            {spoilers
              ? `Counts the ${data.seasons} of ${data.total_seasons} seasons you have watched.`
              : `Spoilers are showing. Counts all ${data.total_seasons} seasons, watched or not.`}
          </p>
        )}
      </div>
      <div className="panel-body who-scroll show-body" role="tabpanel" id="record-panel" aria-labelledby={`record-tab-${tab}`}>
        {!data && !failed && <p className="muted">Loading…</p>}
        {failed && <p className="error">Could not load the records. <button className="chip" onClick={load}>Try again</button></p>}
        {data && records.map((r) => <Record key={r.id} record={r} onPerson={open} />)}
      </div>
      <div className="show-tabs" role="tablist" aria-label="Record book view">
        {TABS.map(([id, label, Icon]) => (
          <button key={id} id={`record-tab-${id}`} role="tab" aria-selected={tab === id} tabIndex={tab === id ? 0 : -1}
            className="show-tab" onClick={() => setTab(id)}>
            <Icon /><span>{label}</span>
          </button>
        ))}
      </div>
      {asking && <ConfirmSpoilers onCancel={() => setAsking(false)} onConfirm={() => { setAsking(false); setSpoilers(false); }} />}
      {person && createPortal(
        <BioSheet person={person.person} season={person.season} returnFocusTo={person.trigger} onClose={() => setPerson(null)} />,
        document.body,
      )}
    </div>
  );
}
