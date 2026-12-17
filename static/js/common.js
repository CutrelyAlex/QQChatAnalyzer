const paths = {
  files: 'M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM3 10h18',
  preview: 'M21 12a9 9 0 0 1-13 8l-5 1 1-5A9 9 0 1 1 21 12M8 10h8m-8 4h5',
  trends: 'M3 4v16h18M6 15l5-6 4 3 6-8m-5 0h5v5',
  relays: 'M3 4h12v8H9l-4 3v-3H3zM18 9h3v10h-2v3l-4-3h-5v-4',
  group: 'M4 20V10h3v10zm7 0V4h3v16zm7 0v-7h3v7z',
  personal: 'M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21a8 7 0 0 1 16 0',
  network: 'M15 5a3 3 0 1 1-6 0 3 3 0 0 1 6 0M8 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0m14 0a3 3 0 1 1-6 0 3 3 0 0 1 6 0M10 8l-4 7m8-7 4 7M8 18h8',
  compare: 'M3 7h17l-4-4m5 14H4l4 4',
  ai: 'M10 4q0 9 8 9-8 0-8 9 0-9-8-9 8 0 8-9ZM19 2v6m-3-3h6',
  reports: 'M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9zm0 0v6h6M8 16h8m-8-4h4',
  help: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 4 3q-1 .4-1 2m0 3h.01',
  shield: 'M12 2 3.5 6v5q0 7 8.5 11 8.5-4 8.5-11V6zM8.5 12l2.5 2.5 5-5',
  menu: 'M3 6h18M3 12h18M3 18h18', right: 'm9 6 6 6-6 6', down:'m6 9 6 6 6-6',
  arrow: 'M4 12h16m-7-7 7 7-7 7', close: 'M6 6l12 12M6 18 18 6',
  upload: 'M12 15V3m-5 5 5-5 5 5M4 14v5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-5',
  download: 'M12 3v12m-5-5 5 5 5-5M4 14v5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-5',
  refresh: 'M20 9a8.5 8.5 0 0 0-15-3L3 9m0-6v6h6M4 15a8.5 8.5 0 0 0 15 3l2-3m0 6v-6h-6',
  search: 'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0m-2 5 6 6',
  sort: 'M4 6h10M4 11h7M4 16h4M18 4v16l-4-4m4 4 4-4',
  code: 'M8 5H7q-2 0-2 2v3l-2 2 2 2v3q0 2 2 2h1M16 5h1q2 0 2 2v3l2 2-2 2v3q0 2-2 2h-1M12 12h.01',
  save: 'M5 3h11l4 4v14H4V3zm3 0v6h8V3M8 21v-8h8v8',
  time:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 6v6l4 2',
  full:'M9 4H4v5m11-5h5v5M9 20H4v-5m11 5h5v-5',
  fit:'M19 12a7 7 0 1 1-14 0 7 7 0 0 1 14 0M12 2v5m0 10v5M2 12h5m10 0h5',
  check:'m4 12 5 5L20 6',
}

export const icon = key => `<svg class="glyph" aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[key]}"/></svg>`
export const esc = text => String(text ?? '').replace(/[&<>"']/g, c => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
})[c])
export const num = n => n == null ? '—' : Number(n).toLocaleString('zh-CN', {maximumFractionDigits: 4})
export const pct = n => n == null ? '—' : num(Math.round(n * 10000) / 100) + '%'
export const dateTime = t => String(t).replace('T',' ').slice(0,16)
export const option = (value, text, chosen) => `<option value="${esc(value)}" ${value === chosen ? 'selected' : ''}>${esc(text)}</option>`
export const heading = (title, hint, controls = '') => `<div class="heading spread"><div><h1>${esc(title)}</h1><p>${esc(hint)}</p></div>${controls}</div>`
export const empty = (text, action = '', glyph = 'files') =>
  `<div class="empty">${icon(glyph)}<p>${esc(text)}</p>${action}</div>`
export const wait = (label = '正在载入…') => `<div class="wait" role="status">${esc(label)}</div>`
export const card = (title, body, extra = '') =>
  `<section class="card"><div class="spread"><h2>${esc(title)}</h2>${extra}</div>${body}</section>`
export const metrics = entries => `<div class="metrics">${entries.map(([label,value,glyph]) =>
  `<div class="card"><span>${icon(glyph)}${esc(label)}</span><b>${esc(value)}</b></div>`).join('')}</div>`

export async function request(path, {query, body, method, signal, raw} = {}) {
  const form = body instanceof FormData
  const response = await fetch('/api/' + path + (query ? '?' + new URLSearchParams(query) : ''), {
    method: method || (body ? 'POST' : 'GET'), signal,
    headers: body && !form ? {'Content-Type':'application/json'} : {},
    body: form ? body : JSON.stringify(body),
  })
  if (raw && response.ok) return response
  const data = await response.json().catch(() => null)
  if (!response.ok || !data || data.success === false) {
    throw Error(data?.error || `服务响应异常（${response.status}）`)
  }
  return data
}

let timer
export function toast(message) {
  clearTimeout(timer)
  const box = document.querySelector('#toast')
  box.hidden = false
  box.textContent = message
  timer = setTimeout(() => box.hidden = true, 4000)
}

export function showError(e) {
  if (e.name !== 'AbortError') toast(e.message)
}

export const modal = document.querySelector('#modal')
export function dialog(title, html, locked = false) {
  modal.innerHTML = `<div class="spread"><h2 id="dialog-name">${esc(title)}</h2>
    ${locked ? '' : `<button class="icon" aria-label="关闭">${icon('close')}</button>`}</div><div class="dialog-body">${html}</div>`
  if (!locked) modal.querySelector('button').onclick = () => modal.close()
  modal.oncancel = () => !locked
  modal.onclick = e => {
    if (e.target === modal && !locked) modal.close()
  }
  if (!modal.open) modal.showModal()
  return modal.querySelector('.dialog-body')
}

export function download(blob, name) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 60000)
}
