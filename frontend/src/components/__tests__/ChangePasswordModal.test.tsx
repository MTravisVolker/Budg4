import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import axios from 'axios';
import ChangePasswordModal from '../ChangePasswordModal';

vi.mock('axios');
const mockedAxios = axios as unknown as {
  get: ReturnType<typeof vi.fn>;
  post: ReturnType<typeof vi.fn>;
};

describe('ChangePasswordModal', () => {
  const onClose = vi.fn();
  const onChanged = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    mockedAxios.get.mockResolvedValue({ data: { detail: 'ok' } });
  });

  it('saves a matching password', async () => {
    mockedAxios.post.mockResolvedValueOnce({ data: { detail: 'Password changed.' } });
    render(<ChangePasswordModal show onClose={onClose} onChanged={onChanged} />);
    await userEvent.type(screen.getByLabelText('Current password'), 'secret');
    await userEvent.type(screen.getByLabelText('New password'), 'purple-finance-notebook');
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'purple-finance-notebook');
    await userEvent.click(screen.getByRole('button', { name: 'Save password' }));
    expect(mockedAxios.post).toHaveBeenCalledWith('/api/account/password/', {
      current_password: 'secret',
      new_password: 'purple-finance-notebook',
      confirm_password: 'purple-finance-notebook',
    });
    expect(onChanged).toHaveBeenCalled();
    expect(onClose).toHaveBeenCalled();
  });

  it('shows a mismatch without calling the server', async () => {
    render(<ChangePasswordModal show onClose={onClose} onChanged={onChanged} />);
    await userEvent.type(screen.getByLabelText('Current password'), 'secret');
    await userEvent.type(screen.getByLabelText('New password'), 'purple-finance-notebook');
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'purple-finance-notebooks');
    await userEvent.click(screen.getByRole('button', { name: 'Save password' }));
    expect(screen.getByText('Enter the same password in both fields.')).toBeInTheDocument();
    expect(mockedAxios.post).not.toHaveBeenCalled();
  });
});
