import {esc, icon, num, dateTime, heading, empty, wait, dialog, modal, download, showError, toast} from './common.js'

export async function snapshots(api) {
  const {cache_list} = await api('analysis/cache/list')
  return cache_list
}

export async function reports({root,api,go,params}) {
  const items = await snapshots(api)
  root.innerHTML = heading('报告导出','管理本地保存的分析，生成可离线查看的群体报告。',
    `<button id="reload">${icon('refresh')}刷新</button>`)
  root.querySelector('#reload').onclick = () => go('reports')
  if (!items.length) {
    root.insertAdjacentHTML('beforeend', `<div class="card">${empty('还没有保存的分析。在概览、画像或关系网络中点击「保存分析」即可。',
      '<a href="#group">前往群体概览 →</a>','reports')}</div>`)
    return
  }
  const types = {group:'群体',network:'网络',personal:'个人'}
  root.insertAdjacentHTML('beforeend',`<section class="card"><h2>已保存的分析 <small>${items.length}</small></h2>
    <div id="cache-list">${items.map(item=>`<div class="row snapshot">
      <button data-id="${esc(item.id)}"><span class="tag">${types[item.type]}</span>
      <strong>${esc(item.filename)} ${esc(item.nickname)}</strong><small>${esc(dateTime(item.created_at))}</small></button>
      <button class="link error" data-delete="${esc(item.id)}">删除</button></div>`).join('')}</div>
    </section><section class="card" id="export-box"></section>`)
  const list = root.querySelector('#cache-list'), out = root.querySelector('#export-box')
  let version = 0
  async function choose(item) {
    const current = ++version
    list.querySelectorAll('[data-id]').forEach(b => b.setAttribute('aria-pressed', b.dataset.id === item.id))
    out.innerHTML = wait()
    try {
      const detail = await api('analysis/load/'+item.id)
      if (current !== version) return
      out.innerHTML = `<div class="spread"><div><h2>${item.type==='group' ? '群体年度报告' : types[item.type]+'分析'}</h2>
        <p>${esc(item.display_name)}</p></div><div class="row">
        <button id="json">${icon('download')}分析数据</button><button id="summary">${icon('ai')}智能总结</button></div></div>`
      out.querySelector('#summary').onclick = () => go('ai',{cache_id:item.id})
      out.querySelector('#json').onclick = () => download(new Blob([JSON.stringify(detail.data,null,2)],{type:'application/json'}),'分析数据.json')
      if (item.type === 'group') configureReport(out,api,item,detail.data.group_stats || detail.data)
      else out.insertAdjacentHTML('beforeend','<p>要生成 HTML 报告，请选择一份群体分析。</p>')
    } catch(e) {
      if (current === version) out.innerHTML = empty(e.message)
    }
  }
  list.onclick = e => {
    const button = e.target.closest('button')
    if (!button) return
    const item = items.find(i=>i.id===(button.dataset.id || button.dataset.delete))
    if (button.dataset.id) { choose(item); return }
    const box = dialog('删除保存的分析？',`<p>${esc(item.display_name)}<br>此操作无法撤销，原聊天文件将保留。</p>
      <div class="row"><button>取消</button><button class="error">确认删除</button></div>`)
    box.querySelector('button').onclick = () => modal.close()
    box.querySelector('.error').onclick = async () => {
      try {
        await api('analysis/delete/'+item.id,{method:'DELETE'})
        go('reports')
      } catch(error) { modal.close(); showError(error) }
    }
  }
  await choose(items.find(i=>i.id===params.cache_id) || items.find(i=>i.type==='group') || items[0])
}

function configureReport(out,api,item,data) {
  const words = [...new Set((data.hot_words || []).map(w=>w.word.trim()).filter(Boolean))]
  const selected = new Set(words.slice(0,8))
  out.insertAdjacentHTML('beforeend',`<p>请选择 8 个热词。生成时将读取原聊天文件，报告包含昵称和聊天例句，请谨慎分享。</p>
    <div class="chips">${words.map(w=>`<button data-word="${esc(w)}">${esc(w)}</button>`).join('')}</div>
    <div class="spread"><div class="row"><strong id="selected"></strong><button class="link" id="clear">清空</button>
    <button class="link" id="auto">选择前八</button></div><button class="primary" id="export">${icon('download')}下载 HTML</button></div>`)
  const button = out.querySelector('#export')
  const chips = out.querySelectorAll('[data-word]')
  function update() {
    chips.forEach(b=>b.setAttribute('aria-pressed',selected.has(b.dataset.word)))
    out.querySelector('#selected').textContent = words.length < 8 ? '可用热词不足 8 个' : `已选 ${selected.size} / 8`
    button.disabled = selected.size !== 8
  }
  out.querySelector('#clear').onclick = () => { selected.clear(); update() }
  out.querySelector('#auto').onclick = () => { selected.clear(); words.slice(0,8).forEach(w=>selected.add(w)); update() }
  chips.forEach(b => b.onclick = () => {
    const w = b.dataset.word
    if (selected.has(w)) selected.delete(w)
    else if (selected.size < 8) selected.add(w)
    else toast('已选满 8 个，请先取消一个热词。')
    update()
  })
  update()
  button.onclick = async () => {
    out.inert = true
    try {
      const response = await api('export/html',{body:{template:'group_year_summary',cache_id:item.id,words:[...selected]},raw:true})
      download(await response.blob(),'群体年度报告.html')
    } catch(e) { showError(e) }
    finally { out.inert = false }
  }
}
