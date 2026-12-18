const LEFT = { voted: 'voted out', quit: 'quit', medical: 'left the game (medical)' };
const players = (n) => `${n} player${n === 1 ? '' : 's'}`;
const PRIZE = { reward: 'reward', immunity: 'immunity', both: 'reward and immunity' };
const WON_BY = { reward: 'Reward won by', immunity: 'Immunity won by', both: 'Reward and immunity won by' };
const nameList = new Intl.ListFormat('en-US');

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

/** A tribe win names the tribes; one player reads as a sentence; a team is listed under the prize. */
function Challenge({ item, onSelect }) {
  if (item.tribes.length) {
    return (
      <li className="story-win">
        {item.tribes.map((t) => <Swatch key={t.name} tribe={t} />)}
        {nameList.format(item.tribes.map((t) => t.name ?? 'A tribe'))} won {PRIZE[item.prize]}
      </li>
    );
  }
  if (item.people.length === 1) {
    const [person] = item.people;
    return <li><PersonButton person={person} onSelect={onSelect}>{person.name} won {PRIZE[item.prize]}</PersonButton></li>;
  }
  return (
    <li className="story-swap">
      <p className="story-note">{WON_BY[item.prize]}</p>
      <ul>
        {item.people.map((p) => <li key={p.person_key}><PersonButton person={p} onSelect={onSelect}>{p.name}</PersonButton></li>)}
      </ul>
    </li>
  );
}

function Item({ item, onSelect }) {
  switch (item.kind) {
    case 'challenge':
      return <Challenge item={item} onSelect={onSelect} />;
    case 'exit':
      return <li><PersonButton person={item.person} onSelect={onSelect}>{item.person.name} {LEFT[item.how] ?? 'left'}</PersonButton></li>;
    case 'winner':
      return <li><PersonButton person={item.person} onSelect={onSelect}>{item.person.name} won Sole Survivor</PersonButton></li>;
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
          : `No challenge winners, exits or tribe changes are recorded through episode ${episode - 1}.`}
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
