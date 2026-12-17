import {esc, icon, num, dateTime, option, heading, empty, showError, toast} from './common.js'
import {snapshots} from './reports.js'

// 流式响应的网络分块和事件边界并不对齐，保留末尾不完整的一行。
async function stream(response,output) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let pending = ''
  try {
    while (true) {
      const {done,value} = await reader.read()
      pending += value || ''
      const lines = pending.split(/\r?\n/)
      pending = done ? '' : lines.pop()
      for (const line of lines) {
        if (!line.startsWith('data:')) continue
        const item = JSON.parse(line.slice(5))
        if (item.type === 'content') output.append(item.content)
        if (item.type === 'error') throw Error(item.message)
        if (item.type === 'done') return
      }
      if (done) throw Error('连接中断，已保留收到的内容。')
    }
  } finally { reader.releaseLock() }
}

const settings = [
  ['max_tokens','输出上限',1,null,1],['context_budget','样本预算',1,null,1],
]

export async function ai({root,chat,params,api,signal}) {
  const [status,items] = await Promise.all([api('ai/status'),snapshots(api)])
  const {defaults,available,model} = status
  root.innerHTML = heading('AI总结','使用当前文件或已保存的分析生成总结。') +
    `<div class="notice">${available ? '已配置模型 · '+esc(model) : '尚未配置模型服务。在 .env 中设置 OPENAI_API_KEY 并重启服务后可用。本地分析和年度回顾任务不受影响。'}<br>推理强度 ${esc(defaults.reasoning_effort)} · 模型上下文窗口 ${num(defaults.model_context_window)} tokens
      <div class="row"><button type="button" id="verify" ${available ? '' : 'disabled'}>验证 API 连通性</button><span id="verification" role="status"></span></div>
    </div>`
  const verifyButton = root.querySelector('#verify')
  const verification = root.querySelector('#verification')
  verifyButton.onclick = async () => {
    verifyButton.disabled = true
    verification.textContent = '正在验证…'
    try {
      const form = root.querySelector('form')
      const result = await api('ai/verify',{body:{
        max_tokens:+form?.elements.max_tokens.value || defaults.max_tokens,
        context_budget:+form?.elements.context_budget.value || defaults.context_budget,
      }})
      verification.textContent = result.ok
        ? `API 已联通，模型返回 OK · ${num(result.elapsed_ms)} ms`
        : `API 已联通，但模型未按要求返回 OK：${result.reply || '空回复'}`
    } catch (error) {
      verification.textContent = error.message
    } finally {
      verifyButton.disabled = !available
    }
  }
  if (!chat && !items.length) {
    root.insertAdjacentHTML('beforeend',empty('请先打开一份聊天文件或保存分析。','<button data-action="switch">选择聊天文件</button>'))
    return
  }
  const choices = items.map(item=>option(item.id, item.display_name+' · '+dateTime(item.created_at),params.cache_id)).join('')
  root.insertAdjacentHTML('beforeend',`<form class="card stack">
    <fieldset class="stack"><label>数据来源<select name="source">
      ${chat ? option('group','实时分析 · 群体与网络 · '+chat.filename)+option('personal','实时分析 · 个人 · '+chat.filename) : ''}${choices}
    </select></label><div id="additional"></div>
    <details><summary>模型参数</summary><div class="pair">${settings.map(([k,label,min,max,step])=>
      `<label>${label}<input type="number" name="${k}" min="${min}" ${max ? 'max="'+max+'"' : ''} step="${step}" value="${esc(defaults[k])}" required></label>`).join('')}</div></details>
    <div class="row"><button id="estimate" type="button">估算原文件用量</button><small id="budget"></small></div>
    <label><input name="consent" type="checkbox" required> 我同意将所选分析数据和聊天样本发送给已配置的模型服务。</label></fieldset>
    <div class="row"><button class="primary" id="start" disabled>${icon('ai')}开始生成</button>
    <button type="button" id="stop" hidden>停止生成</button><span role="status" id="status"></span></div>
  </form><div class="card" id="output" hidden><div class="spread"><h2>总结结果</h2><button id="copy">复制</button></div>
    <div class="copy"></div></div>`)
  const form = root.querySelector('form'), f = form.elements
  const extra = root.querySelector('#additional'), budget = root.querySelector('#budget')
  const start = root.querySelector('#start'), stop = root.querySelector('#stop')
  const result = root.querySelector('#output'), output = result.querySelector('.copy')
  const state = root.querySelector('#status')
  const selected = () => items.find(item=>item.id === f.source.value)
  let active, ready, users
  const update = () => { start.disabled = !available || !ready || !f.consent.checked || !!active }
  f.consent.onchange = update
  function resetSelection() {
    f.consent.checked = false
    state.textContent = ''
    result.hidden = true
    output.replaceChildren()
    update()
  }
  extra.onchange = resetSelection
  f.source.onchange = async () => {
    ready = false
    resetSelection()
    extra.replaceChildren()
    budget.textContent = ''
    const item = selected()
    if (item?.type === 'group') {
      const related = items.filter(i=>i.type==='network' && i.filename===item.filename)
      if (related.length) extra.innerHTML = `<label>合并同文件的关系网络<select name="related">${option('','仅使用群体分析')+
        related.map(i=>option(i.id,i.display_name+' · '+dateTime(i.created_at))).join('')}</select></label>`
    } else if (f.source.value === 'personal') {
      try {
        users ??= (await api('personal/list/'+encodeURIComponent(chat.filename))).users
        if (f.source.value !== 'personal') return
        if (!users.length) { extra.textContent = '没有可分析的成员'; return }
        extra.innerHTML = `<label>成员<select name="member">${users.map(u=>option(u.id,u.name+' · '+(u.qq || u.id))).join('')}</select></label>`
      } catch(e) { showError(e); return }
    }
    ready = true
    update()
  }
  f.source.onchange()
  const estimate = root.querySelector('#estimate')
  estimate.onclick = async () => {
    const filename = selected()?.filename || chat.filename
    const max_tokens = +f.context_budget.value
    estimate.disabled = true
    try {
      const data = await api('ai/token-estimate',{body:{filename,max_tokens}})
      if (filename === (selected()?.filename || chat?.filename) && max_tokens === +f.context_budget.value)
        budget.textContent = `全文约 ${num(data.estimate.total_tokens)} tokens · ${data.pruning_strategy.strategy}`
    } catch(e) { showError(e) }
    finally { estimate.disabled = false }
  }
  f.context_budget.oninput = () => budget.textContent = ''
  form.onsubmit = async e => {
    e.preventDefault()
    if (start.disabled) return
    const item = selected()
    const body = item ? (f.related?.value ? {group_cache_id:item.id,network_cache_id:f.related.value} : {cache_id:item.id}) :
      {type:f.source.value,filename:chat.filename,qq:f.member?.value}
    settings.forEach(([key])=>body[key] = +f[key].value)
    active = new AbortController()
    result.hidden = stop.hidden = false
    form.querySelector('fieldset').disabled = true
    state.textContent = '正在生成…'
    output.replaceChildren()
    update()
    try {
      const response = await api('ai/summary/stream',{body,raw:true,signal:AbortSignal.any([active.signal,signal])})
      await stream(response,output)
      state.textContent = '生成完成'
    } catch(error) { state.textContent = error.name === 'AbortError' ? '已停止生成' : error.message }
    finally {
      active = null
      stop.hidden = true
      form.querySelector('fieldset').disabled = false
      f.consent.checked = false
      update()
    }
  }
  stop.onclick = () => active?.abort()
  root.querySelector('#copy').onclick = async () => {
    try { await navigator.clipboard.writeText(output.textContent); toast('已复制总结') }
    catch { toast('请选中总结内容手动复制。') }
  }
}
