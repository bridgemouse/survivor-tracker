const LEFT = { voted: 'voted out', quit: 'quit', medical: 'left the game (medical)' };
const players = (n) => `${n} player${n === 1 ? '' : 's'}`;

function PersonButton({ person, onSelect, children }) {
  return (
    <button className="story-person" onClick={(e) => onSelect(person, e.currentTarget)}>
      {person.image
        ? <img src={person.image} alt="" width="36" height="48" loading="lazy" />
        : <span className="silhouette" />}
      <span>{children}</span>
    </button>
  );
}

function Swatch({ tribe }) {
  return tribe.color ? <i aria-hidden="true" style={{ background: tribe.color }} /> : null;
}

function Item({ item, onSelect }) {
  switch (item.kind) {
    case 'exit':
      return <li><PersonButton person={item.person} onSelect={onSelect}>{item.person.name} {LEFT[item.how] ?? 'left'}</PersonButton></li>;
    case 'return':
      return <li><PersonButton person={item.person} onSelect={onSelect}>{item.person.name} returned</PersonButton></li>;
    case 'move':
      return (
        <li>
          <PersonButton person={item.person} onSelect={onSelect}>
            {item.person.name} joined {item.tribe.name ?? 'a new tribe'}
          </PersonButton>
        </li>
      );
    case 'merge':
      return (
        <li className="story-note">
          <Swatch tribe={item.tribe} />
          The merge: {item.tribe.name ?? 'a new tribe'}, {players(item.count)}
        </li>
      );
    case 'swap':
      return (
        <li className="story-swap">
          <p className="story-note">Tribes swapped</p>
          <ul>
            {item.tribes.map((t) => (
              <li key={t.name ?? 'none'}>
                <span className="story-tribe"><Swatch tribe={t} />{t.name ?? 'Another tribe'}</span>
                {t.members.map((m) => (
                  <PersonButton key={m.person_key} person={m} onSelect={onSelect}>{m.name}</PersonButton>
                ))}
              </li>
            ))}
          </ul>
        </li>
      );
    default:
      return null;
  }
}

export default function StoryList({ entries, episode, onSelect }) {
  if (!entries.length) {
    return (
      <p className="muted">
        {episode <= 1
          ? 'Nothing yet. Finish episode 1 to see what happened.'
          : `No exits, tribe changes or returns are recorded through episode ${episode - 1}.`}
      </p>
    );
  }
  return (
    <div className="story">
      {entries.map((entry) => (
        <section key={entry.episode} className="story-episode">
          <h3>Episode {entry.episode}</h3>
          <ul>
            {entry.items.map((item, i) => <Item key={i} item={item} onSelect={onSelect} />)}
          </ul>
        </section>
      ))}
    </div>
  );
}
