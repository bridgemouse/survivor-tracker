import { useEffect, useRef } from 'react';
import { CloseIcon } from './icons';
import RefreshPanel from './RefreshPanel';

export default function SettingsDrawer({ seasons, onClose, onDataChanged }) {
  const ref = useRef(null);
  const count = (status) => seasons.filter((s) => s.status === status).length;

  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  useEffect(() => {
    const previous = document.body.style.overflow;
    const opener = document.activeElement;
    document.body.style.overflow = 'hidden';
    ref.current?.focus();
    return () => { document.body.style.overflow = previous; opener?.focus?.(); };
  }, []);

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
          <p className="muted">Pulls new casts and photos from the Survivor wiki. Your watched list is never changed.</p>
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
