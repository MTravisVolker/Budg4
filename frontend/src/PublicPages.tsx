import { FormEvent, useEffect, useState } from 'react';
import axios from 'axios';
import { Link, useSearchParams } from 'react-router-dom';
import TurnstileWidget from './components/TurnstileWidget';

function useSite() {
  const [supportEmail, setSupportEmail] = useState('');
  const [resetAvailable, setResetAvailable] = useState(true);
  useEffect(() => {
    axios.get('/api/site/').then((response) => {
      setSupportEmail(String(response.data.support_email || ''));
      setResetAvailable(Boolean(response.data.password_reset_available));
    }).catch(() => undefined);
  }, []);
  return { supportEmail, resetAvailable };
}

function useTurnstile() {
  const [siteKey, setSiteKey] = useState('');
  const [token, setToken] = useState('');
  const [resetKey, setResetKey] = useState(0);
  useEffect(() => {
    axios.get('/api/turnstile/').then((response) => {
      setSiteKey(String(response.data.site_key || ''));
    }).catch(() => undefined);
  }, []);
  return {
    token,
    reset: () => {
      setToken('');
      setResetKey((value) => value + 1);
    },
    widget: siteKey ? (
      <TurnstileWidget siteKey={siteKey} resetKey={resetKey} onToken={setToken} onError={() => setToken('')} />
    ) : <p className="text-sm">Loading the human check...</p>,
  };
}

function Shell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="min-h-screen flex items-center justify-center bg-base-200 p-4">
      <div className="card-body w-full max-w-lg">
        <h1 className="card-title text-3xl mb-4 justify-center">{title}</h1>
        {children}
        <p className="text-sm text-center mt-4">
          <Link to="/">Sign in</Link>
          {' · '}
          <Link to="/privacy">Privacy</Link>
          {' · '}
          <Link to="/terms">Terms</Link>
        </p>
      </div>
    </div>
  );
}

export function PrivacyPage() {
  const { supportEmail } = useSite();
  return (
    <Shell title="Privacy">
      <div className="flex flex-col gap-3 text-sm">
        <p>Budg stores the budget you enter: accounts, bills, balances, and the email on your account.</p>
        <p>AI chat is off until you turn it on. When it is on, the question and the budget records needed to answer it are sent to xAI with the Grok key you paste in. Budg does not store that key.</p>
        <p>You can download your budget or delete the account from the signed-in app.</p>
        <p>{supportEmail ? `Questions: ${supportEmail}` : 'Ask the person who runs this site if you need a copy of your data.'}</p>
      </div>
    </Shell>
  );
}

export function TermsPage() {
  return (
    <Shell title="Terms">
      <div className="flex flex-col gap-3 text-sm">
        <p>Budg is a personal budget tool. You are responsible for the numbers you enter and for keeping your password private.</p>
        <p>Do not use another person's account. You can delete your account and its budget at any time.</p>
        <p>The service is provided as-is. Check important payments against your bank.</p>
      </div>
    </Shell>
  );
}

export function SignupPage() {
  const human = useTurnstile();
  const [form, setForm] = useState({ username: '', email: '', password: '', confirm_password: '' });
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    axios.get('/api/csrf/')
      .then(() => axios.post('/api/account/signup/', { ...form, turnstile_token: human.token }))
      .then(() => setDone(true))
      .catch((requestError) => {
        human.reset();
        const data = requestError.response?.data;
        const first = data && typeof data === 'object' ? Object.values(data)[0] : null;
        setError(typeof first === 'string' ? first : 'The account could not be created.');
      });
  };

  return (
    <Shell title="Create an account">
      {done ? <p>Account created. Sign in to open your budget.</p> : (
        <form className="flex flex-col gap-3" onSubmit={submit}>
          <input className="input input-bordered" placeholder="Username" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} required autoComplete="username" />
          <input className="input input-bordered" type="email" placeholder="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required autoComplete="email" />
          <input className="input input-bordered" type="password" placeholder="Password, at least 12 characters" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required autoComplete="new-password" />
          <input className="input input-bordered" type="password" placeholder="Confirm password" value={form.confirm_password} onChange={(e) => setForm({ ...form, confirm_password: e.target.value })} required autoComplete="new-password" />
          {human.widget}
          <button className="btn btn-primary" type="submit" disabled={!human.token}>Create account</button>
          {error && <p className="text-error text-sm">{error}</p>}
        </form>
      )}
    </Shell>
  );
}

export function ForgotPasswordPage() {
  const human = useTurnstile();
  const { resetAvailable } = useSite();
  const [email, setEmail] = useState('');
  const [message, setMessage] = useState<string | null>(null);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    axios.get('/api/csrf/')
      .then(() => axios.post('/api/account/password-reset/', { email, turnstile_token: human.token }))
      .then((response) => setMessage(response.data.detail))
      .catch((requestError) => {
        human.reset();
        setMessage(requestError.response?.data?.detail || 'The reset email could not be sent.');
      });
  };

  return (
    <Shell title="Reset password">
      {!resetAvailable && <p className="text-sm">Password reset email is not configured on this site yet.</p>}
      <form className="flex flex-col gap-3" onSubmit={submit}>
        <input className="input input-bordered" type="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        {human.widget}
        <button className="btn btn-primary" type="submit" disabled={!human.token || !resetAvailable}>Email a reset link</button>
        {message && <p className="text-sm">{message}</p>}
      </form>
    </Shell>
  );
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [message, setMessage] = useState<string | null>(null);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    axios.get('/api/csrf/')
      .then(() => axios.post('/api/account/password-reset/confirm/', {
        uid: params.get('uid'),
        token: params.get('token'),
        new_password: password,
        confirm_password: confirm,
      }))
      .then((response) => setMessage(response.data.detail))
      .catch((requestError) => {
        const data = requestError.response?.data;
        setMessage(data?.detail || data?.new_password || data?.confirm_password || 'That reset link is not valid.');
      });
  };

  return (
    <Shell title="Choose a new password">
      <form className="flex flex-col gap-3" onSubmit={submit}>
        <input className="input input-bordered" type="password" placeholder="New password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="new-password" />
        <input className="input input-bordered" type="password" placeholder="Confirm password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required autoComplete="new-password" />
        <button className="btn btn-primary" type="submit">Save password</button>
        {message && <p className="text-sm">{message}</p>}
      </form>
    </Shell>
  );
}
