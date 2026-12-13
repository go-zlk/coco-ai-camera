'use strict';

const cards = [...document.querySelectorAll('[data-service]')];
const key = document.querySelector('#key');
const notice = document.querySelector('#notice');
const connection = document.querySelector('#connection');
const pending = new Set();
const labels = {
  running: '运行中', starting: '正在启动', stopping: '正在停止',
  stopped: '已停止', failed: '进程已退出', external: '由其他方式启动',
};
const health = { starting: '等待画面', online: '输入在线', offline: '输入离线' };
let refreshing = false;
let connected = false;

document.querySelector('#credentials').addEventListener('submit', event => event.preventDefault());

function render(card, status) {
  const badge = card.querySelector('.status');
  badge.dataset.tone = status.state === 'failed' || status.health === 'offline' ? 'alert' :
    status.health === 'online' ? 'ok' : 'neutral';
  badge.textContent =
    [labels[status.state], health[status.health]].filter(Boolean).join(' · ');
  const details = card.querySelector('.details');
  details.textContent = '';
  if (status.missing.length) {
    details.textContent = '缺少运行文件：' + status.missing.join('、');
  } else if (status.state === 'failed') {
    details.textContent = '退出码 ' + status.exit_code + ' · 日志：' + status.log;
  }
  details.hidden = !details.textContent;
  const start = card.querySelector('[data-action=start]');
  const stop = card.querySelector('[data-action=stop]');
  start.hidden = ['running', 'starting', 'stopping', 'external'].includes(status.state);
  start.disabled = status.missing.length > 0 || start.hidden;
  stop.hidden = !['starting', 'running', 'stopping'].includes(status.state);
  stop.disabled = status.state === 'stopping';
  card.querySelector('a').hidden = !status.health || !['running', 'external'].includes(status.state);
  if (card.dataset.service === 'live') {
    const canPreview = ['running', 'external'].includes(status.state);
    previewButton.hidden = !canPreview;
    previewButton.disabled = !canPreview;
    if (previewButton.hidden) closePreview();
  }
}

async function request(path, options) {
  const response = await fetch(path, { cache: 'no-store', ...options });
  const payload = await response.json();
  if (!response.ok) {
    const error = new Error(payload.error || '请求失败。');
    error.status = response.status;
    throw error;
  }
  return payload;
}

async function refresh() {
  if (refreshing || pending.size) return;
  refreshing = true;
  try {
    const statuses = await request('/control/status');
    if (pending.size) return;
    for (const card of cards) render(card, statuses[card.dataset.service]);
    if (!connected) notice.textContent = '输入控制口令后可启动或停止服务。';
    connected = true;
    connection.textContent = '设备已连接';
    connection.dataset.tone = 'ok';
  } catch {
    if (pending.size) return;
    connected = false;
    connection.textContent = '连接中断';
    connection.dataset.tone = 'alert';
    for (const card of cards) {
      const badge = card.querySelector('.status');
  badge.dataset.tone = status.state === 'failed' || status.health === 'offline' ? 'alert' :
    status.health === 'online' ? 'ok' : 'neutral';
  badge.textContent = '连接中断';
      card.querySelectorAll('button').forEach(button => { button.disabled = true; });
      card.querySelector('a').hidden = true;
    }
    previewButton.hidden = true;
    closePreview();
    notice.textContent = '控制台连接中断，正在重试。';
  } finally {
    refreshing = false;
  }
}

for (const card of cards) {
  for (const button of card.querySelectorAll('button[data-action]')) {
    button.addEventListener('click', async () => {
      if (!key.reportValidity() || pending.has(card)) return;
      const action = button.dataset.action;
      pending.add(card);
      card.querySelectorAll('button[data-action]').forEach(item => { item.disabled = true; });
      notice.dataset.tone = 'neutral';
      notice.textContent = action === 'start' ? '正在请求启动…' : '正在请求停止…';
      try {
        const status = await request('/control/' + card.dataset.service + '/' + action, {
          method: 'POST', headers: { 'X-Control-Key': key.value },
        });
        render(card, status);
        notice.textContent = action === 'start' ? '启动请求已处理。' : '停止请求已处理。';
      } catch (error) {
        notice.dataset.tone = 'alert';
        notice.textContent = error.message;
        if (error.status === 403) key.select();
      } finally {
        pending.delete(card);
        refresh();
      }
    });
  }
}

const previewButton = document.querySelector('#preview-toggle');
const previewPanel = document.querySelector('#preview');
const previewStatus = document.querySelector('#preview-status');
const previewImage = document.querySelector('#preview-image');
const previewPlaceholder = document.querySelector('#preview-placeholder');
let previewSession;
let previewUrl;

function setPreviewStatus(message, tone) {
  if (previewStatus.textContent !== message) previewStatus.textContent = message;
  previewStatus.dataset.tone = tone;
}

function clearPreviewImage(message) {
  previewImage.hidden = true;
  previewImage.removeAttribute('src');
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = undefined;
  previewPlaceholder.textContent = message;
  previewPlaceholder.hidden = false;
}

function closePreview() {
  if (!previewSession) return;
  previewSession.abort();
  previewSession = undefined;
  clearPreviewImage('等待摄像头画面…');
  previewPanel.hidden = true;
  previewButton.textContent = '打开实时画面';
  previewButton.setAttribute('aria-expanded', 'false');
}

async function showPreview(session) {
  while (!session.signal.aborted) {
    try {
      const response = await fetch('/control/live/preview', {
        headers: { 'X-Control-Key': key.value },
        cache: 'no-store',
        signal: session.signal,
      });
      if (session.signal.aborted) return;
      if (response.status === 403) {
        closePreview();
        notice.dataset.tone = 'alert';
        notice.textContent = '口令不正确，无法查看实时画面。';
        key.select();
        return;
      }
      if (!response.ok || response.headers.get('Content-Type') !== 'image/jpeg') {
        throw new Error('No frame');
      }
      const frame = await response.blob();
      if (session.signal.aborted) return;
      const nextUrl = URL.createObjectURL(frame);
      previewImage.src = nextUrl;
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      previewUrl = nextUrl;
      previewImage.hidden = false;
      previewPlaceholder.hidden = true;
      setPreviewStatus('实时', 'ok');
    } catch {
      if (session.signal.aborted) return;
      clearPreviewImage('暂时收不到画面，正在重连…');
      setPreviewStatus('等待画面', 'alert');
    }
    await new Promise(resolve => setTimeout(resolve, 160));
  }
}

previewButton.addEventListener('click', () => {
  if (previewSession) {
    closePreview();
    return;
  }
  if (!key.reportValidity()) return;
  previewSession = new AbortController();
  previewPanel.hidden = false;
  previewButton.textContent = '关闭实时画面';
  previewButton.setAttribute('aria-expanded', 'true');
  setPreviewStatus('正在连接', 'neutral');
  showPreview(previewSession);
});

refresh();
setInterval(refresh, 2000);
