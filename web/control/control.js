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
    notice.textContent = '控制台连接中断，正在重试。';
  } finally {
    refreshing = false;
  }
}

for (const card of cards) {
  for (const button of card.querySelectorAll('button')) {
    button.addEventListener('click', async () => {
      if (!key.reportValidity() || pending.has(card)) return;
      const action = button.dataset.action;
      pending.add(card);
      card.querySelectorAll('button').forEach(item => { item.disabled = true; });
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

refresh();
setInterval(refresh, 2000);
