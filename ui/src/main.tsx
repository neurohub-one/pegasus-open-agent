import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './themes/padrao.css';
import './styles.css';
import { App } from './App';
import { applyTheme, savedTheme } from './theme';

void applyTheme(savedTheme());

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
