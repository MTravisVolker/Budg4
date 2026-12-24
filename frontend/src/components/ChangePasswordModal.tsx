import React, { useState } from 'react';
import axios from 'axios';
import { parseApiError, withInputError, type ApiFieldErrors } from '../utils/apiError';
import FieldHint from './FieldHint';

interface ChangePasswordModalProps {
  show: boolean;
  onClose: () => void;
  onChanged: () => void;
}

const emptyForm = {
  current_password: '',
  new_password: '',
  confirm_password: '',
};

const ChangePasswordModal: React.FC<ChangePasswordModalProps> = ({ show, onClose, onChanged }) => {
  const [form, setForm] = useState(emptyForm);
  const [formError, setFormError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<ApiFieldErrors>({});
  const [formLoading, setFormLoading] = useState(false);

  if (!show) return null;

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setForm({ ...form, [e.target.name]: e.target.value });
    setFieldErrors(errors => ({ ...errors, [e.target.name]: '' }));
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (form.new_password !== form.confirm_password) {
      setFieldErrors({ confirm_password: 'Enter the same password in both fields.' });
      return;
    }
    setFieldErrors({});
    setFormLoading(true);
    axios.get('/api/csrf/')
      .then(() => axios.post('/api/account/password/', form))
      .then(() => {
        setForm(emptyForm);
        setFormLoading(false);
        onChanged();
        onClose();
      })
      .catch((error) => {
        const parsed = parseApiError(error);
        setFieldErrors(parsed.fieldErrors);
        if (Object.keys(parsed.fieldErrors).length === 0 && parsed.message) {
          setFormError(parsed.message);
        }
        setFormLoading(false);
      });
  };

  return (
    <div className="modal modal-open z-50" onClick={onClose}>
      <div className="modal-box w-full max-w-lg relative" onClick={e => e.stopPropagation()}>
        <button
          type="button"
          className="btn btn-sm btn-circle btn-ghost absolute right-2 top-2"
          onClick={onClose}
          aria-label="Close"
        >✕</button>
        <h2 className="font-bold text-xl mb-2">Change password</h2>
        <p className="text-sm mb-4">Use at least 12 characters. A phrase you can remember works well.</p>
        <form onSubmit={handleSubmit} className="flex flex-col gap-3">
          {formError && <div className="alert alert-error">{formError}</div>}
          <div className="form-control">
            <label className="label" htmlFor="current-password">
              <span className="label-text">Current password</span>
            </label>
            <input
              id="current-password"
              name="current_password"
              type="password"
              value={form.current_password}
              onChange={handleChange}
              required
              autoComplete="current-password"
              className={withInputError(fieldErrors, 'current_password')}
            />
            <FieldHint message={fieldErrors.current_password} />
          </div>
          <div className="form-control">
            <label className="label" htmlFor="new-password">
              <span className="label-text">New password</span>
            </label>
            <input
              id="new-password"
              name="new_password"
              type="password"
              value={form.new_password}
              onChange={handleChange}
              required
              minLength={12}
              autoComplete="new-password"
              className={withInputError(fieldErrors, 'new_password')}
            />
            <FieldHint message={fieldErrors.new_password} />
          </div>
          <div className="form-control">
            <label className="label" htmlFor="confirm-password">
              <span className="label-text">Confirm new password</span>
            </label>
            <input
              id="confirm-password"
              name="confirm_password"
              type="password"
              value={form.confirm_password}
              onChange={handleChange}
              required
              minLength={12}
              autoComplete="new-password"
              className={withInputError(fieldErrors, 'confirm_password')}
            />
            <FieldHint message={fieldErrors.confirm_password} />
          </div>
          <button type="submit" className="btn btn-primary" disabled={formLoading}>
            {formLoading ? 'Saving...' : 'Save password'}
          </button>
        </form>
      </div>
    </div>
  );
};

export default ChangePasswordModal;
