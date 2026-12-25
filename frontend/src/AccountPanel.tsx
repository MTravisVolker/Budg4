import { FormEvent, useState } from 'react';
import axios from 'axios';

export default function AccountPanel({ onDeleted }: { onDeleted: () => void }) {
  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [message, setMessage] = useState<string | null>(null);

  if (!open) {
    return <button type="button" className="btn btn-outline" onClick={() => setOpen(true)}>Account</button>;
  }

  const saveEmail = (event: FormEvent) => {
    event.preventDefault();
    axios.post('/api/account/email/', { email })
      .then(() => setMessage('Email saved. Password reset will use this address.'))
      .catch((error) => setMessage(error.response?.data?.email || 'The email could not be saved.'));
  };

  const download = () => {
    axios.get('/api/account/export/', { responseType: 'blob' }).then((response) => {
      const url = URL.createObjectURL(response.data);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'budg-export.json';
      link.click();
      URL.revokeObjectURL(url);
    }).catch(() => setMessage('The export could not be downloaded.'));
  };

  const remove = (event: FormEvent) => {
    event.preventDefault();
    axios.post('/api/account/delete/', { password, confirm })
      .then(() => onDeleted())
      .catch((error) => {
        const data = error.response?.data;
        setMessage(data?.password || data?.confirm || 'The account could not be deleted.');
      });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="bg-base-100 rounded-box p-4 w-full max-w-md flex flex-col gap-3">
        <div className="flex justify-between items-center">
          <h2 className="font-bold">Account</h2>
          <button type="button" className="btn btn-sm btn-ghost" onClick={() => setOpen(false)}>Close</button>
        </div>
        <form className="flex gap-2" onSubmit={saveEmail}>
          <input className="input input-bordered flex-1" type="email" placeholder="Email for password reset" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <button className="btn btn-primary" type="submit">Save</button>
        </form>
        <button type="button" className="btn btn-outline" onClick={download}>Download my budget</button>
        <form className="flex flex-col gap-2" onSubmit={remove}>
          <p className="text-sm">Deleting the account removes its budget. Type DELETE and enter your password.</p>
          <input className="input input-bordered" type="password" placeholder="Current password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          <input className="input input-bordered" placeholder="Type DELETE" value={confirm} onChange={(e) => setConfirm(e.target.value)} required />
          <button className="btn btn-error" type="submit">Delete account</button>
        </form>
        {message && <p className="text-sm">{message}</p>}
      </div>
    </div>
  );
}
