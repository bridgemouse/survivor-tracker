import { Fragment, useCallback, useEffect, useState } from 'react';
import { getSession, leaveSession } from './api';
import { Session } from './session';
import WhoAreYou from './components/WhoAreYou';

/** Nothing is shown until the server knows who this device is. */
export default function Gate({ children }) {
  const [session, setSession] = useState(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(() => getSession()
    .then((result) => { setSession(result); setFailed(false); })
    .catch(() => setFailed(true)), []);

  useEffect(() => {
    load();
    // Another tab shares the cookie and may have changed who this is, so ask again on coming back.
    const onShown = () => { if (document.visibilityState === 'visible') load(); };
    window.addEventListener('signed-out', load);
    window.addEventListener('focus', load);
    document.addEventListener('visibilitychange', onShown);
    return () => {
      window.removeEventListener('signed-out', load);
      window.removeEventListener('focus', load);
      document.removeEventListener('visibilitychange', onShown);
    };
  }, [load]);

  const switchPerson = useCallback(async () => {
    await leaveSession(); // a failure is the caller's to show
    // The open card or show belonged to the person leaving.
    window.history.replaceState(null, '', window.location.pathname + window.location.search);
    setSession(null);
    await load();
  }, [load]);

  if (!session) {
    return failed ? (
      <div className="app">
        <p className="error" role="alert">Could not reach the app.</p>
        <button className="chip" onClick={load}>Retry</button>
      </div>
    ) : null;
  }
  if (!session.viewer) return <WhoAreYou households={session.households} onDone={load} />;
  return (
    <Session.Provider value={{ ...session, switchPerson, reload: load }}>
      {/* A different person starts the app afresh. */}
      <Fragment key={session.viewer.id}>{children}</Fragment>
    </Session.Provider>
  );
}
