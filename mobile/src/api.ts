// Backend client. No secrets here: the Reactor and judge keys live only in the backend.
let apiUrl = (process.env.EXPO_PUBLIC_API_URL || 'http://localhost:8000').replace(/\/$/, '');

export const getApiUrl = () => apiUrl;
export const setApiUrl = (url: string) => { apiUrl = url.trim().replace(/\/$/, ''); };
export const media = (path?: string | null) => (path ? apiUrl + path : null);

export type Row = { question: string; predicted: string; real: string; match: boolean | null; skipped: boolean; note?: string };
export type Variant = { label: string; status: string; gen_status?: string; outcome?: string; outcome_note?: string; video_url?: string | null; error?: string };
export type Case = {
  id: string; status: string; stage: string; error: string | null; score: number | null; table: Row[] | null;
  t0: number; seconds: number; clip_name?: string; source: string; ego_action?: string;
  tags?: { scene_type: string; light: string; weather: string };
  start_url?: string; side_by_side_url?: string; label: string; variants: Record<string, Variant>; halted?: string | null;
};
export type CaseSummary = { id: string; status: string; score: number | null; t0: number; clip_name?: string; start_url?: string; tags?: Case['tags'] };

async function json<T>(r: Response): Promise<T> {
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((body as any).detail || `HTTP ${r.status}`);
  return body as T;
}

export const listCases = () => fetch(`${apiUrl}/cases`).then(r => json<CaseSummary[]>(r));
export const getCase = (id: string) => fetch(`${apiUrl}/cases/${id}`).then(r => json<Case>(r));
export const health = () => fetch(`${apiUrl}/health`).then(r => json<{ ok: boolean; reactor_key: boolean; judge_model: string }>(r));

export async function createCase(opts: {
  uri: string; name: string; type: string; t0: number; seconds: number; source: string;
  camera: 'car' | 'bicycle'; lat?: number; lng?: number;
}): Promise<string> {
  const fd = new FormData();
  // React Native's FormData streams a local file from {uri, name, type}.
  fd.append('clip', { uri: opts.uri, name: opts.name, type: opts.type } as any);
  fd.append('t0', String(opts.t0));
  fd.append('seconds', String(opts.seconds));
  fd.append('source', opts.source);
  fd.append('camera', opts.camera);
  if (opts.lat != null && opts.lng != null) { fd.append('lat', String(opts.lat)); fd.append('lng', String(opts.lng)); }
  const r = await fetch(`${apiUrl}/cases`, { method: 'POST', body: fd });
  return (await json<{ case_id: string }>(r)).case_id;
}
