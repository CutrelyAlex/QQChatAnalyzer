import {esc, icon, num, dateTime, option, heading, empty, wait, dialog, modal, download, showError, toast} from './common.js'

const SAMPLE_BUDGET_CAP = 920_000
const MIN_OUTPUT_TOKENS = 65_536

export async function snapshots(api) {
  const {cache_list} = await api('analysis/cache/list')
  return cache_list
}

export async function reports({root,api,go,params,chat,signal}) {
  const [items,filesResult,taskResult,aiStatus] = await Promise.all([
    snapshots(api),api('files').catch(()=>({files:[]})),api('report-tasks'),api('ai/status'),
  ])
  const files=filesResult.files||[], tasks={tasks:taskResult.tasks||[]}
  const defaults=aiStatus.defaults||{}
  const modelWindow=Number(defaults.model_context_window)||1_000_000
  const promptReserve=Number(defaults.prompt_reserve_tokens)||5_000
  const configuredOutput=Math.max(MIN_OUTPUT_TOKENS,Number(defaults.max_tokens)||MIN_OUTPUT_TOKENS)
  const statusText={queued:'排队中',running:'生成中',complete:'已完成',failed:'失败',interrupted:'已中断'}

  root.innerHTML = heading('AI总结','管理年度回顾任务，创建后可持续查看进度、浏览报告或导出 HTML。',
    `<div class="row"><button id="preview">${icon('preview')}模板预览</button><button id="reload">${icon('refresh')}刷新</button></div>`) +
    `<section id="task-home" class="card stack">
      <div class="spread annual-task-heading"><div><h2>回顾任务 <small id="task-count">${tasks.tasks.length}</small></h2><p>任务在后台持续运行，页面切换不会中断。</p></div><button id="create-task" class="primary">${icon('ai')}创建新任务</button></div>
      <div id="annual-task-list" class="stack annual-task-list"></div>
      <details id="legacy-section" class="legacy-section"><summary>已保存的分析数据（${items.length}）</summary><div id="legacy-reports"></div></details>
    </section>
    <section id="annual-wizard" class="card stack annual-wizard" hidden>
      <div class="spread wizard-heading"><div><h2>创建年度回顾</h2><p>按步骤选择数据、设置报告内容并开始生成。</p></div><button id="cancel-wizard">返回任务列表</button></div>
      <div class="wizard-steps" aria-label="创建步骤">
        <span data-step-mark="1" aria-current="step"><b>1</b> 聊天数据</span><i></i>
        <span data-step-mark="2"><b>2</b> AI 配置</span><i></i>
        <span data-step-mark="3"><b>3</b> 成员画像</span>
      </div>
      <section class="wizard-panel stack" data-wizard-step="1">
        <div><h3>选择聊天数据</h3><p class="muted">选择要整理的聊天记录，并填写报告中展示的群聊名称。</p></div>
        <label>聊天数据<select id="report-filename" required>${files.map(file=>option(file.name,file.display_name||file.name,chat?.filename||params.filename)).join('')||'<option value="">没有可用聊天文件</option>'}</select></label>
        <label>群聊名称<input id="report-group-name" type="text" maxlength="80" placeholder="例如：冰冰小屋" required></label>
        <div class="wizard-actions"><span></span><button id="step-one-next" class="primary">下一步 ${icon('right')}</button></div>
      </section>
      <section class="wizard-panel stack" data-wizard-step="2" hidden>
        <div><h3>配置报告内容</h3><p class="muted">AI 会根据统计结果与抽样聊天记录填写结构化报告字段。</p></div>
        <button type="button" id="ai-toggle" class="ai-toggle" aria-pressed="${aiStatus.available?'true':'false'}" ${aiStatus.available?'':'disabled'}>
          <span class="ai-toggle-icon">${icon('ai')}</span><span class="ai-toggle-copy"><strong>${aiStatus.available?'AI 已开启':'AI 暂不可用'}</strong><small>${aiStatus.available?'生成群聊档案、奖项与成员画像':'请先在服务配置中设置模型 API Key'}</small></span><span class="ai-toggle-state">${aiStatus.available?'点击关闭':'未配置'}</span>
        </button>
        <div id="ai-options" class="stack">
          <section class="panel stack">
            <div><h3>AI 可选模块</h3><p class="muted">点选需要加入报告的模块，可随时切换。</p></div>
            <div class="module-grid">
              <button type="button" class="module-toggle selected" data-module="interactions" aria-pressed="true">${icon('network')}<span><strong>互动榜</strong><small>群友组合与互动关系</small></span><b>已启用</b></button>
              <button type="button" class="module-toggle selected" data-module="circles" aria-pressed="true">${icon('group')}<span><strong>小圈子</strong><small>常见群内互动圈</small></span><b>已启用</b></button>
              <button type="button" class="module-toggle selected" data-module="events" aria-pressed="true">${icon('time')}<span><strong>年度大事记</strong><small>有依据的年度节点</small></span><b>已启用</b></button>
              <button type="button" class="module-toggle selected" data-module="trends" aria-pressed="true">${icon('trends')}<span><strong>热词兴衰</strong><small>升温与降温词汇</small></span><b>已启用</b></button>
            </div>
          </section>
          <section class="panel stack">
            <div class="spread"><div><h3>模型用量</h3><p class="muted">${esc(aiStatus.model||'当前配置模型')} · 推理强度 ${esc(defaults.reasoning_effort||'high')}</p></div><button type="button" id="verify-ai" ${aiStatus.available?'':'disabled'}>验证 API</button></div>
            <div id="verify-result" class="muted" role="status"></div>
            <label class="output-limit">输出上限（至少 65,536 tokens）<input id="output-limit" type="number" min="65536" step="1024" value="${configuredOutput}"></label>
            <p id="token-warning" class="error token-warning" role="status" hidden></p>
            <div class="budget-setting">
              <div class="spread"><label for="sample-budget">聊天样本预算</label><strong id="budget-readout"></strong></div>
              <input id="sample-budget" type="range" min="1" max="100" step="1" value="56" aria-describedby="budget-note sample-estimate">
              <div class="budget-scale"><span>1%</span><span>100% · 上限随模型窗口调整</span></div>
              <p id="budget-note" class="muted">100% 按最多 920,000 tokens 估算，并为提示词、统计、工具参数和输出预留空间。</p>
              <p id="sample-estimate" class="sample-estimate" role="status">选择聊天数据后估算可纳入的消息数量。</p>
            </div>
          </section>
        </div>
        <div id="local-only-note" class="notice" hidden>AI 已关闭。继续后将生成纯本地统计版，无需发送聊天内容。</div>
        <div class="wizard-actions"><button type="button" id="step-two-back">${icon('right')}上一步</button><button type="button" id="step-two-next" class="primary">下一步 ${icon('right')}</button></div>
      </section>
      <section class="wizard-panel stack" data-wizard-step="3" hidden>
        <div><h3>成员画像</h3><p class="muted">按发言量展示 Top 10 建议。可搜索其他成员，绿色表示指定，红色表示排除。</p></div>
        <div id="portrait-picker" class="panel stack">
          <label>搜索成员<input id="member-search" type="search" placeholder="输入 QQ 昵称或账号"></label>
          <div id="member-list" class="member-list" aria-live="polite"></div>
          <div class="selection-summary"><span class="member-included-summary"><b>✓</b><span id="included-count">未指定成员</span></span><span class="member-excluded-summary"><b>×</b><span id="excluded-count">未排除成员</span></span></div>
          <div id="member-selections" class="member-selections" aria-live="polite"></div>
        </div>
        <div id="local-portrait-note" class="notice" hidden>AI 已关闭，本次只生成本地统计卡片，不需要设置成员画像。</div>
        <label id="consent-row" class="consent-row"><input type="checkbox" id="ai-consent">我同意将所选聊天记录的统计信息和抽样消息发送至当前配置的模型服务。</label>
        <div class="wizard-actions"><button type="button" id="step-three-back">${icon('right')}上一步</button><button type="button" id="generate-task" class="primary">${icon('ai')}开始生成</button></div>
      </section>
    </section>`

  const home=root.querySelector('#task-home'), wizard=root.querySelector('#annual-wizard')
  const taskList=root.querySelector('#annual-task-list'), filename=root.querySelector('#report-filename')
  const groupName=root.querySelector('#report-group-name'), createButton=root.querySelector('#create-task')
  const outputLimit=root.querySelector('#output-limit'), budgetSlider=root.querySelector('#sample-budget')
  const budgetReadout=root.querySelector('#budget-readout'), estimateNote=root.querySelector('#sample-estimate')
  const tokenWarning=root.querySelector('#token-warning')
  const aiToggle=root.querySelector('#ai-toggle'), aiOptions=root.querySelector('#ai-options')
  const consent=root.querySelector('#ai-consent'), generateButton=root.querySelector('#generate-task')
  const memberSearch=root.querySelector('#member-search'), memberList=root.querySelector('#member-list')
  const memberSelections=root.querySelector('#member-selections')
  const includedCount=root.querySelector('#included-count'), excludedCount=root.querySelector('#excluded-count')
  const included=new Map(), excluded=new Map(), modules={interactions:true,circles:true,events:true,trends:true}
  let aiEnabled=Boolean(aiStatus.available), members=[], memberFile='', estimate=null, estimateFile=''
  let estimateRequest=0, wizardStep=1, currentTask=null, expandedTaskId='', cursor=0, timer=null, creatingTask=false

  function suggestedGroupName() {
    const file=filename.value||''
    const listed=files.find(item=>item.name===file)
    if(file.includes('698079347'))return '冰冰小屋'
    if(chat?.filename===file&&chat?.title&&chat.title!==file)return chat.title
    return (listed?.display_name||file).replace(/\.[^.]+$/,'')
  }
  groupName.value=suggestedGroupName()
  filename.onchange=()=>{
    groupName.value=suggestedGroupName()
    members=[];memberFile='';included.clear();excluded.clear();estimate=null;estimateFile=''
    renderMemberList();renderSelectionSummary();updateBudget()
  }

  function showStep(step) {
    wizardStep=step
    wizard.querySelectorAll('[data-wizard-step]').forEach(panel=>panel.hidden=Number(panel.dataset.wizardStep)!==step)
    wizard.querySelectorAll('[data-step-mark]').forEach(mark=>{
      const active=Number(mark.dataset.stepMark)===step
      mark.toggleAttribute('aria-current',active)
      if(active)mark.setAttribute('aria-current','step')
    })
    wizard.scrollIntoView({behavior:'smooth',block:'start'})
  }
  function openWizard() {
    home.hidden=true;wizard.hidden=false;showStep(1)
  }
  function showTaskHome(scroll=false) {
    wizard.hidden=true;home.hidden=false
    if(scroll)home.scrollIntoView({behavior:'smooth',block:'start'})
  }
  createButton.onclick=openWizard
  root.querySelector('#cancel-wizard').onclick=()=>showTaskHome()
  root.querySelector('#reload').onclick=()=>go('reports')
  root.querySelector('#preview').onclick=()=>window.open('/report-preview','_blank','noopener')
  root.querySelector('#step-one-next').onclick=()=>{
    if(!filename.value){toast('请先选择聊天数据。');filename.focus();return}
    if(!groupName.value.trim()){toast('请填写群聊名称。');groupName.focus();return}
    groupName.value=groupName.value.trim()
    showStep(2);loadEstimate();updateBudget()
  }
  root.querySelector('#step-two-back').onclick=()=>showStep(1)
  root.querySelector('#step-two-next').onclick=()=>{
    showStep(3)
    if(aiEnabled)loadMembers()
  }
  root.querySelector('#step-three-back').onclick=()=>showStep(2)

  function maxSampleBudget() {
    const output=Number(outputLimit.value)
    const validOutput=Number.isFinite(output)?Math.max(MIN_OUTPUT_TOKENS,output):configuredOutput
    return Math.max(1,Math.min(SAMPLE_BUDGET_CAP,modelWindow-validOutput-promptReserve))
  }
  function selectedSampleBudget() {
    return Math.max(1,Math.floor(maxSampleBudget()*Number(budgetSlider.value)/100))
  }
  function updateBudget() {
    const percent=Number(budgetSlider.value)||1, cap=maxSampleBudget(), amount=selectedSampleBudget()
    budgetReadout.textContent=`${percent}% · ${num(amount)} tokens`
    budgetSlider.style.setProperty('--range-fill',`${percent}%`)
    root.querySelector('#budget-note').textContent=`100% ≈ ${num(cap)} tokens。已为模型提示词、统计数据、工具参数及输出预留空间。`
    const output=Number(outputLimit.value)
    const warning=!aiEnabled?'':!Number.isInteger(output)||output<MIN_OUTPUT_TOKENS
      ?'AI 输出上限至少为 65,536 tokens。'
      :output+amount+promptReserve>modelWindow?'输出上限与聊天样本预算超过模型上下文窗口，请调低其中一项。':''
    tokenWarning.textContent=warning
    tokenWarning.hidden=!warning
    if(estimate&&estimateFile===filename.value&&estimate.estimate.avg_tokens_per_message>0){
      const total=Number(estimate.estimate.total_messages)||0
      const average=Number(estimate.estimate.avg_tokens_per_message)||1
      const count=Math.min(total,Math.floor(amount/average))
      estimateNote.textContent=`估算可纳入约 ${num(count)} / ${num(total)} 条聊天记录，实际会按日期均匀抽样并受 Token 预算影响。`
    }else if(estimate&&estimateFile===filename.value){
      estimateNote.textContent='聊天文件中没有可估算的消息记录。'
    }else{
      estimateNote.textContent=filename.value?'正在估算消息数量…':'选择聊天数据后估算可纳入的消息数量。'
    }
    updateGenerateButton()
  }
  budgetSlider.oninput=updateBudget
  outputLimit.oninput=updateBudget
  const defaultPercent=Math.max(1,Math.min(100,Math.round((Number(defaults.context_budget)||512_000)/maxSampleBudget()*100)))
  budgetSlider.value=String(defaultPercent)
  updateBudget()

  async function loadEstimate() {
    const file=filename.value, ticket=++estimateRequest
    estimate=null;estimateFile='';updateBudget()
    if(!file)return
    try{
      const result=await api('ai/token-estimate',{body:{filename:file,max_tokens:selectedSampleBudget()}})
      if(ticket!==estimateRequest||file!==filename.value)return
      estimate=result;estimateFile=file;updateBudget()
    }catch(error){
      if(ticket===estimateRequest&&error.name!=='AbortError')estimateNote.textContent=`消息数量暂时无法估算：${error.message}`
    }
  }

  function updateAiMode() {
    aiToggle.classList.toggle('enabled',aiEnabled)
    aiToggle.setAttribute('aria-pressed',String(aiEnabled))
    aiToggle.querySelector('.ai-toggle-copy strong').textContent=aiEnabled?'AI 已开启':(aiStatus.available?'AI 已关闭':'AI 暂不可用')
    aiToggle.querySelector('.ai-toggle-copy small').textContent=aiEnabled?'生成群聊档案、奖项与成员画像':'生成纯本地统计版，不会发送聊天内容'
    aiToggle.querySelector('.ai-toggle-state').textContent=aiEnabled?'点击关闭':(aiStatus.available?'点击开启':'未配置')
    aiOptions.hidden=!aiEnabled
    root.querySelector('#local-only-note').hidden=aiEnabled
    root.querySelector('#local-portrait-note').hidden=aiEnabled
    root.querySelector('#portrait-picker').hidden=!aiEnabled
    root.querySelector('#consent-row').hidden=!aiEnabled
    updateGenerateButton()
  }
  aiToggle.onclick=()=>{if(!aiStatus.available)return;aiEnabled=!aiEnabled;updateAiMode()}
  aiOptions.querySelectorAll('[data-module]').forEach(button=>button.onclick=()=>{
    const key=button.dataset.module
    modules[key]=!modules[key]
    button.classList.toggle('selected',modules[key])
    button.setAttribute('aria-pressed',String(modules[key]))
    button.querySelector('b').textContent=modules[key]?'已启用':'已关闭'
  })
  updateAiMode()

  root.querySelector('#verify-ai').onclick=async event=>{
    const button=event.currentTarget, result=root.querySelector('#verify-result')
    if(!Number.isInteger(Number(outputLimit.value))||Number(outputLimit.value)<MIN_OUTPUT_TOKENS){
      result.textContent='输出上限至少为 65,536 tokens。'
      return
    }
    button.disabled=true;result.textContent='正在验证…'
    try{
      const verification=await api('ai/verify',{body:{max_tokens:Number(outputLimit.value),context_budget:selectedSampleBudget()}})
      result.textContent=verification.ok?`API 已联通 · 模型返回 OK · ${num(verification.elapsed_ms)} ms`:`API 已联通，但模型未返回 OK：${verification.reply||'空回复'}`
    }catch(error){result.textContent=error.message}
    finally{button.disabled=!aiStatus.available}
  }

  async function loadMembers() {
    const file=filename.value
    if(!file||memberFile===file)return
    memberFile=file;members=[];included.clear();excluded.clear()
    memberList.innerHTML='<p class="muted">正在按发言量整理成员…</p>'
    renderSelectionSummary()
    try{
      members=(await api('report-tasks/members',{query:{filename:file}})).users||[]
      if(file===filename.value)renderMemberList()
    }catch(error){if(error.name!=='AbortError')memberList.innerHTML=`<p class="error">${esc(error.message)}</p>`}
  }
  function renderSelectionSummary() {
    includedCount.textContent=included.size?`已指定 ${included.size} 人`:'未指定成员'
    excludedCount.textContent=excluded.size?`已排除 ${excluded.size} 人`:'未排除成员'
    const group=(entries,mode,title,glyph)=>entries.length?`<section class="selection-group ${mode}-group"><strong>${title}</strong><div>${entries.map(([id,name])=>`<button type="button" class="member-selection-tag" data-remove="${esc(id)}" data-mode="${mode}">${icon(glyph)}${esc(name)}</button>`).join('')}</div></section>`:''
    memberSelections.innerHTML=group([...included],'include','指定画像','check')+group([...excluded],'exclude','排除画像','close')
    memberSelections.querySelectorAll('[data-remove]').forEach(button=>button.onclick=()=>toggleMember(button.dataset.remove,button.dataset.mode))
  }
  function renderMemberList() {
    if(!memberList)return
    if(!members.length){memberList.innerHTML=memberFile?'<p class="muted">输入昵称搜索，或稍候成员列表加载完成。</p>':'<p class="muted">进入此步骤后加载成员。</p>';return}
    const term=memberSearch.value.trim().toLocaleLowerCase()
    const matching=members.filter(user=>!term||`${user.name} ${user.id}`.toLocaleLowerCase().includes(term))
    const visible=(term?matching.slice(0,30):matching.slice(0,10))
    if(!visible.length){memberList.innerHTML='<p class="muted">没有匹配的成员。</p>';return}
    memberList.innerHTML=visible.map(user=>{
      const id=esc(user.id), name=esc(user.name)
      const isIncluded=included.has(user.id), isExcluded=excluded.has(user.id)
      return `<article class="member-option ${isIncluded?'is-included':isExcluded?'is-excluded':''}">
        <div class="member-option-name"><span class="member-rank">#${members.indexOf(user)+1}</span><strong>${name}</strong><small>${num(user.messages||0)} 条消息</small></div>
        <div class="member-actions">
          <button type="button" class="member-choice include-choice" data-include="${id}" aria-label="指定 ${name}" aria-pressed="${isIncluded}" title="指定画像">${icon('check')}</button>
          <button type="button" class="member-choice exclude-choice" data-exclude="${id}" aria-label="排除 ${name}" aria-pressed="${isExcluded}" title="排除画像">${icon('close')}</button>
        </div>
      </article>`
    }).join('')
    memberList.querySelectorAll('[data-include]').forEach(button=>button.onclick=()=>toggleMember(button.dataset.include,'include'))
    memberList.querySelectorAll('[data-exclude]').forEach(button=>button.onclick=()=>toggleMember(button.dataset.exclude,'exclude'))
  }
  function toggleMember(id,mode) {
    const user=members.find(item=>item.id===id)
    if(!user)return
    const target=mode==='include'?included:excluded, other=mode==='include'?excluded:included
    other.delete(id)
    if(target.has(id))target.delete(id);else target.set(id,user.name)
    renderSelectionSummary();renderMemberList()
  }
  memberSearch.oninput=renderMemberList

  function updateGenerateButton() {
    if(!generateButton)return
    const output=Number(outputLimit.value)
    const withinContext=output+selectedSampleBudget()+promptReserve<=modelWindow
    generateButton.disabled=creatingTask||(aiEnabled&&(!aiStatus.available||!consent.checked||output<MIN_OUTPUT_TOKENS||!withinContext))
  }
  consent.onchange=updateGenerateButton

  function renderTaskList(selected='') {
    expandedTaskId=selected
    root.querySelector('#task-count').textContent=tasks.tasks.length
    taskList.innerHTML=tasks.tasks.length?tasks.tasks.map(task=>{
      const expanded=task.id===selected
      return `<article class="annual-task-item" data-task-card="${esc(task.id)}">
        <button type="button" class="annual-task-toggle" data-task="${esc(task.id)}" aria-expanded="${expanded}" aria-controls="annual-task-detail-${esc(task.id)}">
          <span class="tag" data-task-status>${statusText[task.status]||esc(task.status)}</span>
          <span class="annual-task-copy"><strong>${esc(task.group_name)}</strong><small>${esc(task.filename)}</small></span>
          <span class="annual-task-progress"><span data-task-progress>${Number(task.progress)||0}%</span><span class="annual-task-chevron" aria-hidden="true">⌄</span></span>
        </button>
        <section class="annual-task-detail" id="annual-task-detail-${esc(task.id)}" data-task-detail="${esc(task.id)}" ${expanded?'':'hidden'}>${expanded?'<p class="muted">正在恢复任务状态…</p>':''}</section>
      </article>`
    }).join(''):'<div class="task-empty">还没有回顾任务。点击“创建新任务”开始制作年度回顾。</div>'
    taskList.querySelectorAll('[data-task]').forEach(button=>button.onclick=()=>{
      if(expandedTaskId===button.dataset.task){collapseTask();return}
      openTask(button.dataset.task)
    })
  }
  function updateTaskItem(task) {
    const item=taskList.querySelector(`[data-task-card="${CSS.escape(task.id)}"]`)
    if(!item)return
    const saved=tasks.tasks.find(entry=>entry.id===task.id)
    if(saved){saved.status=task.status;saved.progress=task.progress}
    item.querySelector('[data-task-status]').textContent=statusText[task.status]||task.status
    item.querySelector('[data-task-progress]').textContent=`${task.progress}%`
  }
  function collapseTask() {
    clearTimeout(timer);currentTask=null;expandedTaskId='';renderTaskList('')
  }
  function eventMarkup(event,taskStatus) {
    const data=event.data||{}, terminal=['complete','failed','interrupted'].includes(taskStatus)
    if(event.type==='thinking'){
      const state=terminal&&data.state==='running'?(taskStatus==='complete'?'done':'stopped'):data.state
      const text=state==='done'&&data.state==='running'?'此阶段已完成。':state==='stopped'?'任务已结束。':data.text||''
      return `<details class="notice" ${state==='running'?'open':''}><summary>${state==='done'?'✓':state==='stopped'?'⚠':'◌'} ${esc(data.title||'分析进度')}</summary><p>${esc(text)}</p></details>`
    }
    if(event.type==='tool_call'){
      const state=terminal&&data.status==='running'?(taskStatus==='complete'?'done':'stopped'):data.status
      const label=state==='done'?'完成':state==='stopped'?'已结束':'生成中'
      const text=state==='done'&&data.status==='running'?'结构化字段已完整返回并保存。':data.message||''
      return `<details class="notice" ${state==='running'?'open':''}><summary>🧩 ToolCall · ${esc(data.title||data.name||'结构化报告')} · ${label}</summary><p>${esc(text)}</p></details>`
    }
    if(event.type==='tool_progress')return `<div class="notice tool-progress">${esc(terminal&&taskStatus==='complete'?'标准字段已接收':data.message||'接收结构化字段')} · ${esc(data.received_chars||0)} 字符</div>`
    if(event.type==='status')return `<div class="notice">${esc(data.message||statusText[data.status]||data.status||'任务状态更新')}</div>`
    if(event.type==='result')return `<div class="notice">✓ ${esc(data.message||'报告已完成')}</div>`
    return ''
  }
  async function openTask(id) {
    clearTimeout(timer);currentTask=id;expandedTaskId=id;cursor=0;renderTaskList(id)
    const detail=taskList.querySelector(`[data-task-detail="${CSS.escape(id)}"]`)
    let eventsBox
    async function poll(initial=false) {
      if(signal?.aborted||currentTask!==id)return
      try{
        const task=await api(`report-tasks/${encodeURIComponent(id)}`,{query:{after:cursor}})
        if(signal?.aborted||currentTask!==id)return
        if(initial){detail.innerHTML=`<div class="spread"><div><h3>${esc(task.group_name)} · 年度回顾</h3><p class="muted">${esc(task.filename)} · ${statusText[task.status]||task.status}</p></div><strong>${task.progress}%</strong></div>
          <progress max="100" value="${task.progress}" style="width:100%"></progress><div class="stack" data-task-events aria-live="polite"></div><div data-task-output></div>`;eventsBox=detail.querySelector('[data-task-events]')}
        updateTaskItem(task)
        const progress=detail.querySelector('progress');if(progress)progress.value=task.progress
        const percent=detail.querySelector('.spread strong');if(percent)percent.textContent=`${task.progress}% · ${statusText[task.status]||task.status}`
        let fresh=task.events||[]
        const terminal=['complete','failed','interrupted'].includes(task.status)
        if(!initial&&terminal&&cursor>0){const history=await api(`report-tasks/${encodeURIComponent(id)}`,{query:{after:0}});if(signal?.aborted||currentTask!==id)return;fresh=history.events||[];eventsBox.replaceChildren();cursor=0}
        const completedTool=fresh.some(event=>event.type==='tool_call'&&event.data?.status==='done')&&terminal
        for(const event of fresh){
          cursor=Math.max(cursor,event.seq)
          if(completedTool&&event.type==='tool_call'&&event.data?.status==='running')continue
          const html=eventMarkup(event,task.status);if(!html)continue
          if(event.type==='tool_progress'){const prior=eventsBox.querySelector('.tool-progress');if(prior){prior.outerHTML=html;continue}}
          eventsBox.insertAdjacentHTML('beforeend',html)
        }
        const output=detail.querySelector('[data-task-output]')
        if(task.status==='complete'&&task.report){
          output.innerHTML=`<div class="row"><a class="button primary" target="_blank" rel="noopener" href="/api/report-tasks/${encodeURIComponent(id)}/preview">浏览年度回顾</a><button data-download-report>${icon('download')}下载正式 HTML</button></div>
            ${task.report.ai_fields?`<details class="card"><summary>查看 ToolCall 标准 JSON 字段</summary><pre class="copy" style="white-space:pre-wrap;overflow:auto;max-height:420px">${esc(JSON.stringify(task.report.ai_fields,null,2))}</pre></details>`:'<p class="muted">这是纯本地统计版，无 AI 模块。</p>'}`
          output.querySelector('[data-download-report]')?.addEventListener('click',async()=>{try{const response=await api(`report-tasks/${encodeURIComponent(id)}/export`,{raw:true});download(await response.blob(),`${task.group_name}_年度回顾.html`)}catch(error){showError(error)}})
        }else if(task.status==='failed'||task.status==='interrupted')output.insertAdjacentHTML('beforeend',`<p class="error">${esc(task.error||'任务未完成')}</p>`)
        if(!terminal)timer=setTimeout(()=>poll(false),1200)
      }catch(error){if(!signal?.aborted&&currentTask===id)detail.insertAdjacentHTML('beforeend',`<p class="error">${esc(error.message)}</p>`)}
    }
    await poll(true)
  }

  function createTask() {
    if(creatingTask)return
    if(!filename.value){showStep(1);toast('请先选择聊天数据。');return}
    if(!groupName.value.trim()){showStep(1);toast('请填写群聊名称。');groupName.focus();return}
    const output=Number(outputLimit.value), sampleBudget=selectedSampleBudget()
    if(aiEnabled&&(!Number.isInteger(output)||output<MIN_OUTPUT_TOKENS)){
      showStep(2);outputLimit.focus();toast('AI 输出上限至少为 65,536 tokens。');return
    }
    if(aiEnabled&&output+sampleBudget+promptReserve>modelWindow){
      showStep(2);toast('输出上限和聊天样本预算超过模型可用上下文，请调低其中一项。');return
    }
    if(aiEnabled&&!consent.checked){showStep(3);toast('请先确认 AI 数据发送授权。');consent.focus();return}
    creatingTask=true;generateButton.disabled=true;generateButton.textContent='正在创建任务…'
    const body={filename:filename.value,group_name:groupName.value.trim(),with_ai:aiEnabled,
      max_tokens:aiEnabled?output:configuredOutput,context_budget:sampleBudget,
      modules:{...modules},portrait_include:[...included.keys()],portrait_exclude:[...excluded.keys()]}
    api('report-tasks',{method:'POST',body}).then(({task_id:id})=>{
      tasks.tasks=[{id,filename:body.filename,group_name:body.group_name,status:'queued',progress:0},...tasks.tasks.filter(task=>task.id!==id)]
      showTaskHome(true)
      renderTaskList(id)
      toast('任务已创建并加入后台，正在打开任务详情。')
      openTask(id).catch(showError)
    }).catch(showError).finally(()=>{
      creatingTask=false
      generateButton.disabled=aiEnabled&&(!aiStatus.available||!consent.checked)
      generateButton.innerHTML=`${icon('ai')}开始生成`
    })
  }
  generateButton.onclick=createTask
  updateGenerateButton()

  function renderTaskListOnStart() {
    renderTaskList('')
    if(params.task_id)openTask(params.task_id)
  }
  renderTaskListOnStart()
  signal?.addEventListener('abort',()=>clearTimeout(timer),{once:true})

  const legacy=root.querySelector('#legacy-reports'), legacySection=root.querySelector('#legacy-section')
  if(!items.length)legacySection.hidden=true
  else{
    const types={group:'群体',network:'网络',personal:'个人'}
    legacy.innerHTML=`<section class="legacy-card"><div id="cache-list">${items.map(item=>`<div class="row snapshot">
      <button data-id="${esc(item.id)}"><span class="tag">${types[item.type]||'分析'}</span><strong>${esc(item.filename)} ${esc(item.nickname)}</strong><small>${esc(dateTime(item.created_at))}</small></button>
      <button class="link error" data-delete="${esc(item.id)}">删除</button></div>`).join('')}</div><section class="card" id="export-box"><p class="muted">选择一项历史分析以查看或下载。</p></section></section>`
    const list=legacy.querySelector('#cache-list'), out=legacy.querySelector('#export-box')
    let version=0
    async function choose(item){
      const current=++version;list.querySelectorAll('[data-id]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.id===item.id)))
      out.innerHTML=wait()
      try{
        const detail=await api('analysis/load/'+item.id)
        if(current!==version)return
        out.innerHTML=`<div class="spread"><div><h2>已保存的分析数据</h2><p>${esc(item.display_name)}</p></div><div class="row"><button data-create-from-cache>${icon('ai')}创建年度回顾</button><button data-download-cache>${icon('download')}分析数据</button></div></div>
          <p class="muted">年度回顾统一从原始聊天文件生成，可在上方的任务列表持续查看并导出。</p>`
        out.querySelector('[data-create-from-cache]').onclick=()=>{
          if(!files.some(file=>file.name===item.filename)){toast('原始聊天文件不在文件库中，无法创建年度回顾。');return}
          filename.value=item.filename;groupName.value=suggestedGroupName();openWizard()
        }
        out.querySelector('[data-download-cache]').onclick=()=>download(new Blob([JSON.stringify(detail.data,null,2)],{type:'application/json'}),'分析数据.json')
      }catch(error){if(current===version)out.innerHTML=empty(error.message)}
    }
    list.onclick=event=>{
      const button=event.target.closest('button');if(!button)return
      const item=items.find(entry=>entry.id===(button.dataset.id||button.dataset.delete));if(!item)return
      if(button.dataset.id){choose(item);return}
      const box=dialog('删除保存的分析？',`<p>${esc(item.display_name)}<br>此操作无法撤销，原聊天文件将保留。</p><div class="row"><button>取消</button><button class="error">确认删除</button></div>`)
      box.querySelector('button').onclick=()=>modal.close()
      box.querySelector('.error').onclick=async()=>{try{await api('analysis/delete/'+item.id,{method:'DELETE'});go('reports')}catch(error){modal.close();showError(error)}}
    }
    await choose(items.find(item=>item.id===params.cache_id)||items.find(item=>item.type==='group')||items[0])
  }
}
