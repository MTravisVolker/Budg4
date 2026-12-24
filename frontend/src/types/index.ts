export interface DueBill {
  id: number;
  bill: number; // Bill id
  recurrence: number | null;
  amount_due: string;
  total_balance: string;
  draft_account: number | null;
  due_date: string;
  pay_date: string | null;
  status: number | null;
  priority: number;
}

export interface BankAccountInstance {
  id: number;
  bank_account: number;
  balance: string;
  total_balance: string;
  due_date: string;
  pay_date: string | null;
  status: number | null;
  priority: number;
}

export const BANK_PAY_ON_OPTIONS = [
  { value: 'my_payday', label: 'My paydays' },
  { value: 'her_payday', label: 'Her paydays' },
  { value: 'month_start', label: 'First of the month' },
] as const;

export type BankPayOn = (typeof BANK_PAY_ON_OPTIONS)[number]['value'];

export interface BankAccount {
  id: number;
  name: string;
  font_color: string;
  url?: string;
  pay_on?: BankPayOn;
}

export interface Bill {
  id: number;
  name: string;
  default_amount_due: string;
  total_balance: string;
  url: string;
  draft_account: number | null;
  category: number | null;
  recurrence: number | null;
  priority: number;
}

export interface Status {
  id: number;
  name: string;
  highlight_color: string;
  editable?: boolean;
}

export interface Recurrence {
  id: number;
  name: string;
  calculation?: string;
  editable?: boolean;
}

export interface Category {
  id: number;
  name: string;
  url?: string;
  editable?: boolean;
} 