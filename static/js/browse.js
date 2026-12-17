import {esc, icon, num, pct, option, heading, card, empty, wait} from './common.js'

export function highlight(content, words) {
  const terms = [...new Set(words.filter(Boolean))].sort((a,b)=>b.length-a.length)
  if (!terms.length) return esc(content)
  const pattern = terms.map(t=>t.replace(/[.*+?^$()|[\]{}\\]/g,'\\$&')).join('|')
  return String(content).split(new RegExp('('+pattern+')','iu'))
    .map((part,i)=>i%2 ? '<mark>'+esc(part)+'</mark>' : esc(part)).join('')
}

export function messages(rows, word = '') {
  return rows.map(r => {
    const name = r.sender || '系统消息'
    const content = highlight(r.content,[word])
    return `<article class="message"><span class="avatar">${esc(Array.from(name)[0])}</span>
      <div><div class="row"><b>${esc(name)}</b><small>${esc(r.timestamp)}</small></div>
      <div class="copy">${content || '<small>非文本消息</small>'}</div></div></article>`
  }).join('')
}

export async function preview({root, chat, params, api}) {
  const path = 'preview/' + encodeURIComponent(chat.filename)
  const {dates, qqs} = await api(path + '/stats')
  root.innerHTML = heading('消息预览',`共 ${num(chat.message_count)} 条消息，可组合筛选日期、成员与关键词。`) + `
    <form class="card stack">
      <div class="filters">
        <label class="search">${icon('search')}<input name="keyword" aria-label="关键词" type="search" placeholder="搜索消息内容" value="${esc(params.word)}"></label>
        <select name="member" aria-label="成员">${option('','全部成员') + qqs.map(q => option(q.qq, q.sender+' · '+q.qq,params.member)).join('')}</select>
        <select name="date" aria-label="日期">${option('','全部日期') + dates.map(d => option(d,d,params.date)).join('')}</select>
      </div>
      <div class="spread">
        <div class="row"><label><input type="checkbox" name="system" checked>含系统消息</label>
        <label><input type="checkbox" name="recalled" checked>含撤回消息</label></div>
        <div class="row"><button type="reset">重置</button><button class="primary">筛选消息</button></div>
      </div>
    </form><section class="card" id="records" aria-live="polite"></section>`
  const form = root.querySelector('form')
  const out = root.querySelector('#records')
  const fields = form.elements
  let version = 0, query
  async function load(page) {
    const id = ++version
    out.innerHTML = wait()
    try {
      const data = await api(path,{query:{...query,page,page_size:40}})
      if (id !== version) return
      const {total, total_pages, records} = data
      const pager = total_pages <= 1 ? '' : `<div class="row pages">
        <button data-page="${page-1}" ${page === 1 ? 'disabled' : ''}>上一页</button>
        <label><input aria-label="页码" type="number" min="1" max="${total_pages}" value="${page}"> / ${num(total_pages)}</label>
        <button data-page="${page+1}" ${page === total_pages ? 'disabled' : ''}>下一页</button></div>`
      out.innerHTML = `<div class="spread"><h2>消息记录 <small>${num(total)} 条</small></h2>${pager}</div>` +
        (total ? messages(records,query.keyword) : empty('没有匹配的消息，请调整筛选条件。','','preview')) + pager
    } catch(e) {
      if (id === version) out.innerHTML = empty(e.message,`<button data-page="${page}">重试</button>`)
    }
  }
  function apply() {
    query = {keyword:fields.keyword.value.trim(),member:fields.member.value,date:fields.date.value,
      include_recalled:+fields.recalled.checked,include_system:+fields.system.checked}
    load(1)
  }
  form.onsubmit = e => { e.preventDefault(); apply() }
  form.onreset = e => {
    e.preventDefault()
    fields.keyword.value = fields.date.value = fields.member.value = ''
    fields.recalled.checked = fields.system.checked = true
    apply()
  }
  function jump(page) {
    load(page)
    out.scrollIntoView({block:'start'})
  }
  out.onclick = e => {
    const btn = e.target.closest('[data-page]')
    if (btn) jump(+btn.dataset.page)
  }
  out.onchange = e => { if (e.target.value && e.target.checkValidity()) jump(+e.target.value) }
  apply()
}

const labels = {
  participants:'参与成员',messageCountRaw:'原始记录',total_messages:'消息总数',daily_average:'活跃日均消息',
  system_messages:'系统消息',recalled_messages:'撤回消息',mention_messages:'提及消息',reply_messages:'回复消息',
  media_messages:'含媒体消息',total_nodes:'网络节点',total_edges:'网络连线',network_density:'网络密度',
  average_clustering:'平均聚类系数',image:'图片',emoji:'表情',audio:'语音',file:'文件',video:'视频',forward:'转发',link:'链接',
}

function comparison(rows) {
  return `<div class="scroll"><table><thead><tr><th>指标</th><th>文件 A</th><th>文件 B</th><th>差值 B − A</th><th>变化率</th></tr></thead>
    <tbody>${Object.entries(rows).map(([key,d]) => `<tr><td>${esc(labels[key] || key)}</td><td>${num(d.left)}</td><td>${num(d.right)}</td>
      <td class="${d.delta > 0 ? 'up' : d.delta < 0 ? 'down' : ''}">${d.delta > 0 ? '+' : ''}${num(d.delta)}</td>
      <td>${pct(d.deltaPct)}</td></tr>`).join('')}</tbody></table></div>`
}

export function compare({root,files,chat,api}) {
  root.innerHTML = heading('文件对比','以文件 A 为基准，查看文件 B 的消息与互动变化。')
  if (files.length < 2) {
    root.insertAdjacentHTML('beforeend',empty('需要至少两份聊天记录。','<button data-action="upload" class="primary">导入文件</button>'))
    return
  }
  const left = chat?.filename || files[0].name
  const opts = file => files.map(f => option(f.name,f.name,file)).join('')
  root.insertAdjacentHTML('beforeend',`<form class="card stack"><div class="pair">
    <label>文件 A<select name="left">${opts(left)}</select></label>
    <label>文件 B<select name="right">${opts(files.find(f=>f.name!==left)?.name)}</select></label></div>
    <div class="spread"><label><input name="network" type="checkbox"> 包含关系网络指标</label>
    <div class="row"><button type="button" id="swap">${icon('compare')}交换</button><button class="primary">开始对比</button></div></div>
    </form><div class="stack" id="diff"></div>`)
  const form = root.querySelector('form')
  const fields = form.elements
  const out = root.querySelector('#diff')
  let version = 0
  form.onchange = () => { version++; out.replaceChildren() }
  root.querySelector('#swap').onclick = () => {
    const value = fields.left.value
    fields.left.value = fields.right.value
    fields.right.value = value
    form.onchange()
  }
  form.onsubmit = async e => {
    e.preventDefault()
    const id = ++version
    const query = {left:fields.left.value,right:fields.right.value,include_network:+fields.network.checked}
    if (query.left === query.right) { out.innerHTML = empty('请选择两个不同的文件。'); return }
    out.innerHTML = wait('正在对比…')
    try {
      const {diff,warnings} = await api('compare',{query})
      if (id !== version) return
      out.innerHTML = card('消息与互动', comparison(diff.fields)) +
        (Object.keys(diff.media_breakdown).length ? card('媒体分类',comparison(diff.media_breakdown)) : '') +
        [...warnings.left, ...warnings.right].map(w=>`<p>${esc(w)}</p>`).join('')
    } catch(e) { if (id === version) out.innerHTML = empty(e.message) }
  }
}
