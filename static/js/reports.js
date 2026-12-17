import {esc, icon, num, dateTime, option, heading, empty, wait, dialog, modal, download, showError, toast} from './common.js'

export async function snapshots(api) {
  const {cache_list} = await api('analysis/cache/list')
  return cache_list
}

export async function reports({root,api,go,params,chat,signal}) {
  const [items,files,tasks,aiStatus] = await Promise.all([
    snapshots(api),api('files').catch(()=>({files:[]})),api('report-tasks'),api('ai/status'),
  ])
  root.innerHTML = heading('报告导出','创建可持续运行的年度回顾任务，完成后可随时返回、浏览或下载。',
    `<div class="row"><button id="preview" class="primary">年度模板预览</button><button id="reload">${icon('refresh')}刷新</button></div>`) +
    `<section class="card stack"><div class="spread"><div><h2>年度回顾任务</h2><p class="muted">页面切换不会中断生成。任务状态、事件和结果会保存在本地。</p></div><span class="tag">后台持续运行</span></div>
      <form id="annual-form" class="stack">
        <div class="pair"><label>聊天数据<select name="filename" required>${(files.files||[]).map(file=>option(file.name,file.display_name||file.name,chat?.filename||params.filename)).join('')}</select></label>
          <label>群聊名称<input name="group_name" maxlength="80" required value=""></label></div>
        <section class="panel stack"><div class="spread"><div><h3>AI 报告模块</h3><p class="muted">用 ToolCall 输出标准字段，流式事件会保存到任务记录。</p></div><label class="row"><input type="checkbox" name="with_ai" ${aiStatus.available?'checked':''}>启用 AI</label></div>
          <div class="chips"><label><input type="checkbox" name="interactions" checked>互动榜</label><label><input type="checkbox" name="circles" checked>小圈子</label><label><input type="checkbox" name="events" checked>年度大事记</label><label><input type="checkbox" name="trends" checked>热词兴衰</label></div>
          <details><summary>模型用量设置</summary><div class="pair"><label>输出上限<input type="number" name="max_tokens" min="1" value="${esc(aiStatus.defaults.max_tokens)}" required></label><label>聊天样本预算<input type="number" name="context_budget" min="1" value="${esc(aiStatus.defaults.context_budget)}" required></label></div></details>
          <label class="row" id="consent-row"><input type="checkbox" name="consent">我同意将所选群聊统计和抽样消息发送至当前配置的模型服务。</label>
        </section>
        <details class="panel"><summary>性格画像成员（可搜索指定或排除，留空由 AI 挑选）</summary>
          <div class="pair"><label>搜索成员<input type="search" id="member-search" placeholder="输入昵称或账号"></label><label>操作<select id="member-mode"><option value="include">指定画像成员</option><option value="exclude">排除画像成员</option></select></label></div>
          <div id="member-hits" class="chips"></div><div class="mini-title">已指定</div><div id="member-included" class="chips"></div><div class="mini-title">已排除</div><div id="member-excluded" class="chips"></div>
        </details>
        <div class="row"><button class="primary" id="create-task">${icon('ai')}创建年度回顾</button><span class="muted">不启用 AI 时生成本地统计版。</span></div>
      </form>
      <div class="two"><section><h3>任务列表 <small id="task-count">${tasks.tasks.length}</small></h3><div id="annual-task-list" class="stack"></div></section><section id="annual-task-detail" class="panel"><p class="muted">选择任务后查看持久化进度和结果。</p></section></div>
    </section><div id="legacy-reports"></div>`
  root.querySelector('#reload').onclick = () => go('reports')
  root.querySelector('#preview').onclick = () => window.open('/report-preview','_blank','noopener')

  const form = root.querySelector('#annual-form'), filename = form.elements.filename
  const groupName = form.elements.group_name, taskList = root.querySelector('#annual-task-list')
  const taskDetail = root.querySelector('#annual-task-detail'), createButton = root.querySelector('#create-task')
  const memberSearch = root.querySelector('#member-search'), memberHits = root.querySelector('#member-hits')
  const includedBox = root.querySelector('#member-included'), excludedBox = root.querySelector('#member-excluded')
  const included = new Map(), excluded = new Map()
  let members = [], currentTask = null, cursor = 0, timer = null
  const fmtStatus = {queued:'排队中',running:'生成中',complete:'已完成',failed:'失败',interrupted:'中断'}
  function setSuggestedName() {
    const file = filename.value || ''
    const title = chat?.filename===file && chat?.title && chat.title!==file ? chat.title : file.replace(/\.[^.]+$/,'')
    groupName.value = file.includes('698079347') ? '冰冰小屋' : title
  }
  setSuggestedName()
  async function loadMembers() {
    members = []
    memberHits.textContent = '正在读取成员…'
    included.clear(); excluded.clear(); renderSelections()
    if (!filename.value) { memberHits.textContent = '请先选择聊天文件'; return }
    try {
      members = (await api('report-tasks/members',{query:{filename:filename.value}})).users || []
      renderMemberHits()
    } catch(error) { memberHits.textContent = error.message }
  }
  function renderMemberHits() {
    const term = memberSearch.value.trim().toLocaleLowerCase()
    const matches = members.filter(user=>!term || `${user.name} ${user.id}`.toLocaleLowerCase().includes(term)).slice(0,24)
    if (!matches.length) { memberHits.textContent = '没有匹配的成员'; return }
    memberHits.innerHTML = matches.map(user=>`<button type="button" class="chip" data-member="${esc(user.id)}">${esc(user.name)}</button>`).join('')
    memberHits.querySelectorAll('[data-member]').forEach(button=>button.onclick=()=>{
      const user=members.find(item=>item.id===button.dataset.member), target=form.querySelector('#member-mode').value
      const map=target==='include'?included:excluded, other=target==='include'?excluded:included
      other.delete(user.id); if(map.has(user.id))map.delete(user.id);else map.set(user.id,user.name)
      renderSelections();renderMemberHits()
    })
  }
  function renderSelections() {
    const render=(map,box)=>{box.innerHTML=[...map].map(([id,name])=>`<button type="button" class="chip" data-remove="${esc(id)}">${esc(name)} ×</button>`).join('')||'<span class="muted">无</span>';box.querySelectorAll('[data-remove]').forEach(button=>button.onclick=()=>{map.delete(button.dataset.remove);renderSelections();renderMemberHits()})}
    render(included,includedBox);render(excluded,excludedBox)
  }
  filename.onchange=()=>{setSuggestedName();loadMembers()}
  memberSearch.oninput=renderMemberHits
  loadMembers()
  const aiBox=form.elements.with_ai, consentRow=root.querySelector('#consent-row')
  function updateConsent(){consentRow.hidden=!aiBox.checked;createButton.disabled=aiBox.checked&&(!aiStatus.available||!form.elements.consent.checked)}
  aiBox.onchange=updateConsent;form.elements.consent.onchange=updateConsent;updateConsent()
  form.onsubmit=async event=>{
    event.preventDefault()
    if(aiBox.checked&&!form.elements.consent.checked){toast('请先确认 AI 数据发送授权。');return}
    createButton.disabled=true
    const body={filename:filename.value,group_name:groupName.value,with_ai:aiBox.checked,
      max_tokens:+form.elements.max_tokens.value,context_budget:+form.elements.context_budget.value,
      modules:Object.fromEntries(['interactions','circles','events','trends'].map(key=>[key,form.elements[key].checked])),
      portrait_include:[...included.keys()],portrait_exclude:[...excluded.keys()]}
    try{
      const result=await api('report-tasks',{method:'POST',body})
      const id=result.task_id
      await refreshTaskList(id)
      await openTask(id)
      toast('年度回顾已加入后台任务')
    }catch(error){showError(error)}finally{updateConsent()}
  }

  function renderTaskList(selected='') {
    root.querySelector('#task-count').textContent=tasks.tasks.length
    taskList.innerHTML=tasks.tasks.length?tasks.tasks.map(task=>`<button type="button" class="card row" data-task="${esc(task.id)}" aria-pressed="${task.id===selected}">
      <span class="tag">${fmtStatus[task.status]||task.status}</span><strong>${esc(task.group_name)}</strong><small>${esc(task.filename)}</small><span class="muted">${task.progress}%</span></button>`).join(''):'<p class="muted">还没有年度回顾任务。</p>'
    taskList.querySelectorAll('[data-task]').forEach(button=>button.onclick=()=>openTask(button.dataset.task))
  }
  async function refreshTaskList(selected='') { tasks.tasks= (await api('report-tasks')).tasks||[];renderTaskList(selected) }
  function eventMarkup(event, taskStatus) {
    const d=event.data||{}
    const terminal=['complete','failed','interrupted'].includes(taskStatus)
    if(event.type==='thinking'){
      const state=terminal&&d.state==='running'?(taskStatus==='complete'?'done':'stopped'):d.state
      const text=state==='done'&&d.state==='running'?'此阶段已完成。':state==='stopped'?'任务已结束。':d.text||''
      return `<details class="notice" ${state==='running'?'open':''}><summary>${state==='done'?'✓':state==='stopped'?'⚠':'◌'} ${esc(d.title||'分析进度')}</summary><p>${esc(text)}</p></details>`
    }
    if(event.type==='tool_call'){
      const status=terminal&&d.status==='running'?(taskStatus==='complete'?'done':'stopped'):d.status
      const label=status==='done'?'完成':status==='stopped'?'已结束':'生成中'
      const text=status==='done'&&d.status==='running'?'结构化字段已完整返回并保存。':d.message||''
      return `<details class="notice" ${status==='running'?'open':''}><summary>🧩 ToolCall · ${esc(d.title||d.name||'结构化报告')} · ${label}</summary><p>${esc(text)}</p></details>`
    }
    if(event.type==='tool_progress')return `<div class="notice tool-progress">${esc(terminal&&taskStatus==='complete'?'标准字段已接收':d.message||'接收结构化字段')} · ${esc(d.received_chars||0)} 字符</div>`
    if(event.type==='status')return `<div class="notice">${esc(d.message||fmtStatus[d.status]||d.status||'任务状态更新')}</div>`
    if(event.type==='result')return `<div class="notice">✓ ${esc(d.message||'报告已完成')}</div>`
    return ''
  }
  async function openTask(id) {
    clearTimeout(timer);currentTask=id;cursor=0
    taskDetail.innerHTML='<p class="muted">正在恢复任务状态…</p>'
    let eventsBox
    async function poll(initial=false){
      if(signal?.aborted||currentTask!==id)return
      try{
        const task=await api(`report-tasks/${encodeURIComponent(id)}`,{query:{after:cursor}})
        if(initial){taskDetail.innerHTML=`<div class="spread"><div><h3>${esc(task.group_name)} · 年度回顾</h3><p class="muted">${esc(task.filename)} · ${fmtStatus[task.status]||task.status}</p></div><strong>${task.progress}%</strong></div>
          <progress max="100" value="${task.progress}" style="width:100%"></progress><div id="task-events" class="stack" aria-live="polite"></div><div id="task-output"></div>`;eventsBox=taskDetail.querySelector('#task-events')}
        const prog=taskDetail.querySelector('progress');if(prog)prog.value=task.progress
        const pct=taskDetail.querySelector('.spread strong');if(pct)pct.textContent=`${task.progress}% · ${fmtStatus[task.status]||task.status}`
        let fresh=task.events||[]
        const terminal=['complete','failed','interrupted'].includes(task.status)
        if(!initial&&terminal&&cursor>0){const history=await api(`report-tasks/${encodeURIComponent(id)}`,{query:{after:0}});fresh=history.events||[];eventsBox.replaceChildren();cursor=0}
        const hasCompletedToolCall=terminal&&fresh.some(event=>event.type==='tool_call'&&event.data?.status==='done')
        for(const event of fresh){cursor=Math.max(cursor,event.seq);if(hasCompletedToolCall&&event.type==='tool_call'&&event.data?.status==='running')continue;const html=eventMarkup(event,task.status);if(!html)continue
          if(event.type==='tool_progress'){let prior=eventsBox.querySelector('.tool-progress');if(prior){prior.outerHTML=html;continue}}
          eventsBox.insertAdjacentHTML('beforeend',html)
        }
        const out=taskDetail.querySelector('#task-output')
        if(task.status==='complete'&&task.report){
          out.innerHTML=`<div class="row"><a class="button primary" target="_blank" rel="noopener" href="/api/report-tasks/${encodeURIComponent(id)}/preview">浏览年度回顾</a><button id="download-report">${icon('download')}下载正式 HTML</button></div>
            ${task.report.ai_fields?`<details class="card"><summary>查看 ToolCall 标准 JSON 字段</summary><pre class="copy" style="white-space:pre-wrap;overflow:auto;max-height:420px">${esc(JSON.stringify(task.report.ai_fields,null,2))}</pre></details>`:'<p class="muted">这是纯本地统计版，无 AI 模块。</p>'}`
          out.querySelector('#download-report')?.addEventListener('click',async()=>{try{const response=await api(`report-tasks/${encodeURIComponent(id)}/export`,{raw:true});download(await response.blob(),`${task.group_name}_年度回顾.html`)}catch(e){showError(e)}})
        }else if(task.status==='failed'||task.status==='interrupted')out.insertAdjacentHTML('beforeend',`<p class="error">${esc(task.error||'任务未完成')}</p>`)
        if(!['complete','failed','interrupted'].includes(task.status))timer=setTimeout(()=>poll(false),1200)
        await refreshTaskList(id)
      }catch(error){if(!signal?.aborted)taskDetail.insertAdjacentHTML('beforeend',`<p class="error">${esc(error.message)}</p>`)}
    }
    await poll(true)
  }
  renderTaskList(params.task_id||'')
  signal?.addEventListener('abort',()=>clearTimeout(timer),{once:true})

  const legacy = root.querySelector('#legacy-reports')
  if (!items.length) {
    legacy.innerHTML=`<div class="card">${empty('还没有保存的群体分析缓存。年度回顾任务可直接使用聊天文件。','<a href="#group">前往群体概览 →</a>','reports')}</div>`
    if(params.task_id)await openTask(params.task_id)
    else if(tasks.tasks.length)await openTask(tasks.tasks[0].id)
    return
  }
  const types = {group:'群体',network:'网络',personal:'个人'}
  legacy.insertAdjacentHTML('beforeend',`<section class="card"><h2>已保存的分析 <small>${items.length}</small></h2>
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
      out.innerHTML = `<div class="spread"><div><h2>已保存的分析数据</h2>
        <p>${esc(item.display_name)}</p></div><div class="row">
        <button id="json">${icon('download')}分析数据</button><button id="summary">${icon('ai')}AI总结</button></div></div>`
      out.querySelector('#summary').onclick = () => go('ai',{cache_id:item.id})
      out.querySelector('#json').onclick = () => download(new Blob([JSON.stringify(detail.data,null,2)],{type:'application/json'}),'分析数据.json')
      out.insertAdjacentHTML('beforeend','<p class="muted">完整年度回顾统一由上方的年度回顾任务生成、浏览和导出。此处保留历史分析数据下载与 AI总结入口。</p>')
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
  if(params.task_id)await openTask(params.task_id)
  else if(tasks.tasks.length)await openTask(tasks.tasks[0].id)
}
