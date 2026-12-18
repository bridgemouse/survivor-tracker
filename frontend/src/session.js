import { createContext } from 'react';

/** Who is using the app. With nobody set (as in tests of one screen) there is just one list. */
export const Session = createContext({ viewer: null, households: [], switchPerson: null, reload: null });

const list = new Intl.ListFormat('en-US', { type: 'conjunction' });
export const listNames = (viewers) => list.format(viewers.map((v) => v.name));
