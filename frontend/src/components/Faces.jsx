/** Players still in, by tribe, each a button that is pressed when chosen. */
export default function Faces({ tribes, pressed, onPick }) {
  return tribes.map((tribe) => (
    <section key={tribe.key ?? 'none'} className="who-tribe">
      <h3>
        {tribe.color && <i aria-hidden="true" style={{ background: tribe.color }} />}
        {tribe.name ?? 'Castaways'}
        <span>{tribe.members.length} left</span>
      </h3>
      <ul className="who-faces pick-faces">
        {tribe.members.map((p) => (
          <li key={p.person_key} className="who-face">
            <button aria-pressed={pressed(p.person_key)} aria-label={`${p.name}, ${tribe.name ?? 'no tribe'}`}
              onClick={() => onPick(p.person_key)}>
              {p.image ? <img src={p.image} alt="" width="66" height="80" loading="lazy" /> : <span className="silhouette" />}
              <span className="who-name">{p.name.split(' ')[0]}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  ));
}
