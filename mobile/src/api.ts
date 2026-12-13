// Backend client. No secrets here: the Reactor and judge keys live only in the backend.
import { File, Paths, UploadType } from 'expo-file-system';

const apiUrl = (process.env.EXPO_PUBLIC_API_URL || 'http://localhost:8000').replace(/\/$/, '');
export const liveMapUrl = `${apiUrl}/sf.html`;
export const SF_BBOX = [-122.52, 37.70, -122.35, 37.84]; // west, south, east, north
export const inSF = (lat?: number | null, lng?: number | null) =>
  lat != null && lng != null && lng >= SF_BBOX[0] && lng <= SF_BBOX[2] && lat >= SF_BBOX[1] && lat <= SF_BBOX[3];
export const media = (path?: string | null) => (path ? apiUrl + path : null);

export type Row = { question: string; predicted: string; real: string; match: boolean | null; skipped: boolean; note?: string };
export type Variant = { kind?: string; label: string; status: string; gen_status?: string; outcome?: string; outcome_note?: string; video_url?: string | null; error?: string };
export type Case = {
  id: string; status: string; stage: string; error: string | null; score: number | null; table: Row[] | null;
  t0: number; seconds: number; clip_name?: string; source: string; ego_action?: string;
  tags?: { scene_type: string; light: string; weather: string };
  start_url?: string; side_by_side_url?: string; label: string; variants: Record<string, Variant>; halted?: string | null;
  lat: number | null; lng: number | null; location_source: string | null; camera?: string;
  map_context?: { error?: string; nearest_road?: string | null; on_footway?: boolean; crossing_within_m?: number | null } | null; cf_stack_url?: string; cf_event?: string | null;
};

async function json<T>(r: Response): Promise<T> {
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((body as any).detail || `HTTP ${r.status}`);
  return body as T;
}

export const getCase = (id: string) => fetch(`${apiUrl}/cases/${id}`).then(r => json<Case>(r));

export async function createCase(opts: {
  uri: string; type: string; t0: number; seconds: number; source: string;
  camera: 'car' | 'bicycle' | 'robot'; lat?: number; lng?: number; locationSource?: string;
  contributor?: string; onProgress?: (fraction: number) => void;
}): Promise<string> {
  // SDK 58's fetch no longer streams {uri, name, type} FormData parts ("Unsupported FormDataPart").
  // Upload natively from disk instead: no whole-video copy in JS memory either.
  const parameters: Record<string, string> = {
    t0: String(opts.t0), seconds: String(opts.seconds), source: opts.source, camera: opts.camera,
  };
  if (opts.lat != null && opts.lng != null) {
    parameters.lat = String(opts.lat);
    parameters.lng = String(opts.lng);
    if (opts.locationSource) parameters.location_source = opts.locationSource;
  }
  if (opts.contributor) parameters.contributor = opts.contributor;
  let res;
  try {
    res = await new File(opts.uri).upload(`${apiUrl}/cases`, {
      uploadType: UploadType.MULTIPART, fieldName: 'clip', mimeType: opts.type, parameters,
      sessionType: 'foreground',
      onProgress: p => opts.onProgress?.(p.totalBytes > 0 ? p.bytesSent / p.totalBytes : 0),
    });
  } catch (e: any) {
    throw new Error(`Can't reach the server at ${apiUrl} (${e.message}). Is the phone on the same Wi-Fi as the Mac?`);
  }
  let body: any = {};
  try { body = JSON.parse(res.body); } catch {}
  if (res.status < 200 || res.status >= 300) throw new Error(body.detail || `Upload failed (HTTP ${res.status})`);
  return body.case_id;
}

export async function startWhatIfs(id: string, actions: string[], event?: string): Promise<void> {
  const r = await fetch(`${apiUrl}/cases/${id}/counterfactuals`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ actions, event: event?.trim() || null }),
  });
  await json(r);
}

// Anonymous contributor id: random, stored on this phone only. It links uploads to the rewards ledger.
let cachedId: string | null = null;
export async function contributorId(): Promise<string> {
  if (cachedId) return cachedId;
  const f = new File(Paths.document, 'reality-check-contributor-v1.txt');
  try {
    if (f.exists) {
      const id = (await f.text()).trim();
      if (/^[A-Za-z0-9_-]{8,64}$/.test(id)) return (cachedId = id);
    }
  } catch {}
  const chars = 'abcdefghijklmnopqrstuvwxyz0123456789';
  let id = 'c';
  for (let i = 0; i < 23; i++) id += chars[Math.floor(Math.random() * chars.length)];
  try { if (!f.exists) f.create(); await f.write(id); } catch {}
  return (cachedId = id);
}

export type EarnItem = { case_id: string; created: number; camera: string; score: number | null; status: string; cents: number; lines: string[]; where?: string | null };
export type Earnings = {
  total_cents: number; clips: number; processing: number; payouts_live: boolean; daily_cap: number;
  summary: { today_cents: number; today_clips: number; accepted: number; avg_score: number | null; hard_cases: number;
    by_camera: Record<string, number> };
  rates: { key: string; label: string; cents: number }[]; items: EarnItem[];
};
export const getEarnings = async () => fetch(`${apiUrl}/contributors/${await contributorId()}/earnings`).then(r => json<Earnings>(r));

export type ChatMsg = { role: 'user' | 'assistant'; content: string };
export async function helpChat(messages: ChatMsg[]): Promise<string> {
  let r: Response;
  try {
    r = await fetch(`${apiUrl}/help/chat`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages, contributor: await contributorId() }),
    });
  } catch {
    throw new Error(`Can't reach the server at ${apiUrl}. Is the phone on the same Wi-Fi as the Mac?`);
  }
  return (await json<{ reply: string }>(r)).reply;
}

export type Bounty = {
  id: string; camera: 'car' | 'robot'; scene_type: string; light: string; weather: string; title: string;
  need: number; have: number; mean_score: number | null; bonus_cents: number; why: string; tip: string;
};
export const getBounties = () => fetch(`${apiUrl}/bounties`).then(r => json<{ bounties: Bounty[] }>(r)).then(d => d.bounties);
