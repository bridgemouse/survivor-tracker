import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import Gate from './Gate';
import '@fontsource/barlow-condensed/600.css';
import '@fontsource/barlow-condensed/700.css';
import '@fontsource/karla/400.css';
import '@fontsource/karla/700.css';
import '@fontsource/permanent-marker/400.css';
import './styles.css';

createRoot(document.getElementById('root')).render(<Gate><App /></Gate>);
