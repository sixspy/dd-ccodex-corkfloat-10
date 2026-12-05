const CorkApi = {
  token: localStorage.getItem('corkfloat_token') || '',
  setToken(t) {
    this.token = t || '';
    if (t) localStorage.setItem('corkfloat_token', t);
    else localStorage.removeItem('corkfloat_token');
  },
  headers() {
    return this.token ? { 'X-Token': this.token } : {};
  },
  async json(path, opts = {}) {
    const res = await fetch(path, {
      ...opts,
      headers: { 'Content-Type': 'application/json', ...this.headers(), ...(opts.headers || {}) },
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const msg = data.error || data.detail || res.statusText;
      throw new Error(msg);
    }
    return data;
  },
  login(username, password) {
    return this.json('/api/login', { method: 'POST', body: JSON.stringify({ username, password }) });
  },
  dashboard() { return this.json('/api/dashboard'); },
  blanks() { return this.json('/api/blanks'); },
  registerBlank(body) { return this.json('/api/blanks', { method: 'POST', body: JSON.stringify(body) }); },
  readyBlank(id) { return this.json(`/api/blanks/${id}/ready`, { method: 'POST' }); },
  tanks() { return this.json('/api/tanks'); },
  floatRun(body) { return this.json('/api/float/runs', { method: 'POST', body: JSON.stringify(body) }); },
  sealDraft(body) { return this.json('/api/float/seals', { method: 'POST', body: JSON.stringify(body) }); },
  sealFinal(id) { return this.json(`/api/float/seals/${id}/finalize`, { method: 'POST' }); },
  picks(blankId) {
    const q = blankId ? `?blank_id=${blankId}` : '';
    return this.json('/api/aperture/picks' + q);
  },
  pickDraft(body) { return this.json('/api/aperture/picks', { method: 'POST', body: JSON.stringify(body) }); },
  pickFormal(id) { return this.json(`/api/aperture/picks/${id}/formal`, { method: 'POST' }); },
  steamOpen(body) { return this.json('/api/steam/batches', { method: 'POST', body: JSON.stringify(body) }); },
  steamClose(id) { return this.json(`/api/steam/batches/${id}/close`, { method: 'POST' }); },
  stacks() { return this.json('/api/stacks'); },
  stackPlace(body) { return this.json('/api/stacks', { method: 'POST', body: JSON.stringify(body) }); },
  ship(body) { return this.json('/api/ship/orders', { method: 'POST', body: JSON.stringify(body) }); },
  ships() { return this.json('/api/ship/orders'); },
  shipPanel(mode) { return this.json('/api/ship/panel?mode=' + encodeURIComponent(mode || '冲销')); },
  returnWriteOff(body) { return this.json('/api/returns/write-off', { method: 'POST', body: JSON.stringify(body) }); },
  returnIsolate(body) { return this.json('/api/returns/isolate', { method: 'POST', body: JSON.stringify(body) }); },
  returnIsolateConfirm(code) { return this.json(`/api/returns/isolate/${encodeURIComponent(code)}/confirm`, { method: 'POST' }); },
  returnLedger() { return this.json('/api/returns/ledger'); },
  returnLedgerOne(id) { return this.json(`/api/returns/ledger/${id}`); },
  stubs() { return Promise.all([this.json('/api/stubs/density'), this.json('/api/stubs/optic')]); },
  handbook() { return this.json('/api/handbook'); },
  blankDetail(id) { return this.json(`/api/blanks/${id}`); },
};
