import { useEffect, useState } from 'react';
import axios from 'axios';
import './App.css';
import { Routes, Route, NavLink, Navigate, useLocation, useNavigate } from 'react-router-dom';
import BillsPage from './BillsPage';
import StatusesPage from './StatusesPage';
import RecurrencesPage from './RecurrencesPage';
import CategoriesPage from './CategoriesPage';
import BankAccountsPage from './BankAccountsPage';
import MainPage from './MainPage';
import React from 'react';
import { installSessionRefresh } from './api/client';
import TurnstileWidget from './components/TurnstileWidget';
import ChangePasswordModal from './components/ChangePasswordModal';
import AccountPanel from './AccountPanel';
import { ForgotPasswordPage, PrivacyPage, ResetPasswordPage, SignupPage, TermsPage } from './PublicPages';

const SESSION = 'session';

function loginFailureMessage(error: unknown): string {
  if (!axios.isAxiosError(error)) return 'Invalid username or password';
  if (error.response?.status === 429) {
    return 'Too many sign-in attempts. Wait a minute and try again.';
  }
  const detail = error.response?.data?.detail;
  if (typeof detail === 'string' && /human/i.test(detail)) return detail;
  return 'Invalid username or password';
}

function AppContent() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [session, setSession] = useState<'unknown' | 'in' | 'out'>('unknown');
  const [loginError, setLoginError] = useState<string | null>(null);
  const [authMessage, setAuthMessage] = useState<string | null>(null);
  const [siteKey, setSiteKey] = useState('');
  const [humanToken, setHumanToken] = useState('');
  const [humanReset, setHumanReset] = useState(0);
  const [humanError, setHumanError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [configureOpen, setConfigureOpen] = useState(false);
  const [showPasswordModal, setShowPasswordModal] = useState(false);
  const [passwordMessage, setPasswordMessage] = useState<string | null>(null);
  const configureRef = React.useRef<HTMLDivElement>(null);
  const navigate = useNavigate();
  const location = useLocation();

  React.useEffect(() => {
    if (!configureOpen) return;
    function handleClick(e: MouseEvent) {
      if (configureRef.current && !configureRef.current.contains(e.target as Node)) {
        setConfigureOpen(false);
      }
    }
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, [configureOpen]);

  useEffect(() => {
    try {
      localStorage.removeItem('token');
      localStorage.removeItem('refreshToken');
      localStorage.removeItem('budg.grokApiKey');
    } catch {
      // Storage can be blocked. The session still lives in httpOnly cookies.
    }
    const storedMessage = sessionStorage.getItem('authMessage');
    if (storedMessage) {
      setAuthMessage(storedMessage);
      sessionStorage.removeItem('authMessage');
    }
    const eject = installSessionRefresh(() => {
      const message = 'Your session has expired. Please log in again.';
      sessionStorage.setItem('authMessage', message);
      setAuthMessage(message);
      setSession('out');
      navigate('/');
    });
    axios.get('/api/session/')
      .then(() => setSession('in'))
      .catch(() => setSession('out'));
    return eject;
  }, [navigate]);

  useEffect(() => {
    if (session !== 'out') return;
    let cancelled = false;
    axios.get('/api/turnstile/')
      .then((response) => {
        if (cancelled) return;
        const key = String(response.data.site_key || '');
        if (key) setSiteKey(key);
        else setHumanError('Human check could not be loaded. Refresh the page.');
      })
      .catch(() => {
        if (!cancelled) setHumanError('Human check could not be loaded. Refresh the page.');
      });
    return () => {
      cancelled = true;
    };
  }, [session]);

  const handleLogin = (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError(null);
    setAuthMessage(null);
    if (!humanToken) {
      setLoginError('Confirm you are human before signing in.');
      return;
    }
    setSubmitting(true);
    axios.get('/api/csrf/')
      .then(() => axios.post('/api/token/', { username, password, turnstile_token: humanToken }))
      .then(() => {
        setPassword('');
        setHumanToken('');
        setSession('in');
      })
      .catch((error) => {
        setHumanToken('');
        setHumanReset((value) => value + 1);
        setLoginError(loginFailureMessage(error));
      })
      .finally(() => setSubmitting(false));
  };

  const handleLogout = () => {
    axios.get('/api/csrf/')
      .catch(() => undefined)
      .finally(() => {
        axios.post('/api/token/logout/').finally(() => setSession('out'));
      });
  };

  if (session === 'unknown') {
    return (
      <div className="min-h-screen flex items-center justify-center bg-base-200">
        <p>Loading...</p>
      </div>
    );
  }

  if (session !== 'in') {
    if (location.pathname === '/privacy') return <PrivacyPage />;
    if (location.pathname === '/terms') return <TermsPage />;
    if (location.pathname === '/signup') return <SignupPage />;
    if (location.pathname === '/forgot-password') return <ForgotPasswordPage />;
    if (location.pathname === '/reset-password') return <ResetPasswordPage />;
    return (
      <div className="min-h-screen flex items-center justify-center bg-base-200">
        <div className="card-body w-full max-w-md">
          <h1 className="card-title text-3xl mb-4 justify-center">Budg - Login</h1>
          {authMessage && (
            <div className="alert alert-warning mb-2 p-2 text-center">{authMessage}</div>
          )}
          <form onSubmit={handleLogin} className="flex flex-col gap-4">
            <div className="form-control">
              <label className="label" htmlFor="login-username">
                <span className="label-text">Username</span>
              </label>
              <input id="login-username" className="input input-bordered" value={username} onChange={e => setUsername(e.target.value)} required autoComplete="username" />
            </div>
            <div className="form-control">
              <label className="label" htmlFor="login-password">
                <span className="label-text">Password</span>
              </label>
              <input id="login-password" className="input input-bordered" type="password" value={password} onChange={e => setPassword(e.target.value)} required autoComplete="current-password" />
            </div>
            <div id="human-check" data-ready={humanToken ? 'true' : 'false'}>
              <p className="text-sm text-center">Confirm you are human</p>
              {siteKey ? (
                <TurnstileWidget
                  siteKey={siteKey}
                  resetKey={humanReset}
                  onToken={setHumanToken}
                  onError={() => setHumanError('Human check could not be loaded. Refresh the page.')}
                />
              ) : (
                <p className="text-sm text-center">{humanError || 'Loading the human check...'}</p>
              )}
              {humanError && siteKey && <p className="text-error text-center text-sm">{humanError}</p>}
            </div>
            <button type="submit" className="btn btn-primary" disabled={!humanToken || submitting}>Login</button>
            {loginError && <div className="text-error text-center">{loginError}</div>}
          </form>
          <p className="text-sm text-center mt-4">
            <a href="/signup">Create an account</a>
            {' · '}
            <a href="/forgot-password">Forgot password</a>
            {' · '}
            <a href="/privacy">Privacy</a>
            {' · '}
            <a href="/terms">Terms</a>
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-base-200 p-4">
      <div className="max-w-custom mx-auto">
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-3xl font-bold">Budg</h1>
          <div className="flex gap-2">
            <AccountPanel onDeleted={() => setSession('out')} />
            <button type="button" className="btn btn-outline" onClick={() => setShowPasswordModal(true)}>Password</button>
            <button onClick={handleLogout} className="btn btn-outline btn-error">Logout</button>
          </div>
        </div>
        {passwordMessage && (
          <div className="alert alert-success mb-4">{passwordMessage}</div>
        )}
        <ChangePasswordModal
          show={showPasswordModal}
          onClose={() => setShowPasswordModal(false)}
          onChanged={() => setPasswordMessage('Password changed.')}
        />
        <div className="tabs mb-8 flex gap-2 items-center">
          <NavLink to="/" className={({ isActive }) => isActive ? 'tab tab-active' : 'tab'}>Home</NavLink>
          <div className="dropdown" id="configure-dropdown" ref={configureRef}>
            <button
              type="button"
              className="tab cursor-pointer"
              onClick={() => setConfigureOpen((open) => !open)}
              aria-expanded={configureOpen}
            >
              Configure
            </button>
            {configureOpen && (
              <ul
                tabIndex={0}
                className="dropdown-content menu p-2 shadow bg-base-100 rounded-box w-52 z-50"
                onClick={() => setConfigureOpen(false)}
              >
                <li><NavLink to="/bills" className={({ isActive }) => isActive ? 'active' : ''}>Bills</NavLink></li>
                <li><NavLink to="/statuses" className={({ isActive }) => isActive ? 'active' : ''}>Statuses</NavLink></li>
                <li><NavLink to="/bankaccounts" className={({ isActive }) => isActive ? 'active' : ''}>Bank Accounts</NavLink></li>
                <li><NavLink to="/categories" className={({ isActive }) => isActive ? 'active' : ''}>Categories</NavLink></li>
                <li><NavLink to="/recurrences" className={({ isActive }) => isActive ? 'active' : ''}>Recurrences</NavLink></li>
              </ul>
            )}
          </div>
        </div>
        <Routes>
          <Route path="/" element={<MainPage token={SESSION} />} />
          <Route path="/bills" element={<BillsPage token={SESSION} />} />
          <Route path="/statuses" element={<StatusesPage token={SESSION} />} />
          <Route path="/bankaccounts" element={<BankAccountsPage token={SESSION} />} />
          <Route path="/categories" element={<CategoriesPage token={SESSION} />} />
          <Route path="/recurrences" element={<RecurrencesPage token={SESSION} />} />
          <Route path="/privacy" element={<PrivacyPage />} />
          <Route path="/terms" element={<TermsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </div>
    </div>
  );
}

function App() {
  return <AppContent />;
}

export default App;
