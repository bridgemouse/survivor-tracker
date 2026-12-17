import { render } from '@testing-library/react';
import WinnerReveal from './WinnerReveal';

test('the logo and the face declare their size, so the card does not jump as they load', () => {
  render(<WinnerReveal winner={{ name: 'Ann Alpha', image: '/img/a.jpg' }} season={{ title: 'Coral Reach', logo: '/img/logos/4.png' }} onClose={() => {}} />);
  const [logo, face] = document.querySelectorAll('.vote img');
  expect([logo.getAttribute('width'), logo.getAttribute('height')]).toEqual(['170', '113']);
  expect([face.getAttribute('width'), face.getAttribute('height')]).toEqual(['180', '230']);
});
