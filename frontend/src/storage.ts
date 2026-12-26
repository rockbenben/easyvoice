// Browser privacy settings can block access, and a full quota can reject writes.
export function readPreference(key: string) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function savePreference(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // React state retains the selection until this page is closed.
  }
}
