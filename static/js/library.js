import {icon, esc, num, dateTime, heading, empty, dialog, modal, request, wait} from './common.js'

function size(bytes) {
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1048576) return num(Math.ceil(bytes / 1024)) + ' KB'
  return num(+(bytes / 1048576).toFixed(2)) + ' MB'
}

const fileIcon = ext => `<span class="file-icon ${ext === '.txt' ? 'text' : ''}">${icon(ext === '.txt' ? 'reports' : 'code')}</span>`
const search = `<label class="search">${icon('search')}<input type="search" placeholder="搜索文件名" aria-label="搜索文件名"></label>`

export function library({root, files, chat, maxSize, select, refresh}) {
  root.innerHTML = heading('文件库', '管理本地聊天记录，选择文件开始分析。',
    `<button id="refresh">${icon('refresh')}重新扫描</button>`) + `
    <section class="hero">
      <img src="/static/img/library.svg" alt="">
      <div><h2>导入聊天记录</h2><p>拖放文件到此页面，或从电脑中选择文件</p>
      <div class="row"><button class="primary" data-action="upload">${icon('upload')}选择文件</button>
      <span>JSON / TXT <i></i> 单个文件最大 ${num(maxSize)} MB</span></div></div>
    </section>
    <section class="card library">
      <div class="toolbar spread">
        <h2>本地文件 <small id="count"></small></h2>
        <div class="row">${search}<div class="segmented" role="group" aria-label="文件类型">
          <button data-ext="" aria-pressed="true">全部</button><button data-ext=".json" aria-pressed="false">JSON</button><button data-ext=".txt" aria-pressed="false">TXT</button>
        </div>
        <label class="sort">${icon('sort')}<select id="sort" aria-label="排序">
          <option value="modified">最近修改</option><option value="name">文件名称</option><option value="size">文件大小</option>
        </select></label></div>
      </div>
      <div class="file-row column-labels"><span>文件名称</span><span>格式</span><span>大小</span><span>修改时间</span><span>操作</span></div>
      <div id="rows"></div>
    </section>`
  const input = root.querySelector('input')
  const sort = root.querySelector('#sort')
  const rows = root.querySelector('#rows')
  function render() {
    const ext = root.querySelector('[aria-pressed=true]').dataset.ext
    const visible = files.filter(f => (!ext || f.ext === ext) && f.name.toLowerCase().includes(input.value.trim().toLowerCase()))
    if (sort.value === 'size') visible.sort((a,b) => b.size - a.size)
    if (sort.value === 'name') visible.sort((a,b) => a.name.localeCompare(b.name, 'zh-CN', {numeric:true}))
    root.querySelector('#count').textContent = visible.length
    rows.innerHTML = visible.map(f => `<div class="file-row">
      <div class="filename">${fileIcon(f.ext)}<strong title="${esc(f.name)}">${esc(f.name)}</strong>
      ${f.name === chat?.filename ? '<small>当前</small>' : ''}</div>
      <span><span class="tag">${esc(f.ext.slice(1).toUpperCase())}</span></span><span>${size(f.size)}</span>
      <span>${esc(dateTime(f.modified))}</span><button class="link" data-open="${esc(f.name)}">打开分析 ${icon('arrow')}</button></div>`).join('') ||
      empty(files.length ? '没有匹配的文件，请调整搜索词或格式' : '文件库还是空的，请先导入聊天记录。')
  }
  input.oninput = sort.onchange = render
  root.querySelectorAll('[data-ext]').forEach(button => button.onclick = () => {
    root.querySelector('[aria-pressed=true]').setAttribute('aria-pressed', false)
    button.setAttribute('aria-pressed', true)
    render()
  })
  rows.onclick = e => {
    if (!e.target.closest('button') && !window.getSelection().isCollapsed) return
    const button = e.target.closest('.file-row')?.querySelector('[data-open]')
    if (button) select(button.dataset.open)
  }
  root.querySelector('#refresh').onclick = refresh
  render()
}

export function switcher(files, chat, select) {
  const body = dialog('选择聊天文件', `${search}<div class="choices"></div>
    <button class="primary" data-action="upload">${icon('upload')}导入新文件</button>`)
  const input = body.querySelector('input')
  const choices = body.querySelector('.choices')
  input.oninput = () => {
    choices.innerHTML = files.filter(f => f.name.toLowerCase().includes(input.value.trim().toLowerCase()))
      .map(f => `<button data-file="${esc(f.name)}">${fileIcon(f.ext)}<strong>${esc(f.name)}</strong>
        ${f.name === chat?.filename ? icon('check') : size(f.size)}</button>`).join('') || empty('没有匹配的文件')
  }
  choices.onclick = e => {
    const button = e.target.closest('[data-file]')
    if (button) select(button.dataset.file)
  }
  input.oninput()
  input.focus()
}

export async function importFiles(files, limit, refresh, select) {
  const result = []
  const body = dialog('正在导入', '', true)
  for (const file of files) {
    body.innerHTML = wait(`${result.length+1} / ${files.length}　正在校验 ${file.name}`) +
      `<progress max="${files.length}" value="${result.length}"></progress>`
    try {
      if (!/\.(json|txt)$/i.test(file.name)) throw Error('只支持 JSON 或 TXT 文件')
      if (file.size > limit * 1048576) throw Error(`超过单个文件 ${limit} MB 的限制`)
      const data = new FormData()
      data.set('file',file)
      await request('files/import',{body:data})
      result.push({name:file.name})
    } catch (e) {
      result.push({name:file.name, error:e.message})
    }
  }
  await refresh()
  const successful = result.filter(r => !r.error)
  const panel = dialog(`已导入 ${successful.length} / ${files.length} 个文件`, result.map(r =>
    `<div class="spread result"><div><strong>${esc(r.name)}</strong>${r.error ? `<p class="error">${esc(r.error)}</p>` : ''}</div>
      ${r.error ? '' : `<button class="link" data-file="${esc(r.name)}">打开分析 ${icon('arrow')}</button>`}</div>`).join('') +
    '<button class="primary" id="finish">完成</button>')
  panel.onclick = e => {
    const button = e.target.closest('[data-file]')
    if (button) select(button.dataset.file)
    if (e.target.id === 'finish') modal.close()
  }
}
