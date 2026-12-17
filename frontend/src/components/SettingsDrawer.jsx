import useDialog from '../useDialog';
import { CloseIcon } from './icons';
import RefreshPanel from './RefreshPanel';

export default function SettingsDrawer({ seasons, onClose, onDataChanged }) {
  const ref = useDialog(onClose);
  const count = (status) => seasons.filter((s) => s.status === status).length;

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <aside className="drawer" role="dialog" aria-modal="true" aria-label="Settings" tabIndex={-1} ref={ref} onClick={(e) => e.stopPropagation()}>
        <div className="drawer-head">
          <h2>Settings</h2>
          <button className="icon-btn" aria-label="Close settings" onClick={onClose}><CloseIcon /></button>
        </div>
        <section>
          <h3>Your progress</h3>
          <dl className="tally">
            <div><dt>Watched</dt><dd>{count('watched')}</dd></div>
            <div><dt>Watching</dt><dd>{count('in_progress')}</dd></div>
            <div><dt>Not seen</dt><dd>{count('unwatched')}</dd></div>
          </dl>
        </section>
        <section>
          <h3>Season data</h3>
          <p className="muted">Refresh data rebuilds every season from the Survivor wiki. Update current season only checks the one that is airing, which the app also does once a day. Your watched list is never changed.</p>
          <RefreshPanel onDone={onDataChanged} />
        </section>
        <section>
          <h3>Spoilers</h3>
          <p className="muted">Winners and finish order show only for seasons marked watched. Bios stay partly hidden until you've seen everything they mention.</p>
        </section>
      </aside>
    </div>
  );
}
