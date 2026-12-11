import { useEffect, useState } from 'react';
import axios from 'axios';
import { parseApiError, withInputError, type ApiFieldErrors } from './utils/apiError';
import { useToast } from './components/ToastProvider';
import FieldHint from './components/FieldHint';
import { BANK_PAY_ON_OPTIONS, type BankPayOn } from './types';

// Bank Accounts management page for Budg SPA

interface BankAccount {
  id: number;
  name: string;
  font_color: string;
  url?: string;
  pay_on?: BankPayOn;
}

const payOnLabel = (value?: string) =>
  BANK_PAY_ON_OPTIONS.find(option => option.value === value)?.label || 'My paydays';

interface BankAccountsPageProps {
  token: string;
}

const BankAccountsPage = ({ token }: BankAccountsPageProps) => {
  const showToast = useToast();
  const [accounts, setAccounts] = useState<BankAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showModal, setShowModal] = useState(false);
  const [editAccount, setEditAccount] = useState<BankAccount | null>(null);
  const [form, setForm] = useState({ name: '', font_color: '', url: '', pay_on: 'my_payday' });
  const [formError, setFormError] = useState<string | null>(null);
  const [formFieldErrors, setFormFieldErrors] = useState<ApiFieldErrors>({});
  const [formLoading, setFormLoading] = useState(false);

  useEffect(() => {
    if (!token) return;
    setLoading(true);
    setError(null);
    axios.get('/api/bankaccounts/', {
      headers: { Authorization: `Bearer ${token}` }
    })
      .then(res => {
        setAccounts(res.data);
        setLoading(false);
      })
      .catch((error) => {
        setError(parseApiError(error).message);
        setLoading(false);
      });
  }, [token]);

  const handleFormChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    setForm({ ...form, [e.target.name]: e.target.value });
    setFormFieldErrors(errors => ({ ...errors, [e.target.name]: '' }));
  };
  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setFormFieldErrors({});
    setFormLoading(true);
    const req = editAccount
      ? axios.put(`/api/bankaccounts/${editAccount.id}/`, form, { headers: { Authorization: `Bearer ${token}` } })
      : axios.post('/api/bankaccounts/', form, { headers: { Authorization: `Bearer ${token}` } });
    req.then(() => {
      setShowModal(false);
      setEditAccount(null);
      setForm({ name: '', font_color: '', url: '', pay_on: 'my_payday' });
      setFormLoading(false);
      setLoading(true);
      setError(null);
      axios.get('/api/bankaccounts/', { headers: { Authorization: `Bearer ${token}` } })
        .then(res => {
          setAccounts(res.data);
          setLoading(false);
        })
        .catch((error) => {
          setError(parseApiError(error).message);
          setLoading(false);
        });
    })
      .catch((error) => {
        const parsed = parseApiError(error);
        setFormFieldErrors(parsed.fieldErrors);
        if (parsed.message) setFormError(parsed.message);
        setFormLoading(false);
      });
  };
  const handleEdit = (account: BankAccount) => {
    setEditAccount(account);
    setForm({ name: account.name, font_color: account.font_color, url: account.url || '', pay_on: account.pay_on || 'my_payday' });
    setShowModal(true);
  };
  const handleDelete = (id: number) => {
    if (!window.confirm('Delete this bank account?')) return;
    setLoading(true);
    axios.delete(`/api/bankaccounts/${id}/`, { headers: { Authorization: `Bearer ${token}` } })
      .then(() => {
        setAccounts(accounts.filter(a => a.id !== id));
        setLoading(false);
      })
      .catch((error) => {
        const { message } = parseApiError(error);
        if (message) showToast(message);
        setLoading(false);
      });
  };

  return (
    <div className="mb-8">
      <div className="flex items-center justify-between mb-2">
        <h2 className="text-2xl font-bold">Bank Accounts</h2>
        <button className="btn btn-primary btn-sm" onClick={() => { setShowModal(true); setEditAccount(null); setForm({ name: '', font_color: '', url: '', pay_on: 'my_payday' }); }}>Add Bank Account</button>
      </div>
      {loading && <div>Loading...</div>}
      {error && <div className="alert alert-error mb-2">{error}</div>}
      {!loading && !error && (
        <div className="overflow-x-auto rounded-lg shadow mb-2">
          <table className="table table-zebra w-full">
            <thead>
              <tr>
                <th className="font-bold">Name</th>
                <th className="font-bold">Shows up on</th>
                <th className="font-bold">Font Color</th>
                <th className="font-bold">URL</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {accounts.map(account => (
                <tr key={account.id}>
                  <td style={{ color: account.font_color || '#000000', fontWeight: 'bold' }}>{account.name}</td>
                  <td>{payOnLabel(account.pay_on)}</td>
                  <td>
                    <span style={{ background: account.font_color || '#000000', padding: '0.2em 0.8em', borderRadius: '4px', color: '#fff', fontWeight: 'bold' }}>{account.font_color}</span>
                  </td>
                  <td>
                    {account.url ? (
                      <a href={account.url} target="_blank" rel="noopener noreferrer" className="link link-primary">
                        {account.url}
                      </a>
                    ) : '-'}
                  </td>
                  <td>
                    <button className="btn btn-xs btn-outline btn-info mr-2" onClick={() => handleEdit(account)}>Edit</button>
                    <button className="btn btn-xs btn-outline btn-error" onClick={() => handleDelete(account.id)}>Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {/* Bank Account Modal */}
      {showModal && (
        <div className="modal modal-open z-50" onClick={() => { setShowModal(false); setEditAccount(null); setForm({ name: '', font_color: '', url: '', pay_on: 'my_payday' }); }}>
          <div className="modal-box w-full max-w-lg relative" onClick={e => e.stopPropagation()}>
            <button
              type="button"
              className="btn btn-sm btn-circle btn-ghost absolute right-2 top-2"
              onClick={() => { setShowModal(false); setEditAccount(null); setForm({ name: '', font_color: '', url: '', pay_on: 'my_payday' }); }}
              aria-label="Close"
            >✕</button>
            <h2 className="font-bold text-xl mb-4">{editAccount ? 'Edit' : 'Add'} Bank Account</h2>
            <form onSubmit={handleSubmit} className="flex flex-col gap-3">
              <div className="form-control">
                <label className="label">
                  <span className="label-text">Name</span>
                </label>
                <input name="name" value={form.name} onChange={handleFormChange} required className={withInputError(formFieldErrors, 'name')} />
                <FieldHint message={formFieldErrors.name} />
              </div>
              <div className="form-control">
                <label className="label" htmlFor="edit-bank-account-pay-on">
                  <span className="label-text">Shows up on</span>
                </label>
                <select
                  id="edit-bank-account-pay-on"
                  name="pay_on"
                  value={form.pay_on}
                  onChange={handleFormChange}
                  className="select select-bordered"
                >
                  {BANK_PAY_ON_OPTIONS.map(option => (
                    <option key={option.value} value={option.value}>{option.label}</option>
                  ))}
                </select>
                <span className="text-sm mt-1 opacity-70">My paydays and her paydays are every other Friday. First of the month is for accounts recorded once a month.</span>
              </div>
              <div className="form-control">
                <label className="label">
                  <span className="label-text">Font Color</span>
                </label>
                <input name="font_color" value={form.font_color} onChange={handleFormChange} required type="color" className="input input-bordered" />
              </div>
              <div className="form-control">
                <label className="label">
                  <span className="label-text">URL</span>
                </label>
                <input name="url" value={form.url} onChange={handleFormChange} className={withInputError(formFieldErrors, 'url')} />
                <FieldHint message={formFieldErrors.url} />
              </div>
              <div className="flex gap-2 mt-2">
                <button type="submit" disabled={formLoading} className="btn btn-primary w-full">Save</button>
              </div>
              {formError && <div className="text-error text-center">{formError}</div>}
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default BankAccountsPage; 