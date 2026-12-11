import React, { useState } from 'react';
import axios from 'axios';
import { parseApiError, withInputError, type ApiFieldErrors } from '../utils/apiError';
import FieldHint from './FieldHint';
import { BANK_PAY_ON_OPTIONS } from '../types';

interface AddBankAccountModalProps {
  show: boolean;
  onClose: () => void;
  token: string;
  onAdded?: () => void;
}

const AddBankAccountModal: React.FC<AddBankAccountModalProps> = ({ show, onClose, token, onAdded }) => {
  const [form, setForm] = useState({ name: '', font_color: '', pay_on: 'my_payday' });
  const [formError, setFormError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<ApiFieldErrors>({});
  const [formLoading, setFormLoading] = useState(false);

  if (!show) return null;

  const handleFormChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    setForm({ ...form, [e.target.name]: e.target.value });
    setFieldErrors(errors => ({ ...errors, [e.target.name]: '' }));
  };
  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setFieldErrors({});
    setFormLoading(true);
    axios.post('/api/bankaccounts/', form, { headers: { Authorization: `Bearer ${token}` } })
      .then(() => {
        setForm({ name: '', font_color: '', pay_on: 'my_payday' });
        setFormLoading(false);
        onClose();
        onAdded && onAdded();
      })
      .catch((error) => {
        const parsed = parseApiError(error);
        setFieldErrors(parsed.fieldErrors);
        if (parsed.message) setFormError(parsed.message);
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
        <h2 className="font-bold text-xl mb-4">Add Bank Account</h2>
        <form onSubmit={handleSubmit} className="flex flex-col gap-3">
          <div className="form-control">
            <label className="label" htmlFor="bank-account-name">
              <span className="label-text">Name</span>
            </label>
            <input id="bank-account-name" name="name" value={form.name} onChange={handleFormChange} required className={withInputError(fieldErrors, 'name')} />
            <FieldHint message={fieldErrors.name} />
          </div>
          <div className="form-control">
            <label className="label" htmlFor="bank-account-pay-on">
              <span className="label-text">Shows up on</span>
            </label>
            <select
              id="bank-account-pay-on"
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
            <label className="label" htmlFor="bank-account-font-color-text">
              <span className="label-text">Font Color</span>
            </label>
            <div className="flex items-center gap-2">
              <input
                id="bank-account-font-color"
                name="font_color"
                type="color"
                value={form.font_color || '#000000'}
                onChange={handleFormChange}
                className="input input-bordered w-12 h-12 p-0 border-none bg-transparent"
                style={{ minWidth: '3rem' }}
                aria-label="Font Color Picker"
              />
              <input
                id="bank-account-font-color-text"
                name="font_color"
                type="text"
                value={form.font_color}
                onChange={handleFormChange}
                placeholder="#000000"
                className="input input-bordered w-32"
                maxLength={20}
                aria-label="Font Color Text"
              />
            </div>
          </div>
          <div className="flex gap-2 mt-2">
            <button type="submit" disabled={formLoading} className="btn btn-primary w-full">Add</button>
          </div>
          {formError && <div className="text-error text-center">{formError}</div>}
        </form>
      </div>
    </div>
  );
};

export default AddBankAccountModal; 