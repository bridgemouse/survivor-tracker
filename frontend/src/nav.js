import { createContext } from 'react';

/** Lets something deep in the tree (the bio sheet) jump the season list elsewhere. */
export const SeasonNav = createContext({ jump: null, titleOf: () => null, logoOf: () => null, opened: () => {} });
