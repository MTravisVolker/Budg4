import axios from 'axios';

axios.defaults.withCredentials = true;
axios.defaults.xsrfCookieName = 'csrftoken';
axios.defaults.xsrfHeaderName = 'X-CSRFToken';

let refreshRequest: Promise<void> | null = null;

function refreshSession() {
  refreshRequest = refreshRequest ?? axios.post('/api/token/refresh/')
    .then(() => undefined)
    .finally(() => {
      refreshRequest = null;
    });
  return refreshRequest;
}

export function installSessionRefresh(onSessionExpired: () => void) {
  const interceptor = axios.interceptors.response.use(
    response => response,
    async error => {
      const original = error.config;
      const url = String(original?.url || '');
      const isAuthCall = url.includes('/api/token/') || url.includes('/api/csrf/') || url.includes('/api/turnstile/');
      if (error.response?.status === 401 && original && !original._retry && !isAuthCall) {
        original._retry = true;
        try {
          await refreshSession();
          return axios(original);
        } catch (refreshError) {
          if (!url.includes('/api/session/')) onSessionExpired();
          return Promise.reject(refreshError);
        }
      }
      return Promise.reject(error);
    },
  );
  return () => axios.interceptors.response.eject(interceptor);
}
