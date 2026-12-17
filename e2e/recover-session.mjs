// Test client follows the production dashboard's single-flight refresh protocol.
export function ownerRequest(request, owner, api, origin) {
  let refreshing = null;
  return async (method, path, data) => {
    const execute = () => request.fetch(`${api}${path}`, { method: method.toUpperCase(), data,
      headers: { Origin: origin, 'X-CSRF-Token': owner.csrf } });
    const response = await execute();
    if (response.status() !== 401) return response;
    if (!refreshing) refreshing = (async () => {
      const nonce = await request.get(`${api}/auth/csrf`, { headers: { Origin: origin } });
      if (nonce.status() !== 200) return false;
      owner.csrf = (await nonce.json()).csrf_token;
      const refreshed = await request.post(`${api}/auth/refresh`, { data: {},
        headers: { Origin: origin, 'X-CSRF-Token': owner.csrf } });
      if (refreshed.status() !== 200) return false;
      owner.csrf = (await refreshed.json()).csrf_token;
      return true;
    })().finally(() => { refreshing = null; });
    return await refreshing ? execute() : response;
  };
}
