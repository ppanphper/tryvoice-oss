/**
 * VoiceSpace REST API client.
 *
 * Talks to the backend /api/spaces endpoints for CRUD and auto-discovery.
 */

export type SpaceParticipant = {
  bot_id: string;
  session_key: string;
  address_words?: string[];
};

export type SpaceMirrorTelegram = {
  chat_id?: string;
  thread_id?: string;
  token?: string;
};

export type VoiceSpace = {
  id: string;
  display_name: string;
  wake_word: string;
  mode: string;
  participants: SpaceParticipant[];
  mirror_telegram?: SpaceMirrorTelegram;
  is_new?: boolean;
};

export async function listSpaces(): Promise<VoiceSpace[]> {
  const resp = await fetch('/api/spaces');
  if (!resp.ok) throw new Error(`listSpaces: ${resp.status}`);
  return resp.json();
}

export async function upsertSpace(space: VoiceSpace): Promise<VoiceSpace> {
  const resp = await fetch('/api/spaces', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(space),
  });
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({}));
    throw new Error(err.error || `upsertSpace: ${resp.status}`);
  }
  return resp.json();
}

export async function deleteSpace(spaceId: string): Promise<void> {
  const resp = await fetch(`/api/spaces/${encodeURIComponent(spaceId)}`, {
    method: 'DELETE',
  });
  if (!resp.ok) throw new Error(`deleteSpace: ${resp.status}`);
}

export async function discoverSpaces(): Promise<VoiceSpace[]> {
  const resp = await fetch('/api/spaces/discover', { method: 'POST' });
  if (!resp.ok) throw new Error(`discoverSpaces: ${resp.status}`);
  const data = await resp.json();
  return data.spaces || [];
}

export async function adoptSpace(space: VoiceSpace): Promise<VoiceSpace> {
  const resp = await fetch('/api/spaces/adopt', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(space),
  });
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({}));
    throw new Error(err.error || `adoptSpace: ${resp.status}`);
  }
  return resp.json();
}
