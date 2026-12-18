import { useContext, useEffect, useState } from 'react';
import useDialog from '../useDialog';
import { listNames, Session } from '../session';
import { CloseIcon } from './icons';
import PeoplePanel from './PeoplePanel';
import RefreshPanel from './RefreshPanel';

export default function SettingsDrawer({ seasons, onClose, onDataChanged }) {
  const ref = useDialog(onClose);
  const count = (status) => seasons.filter((s) => s.status === status).length;
  const { viewer, households, switchPerson, reload } = useContext(Session);
  const [switchFailed, setSwitchFailed] = useState(false);
  // People may have come or gone on other phones since the app was opened.
  useEffect(() => { reload?.(); }, [reload]);
  const leave = () => { setSwitchFailed(false); return switchPerson().catch(() => setSwitchFailed(true)); };
  // Without a signed-in person there is one list, and it looks after the data.
  const admin = viewer ? viewer.admin : true;
  const others = households.find((h) => h.id === viewer?.household_id)?.viewers.filter((v) => v.id !== viewer.id) ?? [];

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <aside className="drawer" role="dialog" aria-modal="true" aria-label="Settings" tabIndex={-1} ref={ref} onClick={(e) => e.stopPropagation()}>
        <div className="drawer-head">
          <h2>Settings</h2>
          <button className="icon-btn" aria-label="Close settings" onClick={onClose}><CloseIcon /></button>
        </div>
        {viewer && (
          <section>
            <h3>You</h3>
            <p className="muted">
              {others.length ? `You are ${viewer.name}, watching with ${listNames(others)}.` : `You are ${viewer.name}, with a list of your own.`}
            </p>
            <button className="chip switch-person" onClick={leave}>Switch person</button>
            {switchFailed && <p className="error" role="alert">Could not switch. Try again.</p>}
          </section>
        )}
        <section>
          <h3>Your progress</h3>
          <dl className="tally">
            <div><dt>Watched</dt><dd>{count('watched')}</dd></div>
            <div><dt>Watching</dt><dd>{count('in_progress')}</dd></div>
            <div><dt>Not seen</dt><dd>{count('unwatched')}</dd></div>
          </dl>
        </section>
        {admin && (
          <section>
            <h3>Season data</h3>
            <p className="muted">Refresh data rebuilds every season from the Survivor wiki. Update current season only checks the one that is airing, which the app also does once a day. Nobody’s watched list is ever changed.</p>
            <RefreshPanel onDone={onDataChanged} />
          </section>
        )}
        {admin && viewer && <PeoplePanel />}
        <section>
          <h3>Spoilers</h3>
          <p className="muted">Winners and finish order show only for seasons marked watched. Bios stay partly hidden until you've seen everything they mention.</p>
        </section>
      </aside>
    </div>
  );
}
