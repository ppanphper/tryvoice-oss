/**
 * VoiceSpace management panel — settings tab for discovering, adopting,
 * editing, and deleting VoiceSpaces.
 */

import {
  listSpaces, discoverSpaces, adoptSpace, deleteSpace, upsertSpace,
  type VoiceSpace,
} from '../network/spaces-api';

let _spaces: VoiceSpace[] = [];
let _discovered: VoiceSpace[] = [];

function _el<T extends HTMLElement>(id: string): T | null {
  return document.getElementById(id) as T | null;
}

export function initSpacesPanel(): void {
  const btn = _el<HTMLButtonElement>('spaces-discover-btn');
  btn?.addEventListener('click', () => _onDiscover());
  _loadSpaces();
}

async function _loadSpaces(): Promise<void> {
  try {
    _spaces = await listSpaces();
  } catch {
    _spaces = [];
  }
  _renderSpaces();
}

async function _onDiscover(): Promise<void> {
  const btn = _el<HTMLButtonElement>('spaces-discover-btn');
  const status = _el<HTMLDivElement>('spaces-discover-status');
  if (btn) { btn.disabled = true; btn.textContent = '发现中…'; }
  if (status) { status.style.display = 'block'; status.textContent = '正在从 Gateway 拉取会话…'; }

  try {
    _discovered = await discoverSpaces();
    const newCount = _discovered.filter(s => s.is_new).length;
    if (status) {
      status.textContent = `发现 ${_discovered.length} 个会话，其中 ${newCount} 个为新会话`;
    }
    _renderSpaces();
  } catch (e) {
    if (status) { status.textContent = `发现失败: ${e}`; }
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '发现会话'; }
  }
}

function _renderSpaces(): void {
  const root = _el<HTMLDivElement>('spaces-list');
  if (!root) return;
  root.innerHTML = '';

  const existingIds = new Set(_spaces.map(s => s.id));
  const newSuggestions = _discovered.filter(s => s.is_new && !existingIds.has(s.id));

  if (newSuggestions.length > 0) {
    const heading = document.createElement('h4');
    heading.textContent = '可采纳的新会话';
    heading.style.cssText = 'margin:0 0 8px;font-size:14px;color:var(--text-primary);';
    root.appendChild(heading);

    for (const space of newSuggestions) {
      root.appendChild(_renderSuggestionCard(space));
    }
  }

  if (_spaces.length > 0) {
    const heading = document.createElement('h4');
    heading.textContent = '已配置的 Space';
    heading.style.cssText = 'margin:16px 0 8px;font-size:14px;color:var(--text-primary);';
    root.appendChild(heading);

    for (const space of _spaces) {
      root.appendChild(_renderSpaceCard(space));
    }
  }

  if (_spaces.length === 0 && newSuggestions.length === 0) {
    const p = document.createElement('p');
    p.style.cssText = 'color:var(--text-secondary);font-size:13px;';
    p.textContent = '暂无 Space。点击「发现会话」从 Gateway 拉取。';
    root.appendChild(p);
  }
}

function _renderSuggestionCard(space: VoiceSpace): HTMLElement {
  const card = document.createElement('div');
  card.style.cssText = 'border:1px dashed var(--border);border-radius:8px;padding:10px 12px;margin-bottom:8px;display:flex;align-items:center;gap:10px;';

  const info = document.createElement('div');
  info.style.cssText = 'flex:1;min-width:0;';
  info.innerHTML = `
    <div style="font-weight:500;font-size:13px;color:var(--text-primary);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${_esc(space.display_name)}</div>
    <div style="font-size:11px;color:var(--text-secondary);margin-top:2px;">
      ${space.mirror_telegram?.thread_id ? 'Topic #' + _esc(space.mirror_telegram.thread_id) : '私聊'}
      &middot; 唤醒词: ${_esc(space.wake_word || '(无)')}
    </div>
  `;

  const adoptBtn = document.createElement('button');
  adoptBtn.className = 'btn-primary';
  adoptBtn.textContent = '采纳';
  adoptBtn.style.cssText = 'padding:4px 12px;font-size:12px;white-space:nowrap;';
  adoptBtn.addEventListener('click', async () => {
    adoptBtn.disabled = true;
    adoptBtn.textContent = '…';
    try {
      await adoptSpace(space);
      await _loadSpaces();
      _discovered = _discovered.filter(d => d.id !== space.id);
      _renderSpaces();
    } catch (e) {
      adoptBtn.textContent = '失败';
      console.error('adopt failed', e);
    }
  });

  card.appendChild(info);
  card.appendChild(adoptBtn);
  return card;
}

function _renderSpaceCard(space: VoiceSpace): HTMLElement {
  const card = document.createElement('div');
  card.style.cssText = 'border:1px solid var(--border);border-radius:8px;padding:10px 12px;margin-bottom:8px;';

  const topRow = document.createElement('div');
  topRow.style.cssText = 'display:flex;align-items:center;gap:8px;';

  const nameInput = document.createElement('input');
  nameInput.type = 'text';
  nameInput.value = space.display_name;
  nameInput.style.cssText = 'flex:1;min-width:0;font-size:13px;padding:4px 8px;border:1px solid var(--border);border-radius:4px;background:var(--bg-input);color:var(--text-primary);';

  const wakeInput = document.createElement('input');
  wakeInput.type = 'text';
  wakeInput.value = space.wake_word;
  wakeInput.placeholder = '唤醒词';
  wakeInput.style.cssText = 'width:100px;font-size:13px;padding:4px 8px;border:1px solid var(--border);border-radius:4px;background:var(--bg-input);color:var(--text-primary);';

  const saveBtn = document.createElement('button');
  saveBtn.textContent = '保存';
  saveBtn.style.cssText = 'padding:4px 10px;font-size:12px;cursor:pointer;';
  saveBtn.addEventListener('click', async () => {
    const updated: VoiceSpace = {
      ...space,
      display_name: nameInput.value.trim() || space.display_name,
      wake_word: wakeInput.value.trim(),
    };
    try {
      await upsertSpace(updated);
      await _loadSpaces();
    } catch (e) {
      console.error('save space failed', e);
    }
  });

  const delBtn = document.createElement('button');
  delBtn.textContent = '删除';
  delBtn.style.cssText = 'padding:4px 10px;font-size:12px;color:#e74c3c;cursor:pointer;';
  delBtn.addEventListener('click', async () => {
    if (!confirm(`确定删除 Space "${space.display_name}"？`)) return;
    try {
      await deleteSpace(space.id);
      await _loadSpaces();
    } catch (e) {
      console.error('delete space failed', e);
    }
  });

  topRow.appendChild(nameInput);
  topRow.appendChild(wakeInput);
  topRow.appendChild(saveBtn);
  topRow.appendChild(delBtn);
  card.appendChild(topRow);

  const meta = document.createElement('div');
  meta.style.cssText = 'font-size:11px;color:var(--text-secondary);margin-top:6px;';
  const p = space.participants[0];
  const mirrorInfo = space.mirror_telegram
    ? `chat: ${_esc(space.mirror_telegram.chat_id || '-')}${space.mirror_telegram.thread_id ? ' / topic: ' + _esc(space.mirror_telegram.thread_id) : ''}`
    : '无 mirror';
  meta.textContent = `Bot: ${p?.bot_id || '-'} · ${mirrorInfo} · Mode: ${space.mode}`;
  card.appendChild(meta);

  return card;
}

function _esc(s: string): string {
  const d = document.createElement('div');
  d.textContent = s;
  return d.innerHTML;
}
