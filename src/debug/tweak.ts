// Look-dev overrides from the URL, for judging a tuned constant in the running game before it is
// written into config/: `?debug=1&t.citYaw=22` replaces it for one page load.
// Off unless the page was opened with `?debug=1`: without it the query string is never read and
// every call returns its default. Call sites run once, while materials and the scene are built.
const params = typeof location !== 'undefined' && new URLSearchParams(location.search).get('debug') === '1'
  ? new URLSearchParams(location.search)
  : null;

export function tweak(name: string, value: number): number {
  if (!params) return value;
  const raw = params.get('t.' + name);
  if (raw === null || raw === '') return value;
  const v = Number(raw);
  return Number.isFinite(v) ? v : value;
}
