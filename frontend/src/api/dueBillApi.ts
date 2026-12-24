import axios from 'axios';

function ignoreSessionFlag(token: string) {
  void token;
}

export function addDueBill(data: unknown, token: string) {
  ignoreSessionFlag(token);
  return axios.post('/api/duebills/', data);
}

export function editDueBill(id: number, data: unknown, token: string) {
  ignoreSessionFlag(token);
  return axios.patch(`/api/duebills/${id}/`, data);
}

export function deleteDueBill(id: number, token: string) {
  ignoreSessionFlag(token);
  return axios.delete(`/api/duebills/${id}/`);
}

export function addBankAccountInstance(data: unknown, token: string) {
  ignoreSessionFlag(token);
  return axios.post('/api/bankaccountinstances/', data);
}

export function editBankAccountInstance(id: number, data: unknown, token: string) {
  ignoreSessionFlag(token);
  return axios.patch(`/api/bankaccountinstances/${id}/`, data);
}

export function deleteBankAccountInstance(id: number, token: string) {
  ignoreSessionFlag(token);
  return axios.delete(`/api/bankaccountinstances/${id}/`);
}
