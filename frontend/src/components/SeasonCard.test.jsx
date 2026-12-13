import { render } from '@testing-library/react';
import SeasonCard from './SeasonCard';

const season = { number: 18, title: 'Tocantins', year: 2009, status: 'unwatched', themes: [], logo: '/img/logos/18.png' };
const card = (props) => <SeasonCard season={{ ...season, ...props }} expanded={false} onToggle={() => {}} />;

test('the logo holds the spot until the winner takes its place', () => {
  const { container, rerender } = render(card());
  expect(container.querySelector('.card-logo')).toHaveAttribute('src', '/img/logos/18.png');
  expect(container.querySelector('.champ')).toBeNull();
  rerender(card({ status: 'watched', winner_image: '/img/w.jpg' }));
  expect(container.querySelector('.card-logo')).toBeNull();
  expect(container.querySelector('.champ')).toHaveClass('revealed');
});

test('winners already there on page load do not animate', () => {
  const { container } = render(card({ status: 'watched', winner_image: '/img/w.jpg' }));
  expect(container.querySelector('.champ')).not.toHaveClass('revealed');
});

test('un-marking and re-marking a watched season animates the face again', () => {
  const watched = { status: 'watched', winner_image: '/img/w.jpg' };
  const { container, rerender } = render(card(watched));
  rerender(card());
  rerender(card(watched));
  expect(container.querySelector('.champ')).toHaveClass('revealed');
});

test('the line under the title says where you stand, and who won once watched', () => {
  const { container, rerender } = render(card({ themes: ['returnee'] }));
  const sub = () => container.querySelector('.sub').textContent;
  expect(sub()).toBe('2009, returnees');
  rerender(card({ status: 'in_progress' }));
  expect(sub()).toBe('2009, watching');
  rerender(card({ status: 'watched', winner_name: 'J.T. Thomas', winner_image: '/img/w.jpg' }));
  expect(sub()).toBe('2009, won by J.T. Thomas');
  rerender(card({ status: 'watched' }));
  expect(sub()).toBe('2009, watched');
});
