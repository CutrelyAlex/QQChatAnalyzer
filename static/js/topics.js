import {esc, icon, num, heading, option, empty, wait, card} from './common.js'
import {messages, highlight} from './browse.js'

const periodNames = {day:'日',week:'周',month:'月'}
const precision = n => num(+n.toFixed(2))
const searchBox = (value, placeholder) => `<label class="search">${icon('search')}<input type="search"
  name="word" maxlength="64" value="${esc(value)}" aria-label="${placeholder}" placeholder="${placeholder}"></label>`
const termButton = (word, selected) => `<button data-term="${esc(word)}" aria-pressed="${word===selected}">${esc(word)}</button>`

function formatPeriod(label, period) {
  if (period === 'month') return label.slice(0,7)
  return period === 'week' ? label + ' 起' : label
}

function board(title, items, rising, selected) {
  return card(title,items.map((r,i)=>`<button class="change-row" data-term="${esc(r.word)}" aria-pressed="${r.word===selected}">
    <small>${i+1}</small><strong>${esc(r.word)}</strong><span>${num(r.before)} → ${num(r.after)}</span>
    <b class="${rising?'up':'down'}">${rising?'+':''}${precision(r.delta)}‰</b></button>`).join('') ||
    '<p>没有达到条件的词。</p>', '<small>提及条数 · 提及率变化</small>')
}

function showPlot(ctx, data, selectPoint) {
  const {root,signal,params} = ctx
  const {points,period,target} = data
  const canvas = root.querySelector('#word-chart')
  let chart
  signal.addEventListener('abort',()=>chart?.destroy(),{once:true})
  function draw(metric) {
    chart?.destroy()
    const rate = metric === 'rate'
    const values = points.map(p=>p[metric])
    const peak = values.reduce((best,n,i)=>n>values[best]?i:best,0)
    const best = root.querySelector('#peak')
    best.disabled = !values[peak]
    best.textContent = values[peak] ? `峰值 ${formatPeriod(points[peak].start,period)} · ${precision(values[peak])}${rate?'‰':' 条'}` : '没有匹配的消息'
    best.onclick = () => selectPoint(peak)
    root.querySelectorAll('[data-metric]').forEach(b=>{
      b.setAttribute('aria-pressed',b.dataset.metric===metric)
      b.onclick = () => {
        params.metric = b.dataset.metric
        history.replaceState({...history.state,params},'')
        draw(params.metric)
      }
    })
    const colors = points.map((_,i)=>i===target?'#00897d':'#5067ed')
    chart = new Chart(canvas,{
      type:'line',
      data:{labels:points.map(p=>formatPeriod(p.start,period)), datasets:[{
        data:values, borderColor:'#5067ed', borderWidth:2, backgroundColor:'#5067ed12',
        pointBackgroundColor:colors,pointBorderColor:'#fff',pointBorderWidth:1.5,
        pointRadius:points.map((_,i)=>i===target?6:points.length<36?3:0),
        pointHoverRadius:6,fill:true,
      }]},
      options:{
        animation:false,maintainAspectRatio:false,interaction:{mode:'index',intersect:false},
        plugins:{legend:{display:false},tooltip:{callbacks:{label:context=>{
          const p = points[context.dataIndex]
          return `${num(p.count)} / ${num(p.total)} 条 · ${precision(p.rate)}‰`
        }}}},
        scales:{
          x:{grid:{display:false},ticks:{maxTicksLimit:7,maxRotation:0,autoSkipPadding:20,
            callback(i) {
              const text = points[i].start
              if (period === 'month') return text.slice(0,7)
              return text.slice(0,4)===points[0].start.slice(0,4) && points.at(-1).start.slice(0,4)===text.slice(0,4) ? text.slice(5) : text
            }}},
          y:{beginAtZero:true,grid:{color:'#edf1f9'},ticks:{precision:rate?2:0,callback:n=>num(n)+(rate?'‰':'')}},
        },
        // 等图表处理完本次点击再导航，避免销毁仍在派发事件的图表。
        onClick:(_,items)=>{
          if (items.length) queueMicrotask(()=>{ if (!signal.aborted) selectPoint(items[0].index) })
        },
      },
    })
  }
  draw(params.metric === 'count'?'count':'rate')
}

export async function trends(ctx) {
  const {root,chat,api,params,go} = ctx
  const period = params.period || 'week'
  const query = {file:chat.filename,period,word:params.word || '',selected:params.selected || ''}
  root.innerHTML = wait('正在整理各周期的热词，首次分词可能需要几秒钟…')
  const {data:d} = await api('topics/trends',{query})
  root.innerHTML = heading('热词兴衰','看一个词何时流行、何时降温，点击曲线回看那段时间的聊天。')
  if (!d.points.length) {
    root.insertAdjacentHTML('beforeend',empty('没有可分析的文本消息。','','trends'))
    return
  }
  const {points,target,word} = d
  const point = points[target], previous = points[target-1]
  const date = formatPeriod(point.start, period)
  const metricButtons = `<div class="segmented"><button data-metric="rate">提及率</button><button data-metric="count">消息数</button></div>`
  const title = word ? '「'+word+'」' : '请输入要追踪的词'
  const caption = previous ? `${formatPeriod(previous.start,period)} → ${date}` : '当前为第一个有文本的周期'
  root.insertAdjacentHTML('beforeend',`
    <section class="card topic-controls">
      <div class="spread"><form class="row">${searchBox(word,'搜索词语或短语')}<button class="primary">查看趋势</button></form>
      <div class="segmented">${Object.entries(periodNames).map(([k,v])=>
        `<button data-period="${k}" aria-pressed="${period===k}">按${v}</button>`).join('')}</div></div>
      <div class="chips topic-chips">${d.popular.slice(0,10).map(w=>termButton(w,word)).join('')}</div>
    </section>
    <div class="two">
    ${card(title,`<div class="row topic-caption"><button class="link" id="peak"></button>
      <small>${d.literal?'按短语包含匹配':'按分词匹配'} · 英文忽略大小写</small></div>
      <div class="chart"><canvas id="word-chart" role="img" aria-label="热词提及趋势"></canvas></div>`,metricButtons)}
    ${card('本期例句',`<div class="topic-stat"><b>${num(point.count)}</b> / ${num(point.total)} 条文本 <strong>${precision(point.rate)}‰</strong></div>
      <div id="period-examples">${messages(d.examples,word) || '<p>本期没有匹配的消息。</p>'}</div>
      <button class="link" id="follow">查看本期相关接力 ${icon('arrow')}</button>`,
      `<select id="period-start" aria-label="查看周期">${points.map(p=>option(p.start,formatPeriod(p.start,period),point.start)).join('')}</select>`)}
    </div>
    <div class="topic-compare"><h2>热词变化 <small>${caption}</small></h2>
      <p>提及率按每千条文本计算，同一条消息提及多次只计一次。对比相邻有文本的周期，至少一期有 3 条提及才上榜。周一为周首，首尾周期可能不完整。</p></div>
    ${previous ? `<div class="pair">${board('升温',d.rising,true,word)}${board('降温',d.falling,false,word)}</div>` : ''}
  `)
  const change = patch => go('trends',{period,selected:point.start,word,metric:params.metric,...patch})
  const form = root.querySelector('form')
  form.onsubmit = e => { e.preventDefault(); change({word:form.elements.word.value.trim()}) }
  root.querySelectorAll('[data-period]').forEach(b=>b.onclick = () => change({period:b.dataset.period,selected:''}))
  root.querySelectorAll('[data-term]').forEach(b=>b.onclick = () => change({word:b.dataset.term}))
  root.querySelector('#period-start').onchange = e => change({selected:e.target.value})
  root.querySelector('#follow').onclick = () => go('relays',{word,period,selected:point.start})
  showPlot(ctx,d,i=>{ if (i!==target) change({selected:points[i].start}) })
}

function duration(seconds) {
  const hours = Math.floor(seconds/3600), minutes = Math.floor(seconds/60)%60
  if (hours) return `${hours} 小时 ${minutes} 分`
  return minutes ? `${minutes} 分 ${seconds%60} 秒` : `${seconds} 秒`
}

function discussion({people, words, turns, duration:seconds}, word) {
  const start = turns[0].timestamp, end = turns.at(-1).timestamp
  const clock = t => t.startsWith(start.slice(0,10)) ? t.slice(11,19) : t.slice(0,19)
  const rows = turns.map((turn,i)=>{
    const {bridge,member,sender,timestamp,content} = turn
    return `<article class="turn">
      <div class="row"><button class="link" data-speaker="${esc(member)}">${esc(sender || '未知成员')}</button>
        <small>${esc(clock(timestamp))}</small>
        <span>${bridge?'与上条同提「'+esc(bridge)+'」':'本段开头'}</span></div>
      <div class="copy">${highlight(content,[bridge,turns[i+1]?.bridge,word])}</div>
    </article>`
  })
  const rest = rows.length>3 ? `<details><summary>其余 ${rows.length-3} 条</summary>${rows.slice(3).join('')}</details>` : ''
  return `<section class="card discussion">
    <div class="spread"><h2>${esc(start.slice(0,19))} – ${esc(clock(end))}</h2>
      <div class="row"><b>${people} 人参与</b><span>${rows.length} 条发言</span><span>${duration(seconds)}</span></div></div>
    <div class="chips"><small>共同用词</small>${words.map(w=>`<button data-term="${esc(w)}" title="查看群内趋势">${icon('trends')}${esc(w)}</button>`).join('')}</div>
    <div class="timeline">${rows.slice(0,3).join('')}${rest}</div></section>`
}

export async function relays({root,chat,api,go,params}) {
  const {word='',minutes=10,sort='people',page=1,period='week',selected=''} = params
  const query = {file:chat.filename,word,minutes,sort,page,period,selected}
  root.innerHTML = wait('正在按共同用词和发言时间整理讨论…')
  const {data:d} = await api('topics/relays',{query})
  const pager = d.pages<=1 ? '' : `<div class="row pages">
    <button data-page="${page-1}" ${page===1?'disabled':''}>上一页</button>
    <span>${num(page)} / ${num(d.pages)}</span>
    <button data-page="${page+1}" ${page===d.pages?'disabled':''}>下一页</button></div>`
  const filters = selected ? `<button class="link" id="all-time">筛选周期 ${esc(formatPeriod(selected,period))} ${icon('close')}</button>` : ''
  root.innerHTML = heading('话题接力','通过共同用词和发言间隔，推断不同成员怎样接续话题。结果可能包含巧合，可对照原文判断。') + `
    <div class="card topic-controls">
      <div class="spread">
        <form class="row">${searchBox(word,'搜索讨论内容')}<button class="primary">查找接力</button></form>
        <div class="row relay-options">
          <select id="minutes" aria-label="相邻发言最大间隔">${[3,10,30].map(n=>option(n,'间隔 ≤ '+n+' 分钟',minutes)).join('')}</select>
          <select id="relay-order" aria-label="排序">${option('people','参与人数最多',sort)+option('turns','发言条数最多',sort)+option('recent','最近发生',sort)}</select>
        </div>
      </div>
      <p>每次向前查看最多 30 条文本，忽略过于常见的词，至少 3 条不同发言成段。点击共同用词查看趋势，点击昵称查看个人画像。</p>
    </div>
    <div class="spread"><div class="row relay-count"><h2>推断出 ${num(d.total)} 段讨论</h2>${filters}
      ${word?`<button class="link" id="clear-word">清除关键词 ${icon('close')}</button>`:''}</div>${pager}</div>
    ${d.items.length ? d.items.map(item=>discussion(item,word)).join('') + pager :
      empty('没有符合条件的讨论。可以放宽时间间隔或清除筛选。','<button id="reset-relays">查看全部讨论</button>','relays')}
  `
  const change = patch => go('relays',{word,minutes,sort,period,selected,page:1,...patch})
  const form = root.querySelector('form')
  form.onsubmit = e => { e.preventDefault(); change({word:form.elements.word.value.trim()}) }
  root.querySelector('#minutes').onchange = e => change({minutes:+e.target.value})
  root.querySelector('#relay-order').onchange = e => change({sort:e.target.value})
  root.querySelector('#clear-word')?.addEventListener('click',()=>change({word:''}))
  root.querySelector('#all-time')?.addEventListener('click',()=>change({selected:''}))
  root.querySelector('#reset-relays')?.addEventListener('click',()=>go('relays'))
  root.querySelectorAll('[data-page]').forEach(b=>b.onclick = () => change({page:+b.dataset.page}))
  root.querySelectorAll('[data-term]').forEach(b=>b.onclick = () => go('trends',{word:b.dataset.term,period,selected}))
  root.querySelectorAll('[data-speaker]').forEach(b=>b.onclick = () => go('personal',{member:b.dataset.speaker}))
}
