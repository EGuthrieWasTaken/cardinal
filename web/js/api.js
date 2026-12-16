// Calls to the cardinal server. Three failures matter to the learner, and each gets its own
// error class so the app can say the right thing:
//   Unreachable     the network or the server is down       → "cannot reach the cardinal server"
//   SignInRequired  an access proxy wants the learner to sign in again (a redirect, a 401, or
//                   HTML where JSON was expected)           → "Sign in again"
//   ApiError        the server answered with an error status

export class Unreachable extends Error {
  constructor(message = 'Cannot reach the cardinal server.') {
    super(message);
    this.name = 'Unreachable';
  }
}

export class SignInRequired extends Error {
  constructor(message = 'Your sign-in has expired.') {
    super(message);
    this.name = 'SignInRequired';
  }
}

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

/**
 * Call the JSON API. `path` is relative to the page (`api/lessons`), so the app works under
 * any prefix. Redirects are not followed: an access proxy's sign-in redirect shows up as an
 * opaque redirect, which fetch would otherwise turn into a confusing cross-origin failure.
 */
export async function call(path, { method = 'GET', body, base = globalThis.document?.baseURI ?? globalThis.location?.href, fetchImpl = globalThis.fetch } = {}) {
  let res;
  try {
    res = await fetchImpl(new URL(path, base), {
      method,
      credentials: 'same-origin',
      redirect: 'manual',
      cache: 'no-store',
      headers: { Accept: 'application/json', ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Unreachable();
  }
  if (res.type === 'opaqueredirect' || (res.status >= 300 && res.status < 400)) throw new SignInRequired();
  if (res.status === 401 || res.status === 403) throw new SignInRequired();
  if (res.status === 204) return null;
  const type = res.headers.get('content-type') ?? '';
  if (!type.includes('json')) {
    if (res.ok) throw new SignInRequired(); // a sign-in page where JSON was expected
    throw new ApiError(res.status, `${res.status} ${res.statusText || 'error'}`);
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data?.detail ? String(data.detail) : `${res.status} ${res.statusText}`);
  return data;
}
