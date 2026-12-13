import { byEra } from '../filters';
import useDialog from '../useDialog';
import { CloseIcon } from './icons';

const SPOKEN = { unwatched: 'not seen', in_progress: 'watching', watched: 'watched' };

export default function AllSeasons({ seasons, onPick, onClose }) {
  const ref = useDialog(onClose);
  return (
    <div className="panel-backdrop" onClick={onClose}>
      <div className="panel" role="dialog" aria-modal="true" aria-label="All seasons" tabIndex={-1} ref={ref} onClick={(e) => e.stopPropagation()}>
        <div className="panel-head">
          <h2>All seasons</h2>
          <button className="icon-btn" aria-label="Close all seasons" onClick={onClose}><CloseIcon /></button>
        </div>
        <div className="panel-body">
          {byEra(seasons).map((era) => (
            <section key={era.name}>
              <div className="era-line">
                <h3>{era.name}</h3>
                <span className="muted">{era.watched} of {era.seasons.length} watched</span>
              </div>
              <div className="numbers">
                {era.seasons.map((s) => (
                  <button key={s.number} className={`number ${s.status}`} aria-label={`Season ${s.number}, ${s.title}, ${SPOKEN[s.status]}`} onClick={() => onPick(s.number)}>
                    {s.number}
                  </button>
                ))}
              </div>
            </section>
          ))}
          <p className="muted">Gold is watched, outlined is watching. Tap a number to go to that season.</p>
        </div>
      </div>
    </div>
  );
}
