import {esc, icon, num, pct, heading, card, metrics, option, empty, wait, dialog, showError} from './common.js'
import {messages} from './browse.js'

export const saveButton = `<button class="primary" id="save">${icon('save')}保存分析</button>`

export function enableSave({root,chat,api,go},type,values) {
  const button = root.querySelector('#save')
  const data = {[type === 'personal' ? 'stats' : type + '_stats']:values}
  button.onclick = async () => {
    button.disabled = true
    try {
      const {cache_id} = await api('analysis/save',{body:{type,filename:chat.filename,data,
        qq:values.participant_id,nickname:values.display_name}})
      const body = dialog('分析已保存',`<p>已保存在本地，可在 AI总结页管理历史分析，或从聊天记录创建年度回顾。</p>
        <button class="primary">查看已保存的分析 ${icon('arrow')}</button>`)
      body.querySelector('button').onclick = () => go('reports',{cache_id})
    } catch(e) { showError(e) }
    finally { button.disabled = false }
  }
}

const days = ['周一','周二','周三','周四','周五','周六','周日']
const palette = ['#5369ef','#26b4ab','#ffae56','#9580ea','#ff7e88','#bac7e2']
const canvas = (id,label) => `<div class="chart"><canvas id="${id}" role="img" aria-label="${label}"></canvas></div>`
const pair = (left,right) => `<div class="pair">${left}${right}</div>`
const stats = items => `<dl>${items.map(([k,v])=>`<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>`

function plot({root,signal},id,labels,data,type = 'bar',click) {
  const element = root.querySelector('#'+id)
  // 同一个画布切换数据时，始终只注册一个页面清理回调。
  const previous = Chart.getChart(element)
  if (previous) previous.destroy()
  else signal.addEventListener('abort',()=>Chart.getChart(element)?.destroy(),{once:true})
  const ring = type === 'doughnut'
  new Chart(element,{
    type, data:{labels,datasets:[{
      label:ring ? '占比（%）' : '消息',data,borderWidth:ring ? 3 : type === 'line' ? 2 : 0,
      borderColor:ring ? '#fff' : palette[0],borderRadius:ring ? 2 : 5,maxBarThickness:36,
      pointRadius:data.length > 35 ? 0 : 3,pointHoverRadius:5,fill:true,tension:.24,
      backgroundColor:ring ? palette : type === 'line' ? '#5369ef14' : '#697df5',
    }]},
    options:{
      maintainAspectRatio:false,animation:false,locale:'zh-CN',
      interaction:{mode:ring ? 'nearest' : 'index',intersect:ring},
      plugins:{legend:{display:ring,position:'right',labels:{usePointStyle:true,boxHeight:8,font:{size:13},padding:14}}},
      scales:ring ? {} : {
        x:{grid:{display:false},ticks:{maxTicksLimit:9,maxRotation:0,autoSkipPadding:18,
          callback(value) {
            const text = this.getLabelForValue(value)
            return text.length === 10 && labels[0].slice(0,4) === labels.at(-1).slice(0,4) ? text.slice(5) : text
          }}},
        y:{beginAtZero:true,ticks:{precision:0},grid:{color:'#eef1f6'},border:{display:false}},
      },
      onClick:(_,points)=>{ if (click && points.length) click(labels[points[0].index]) },
    },
  })
  element.style.cursor = click ? 'pointer' : ''
}

function elements(d) {
  const types = {text:'文本',pic:'图片',file:'文件',ptt:'语音',video:'视频',face:'表情',mface:'商城表情',
    reply:'回复',greytip:'系统提示',wallet:'红包与转账',ark:'卡片',multiforward:'合并转发',sharelocation:'位置',
    markdown:'Markdown',giphy:'动图',livegift:'礼物',structlongmsg:'长消息',inlinekeyboard:'按钮',intextgift:'文字礼物',
    calendar:'日历',yologameresult:'游戏结果',avrecord:'通话',feed:'动态',tofurecord:'语音卡片',acebubble:'气泡',
    activity:'活动',tofu:'互动卡片',facebubble:'表情气泡',tasktopmsg:'置顶消息',recommendedmsg:'推荐消息',actionbar:'操作栏'}
  const entries = Object.entries(types).map(([k,v])=>[v,d[`element_${k}_count`]]).filter(([,n])=>n)
  if (!entries.length) return ''
  const leaders = Object.values(d.top_element_senders || {}).filter(m=>types[m.kind])
  const extra = leaders.length ? `<details><summary>按元素查看发送最多的成员</summary>
    ${leaders.map(m=>`<button class="rank" data-user="${esc(m.qq)}"><span>${types[m.kind]}</span>
      <strong>${esc(m.name)}</strong><b>${num(m.count)}</b>${icon('right')}</button>`).join('')}</details>` : ''
  return card('消息元素',stats(entries.map(([label,total])=>[label,num(total)]))+extra,'<small>一条消息可包含多个元素</small>')
}

function words(items) {
  return card('常用词', items.length ? `<div class="chips">${items.map(w =>
    `<button data-word="${esc(w.word)}">${esc(w.word)} <small>${num(w.count)}</small></button>`).join('')}</div>` :
    '<p>没有足够的文本用于统计。</p>', '<small>点击词语查看例句</small>')
}

function linkWords({root,api,chat,go},member = '') {
  root.querySelectorAll('[data-word]').forEach(button => button.onclick = () => {
    const word = button.dataset.word
    const body = dialog(`「${word}」的例句`,`<div id="examples"></div><div class="spread">
      <button id="more">加载更多</button><button id="word-trend">群内趋势</button>
      <button class="primary">在消息中查看</button></div>`)
    const more = body.querySelector('#more')
    const list = body.querySelector('#examples')
    body.querySelector('#word-trend').onclick = () => go('trends',{word})
    body.querySelector('.primary').onclick = () => go('preview',{word,member})
    let offset = 0
    more.onclick = async () => {
      more.disabled = true
      try {
        const data = await api('chat-examples',{query:{file:chat.filename,word,qq:member,offset,limit:5}})
        list.insertAdjacentHTML('beforeend',messages(data.examples,word) || '<p>没有匹配的例句</p>')
        more.hidden = !data.has_more
        offset = data.next_offset
      } catch(e) {
        list.textContent = e.message
        offset = 0
      } finally { more.disabled = false }
    }
    more.click()
  })
}

function heatmap(d) {
  const peak = Math.max(1,...Object.values(d.heatmap))
  const hours = Array.from({length:24},(_,i)=>i)
  return card('一周活跃分布',`<div class="scroll"><div class="heat"><span></span>
    ${hours.map(h=>`<span>${h%3 === 0 ? h : ''}</span>`).join('')}
    ${days.map((day,i)=>`<span>${day}</span>` + hours.map(h=>{
      const n = d.heatmap[i*24+h] || 0
      const label = `${day} ${h}:00 · ${num(n)} 条`
      return `<i style="--weight:${Math.sqrt(n/peak)}" title="${label}" aria-label="${label}"></i>`
    }).join('')).join('')}</div></div>`,'<small>颜色越深，发言越多</small>')
}

function ranking(d) {
  const all = Object.entries(d.member_message_count).sort((a,b)=>b[1].count-a[1].count)
  const rows = all.map(([id,m],i)=> `<button class="rank" data-user="${esc(id)}" title="${esc(id)}">
      <small>${i+1}</small><strong>${esc(m.name)}</strong><meter min="0" max="${all[0][1].count}" value="${m.count}"></meter>
      <b>${num(m.count)}</b>${icon('right')}</button>`)
  const rest = rows.length > 8 ? `<details><summary>其余 ${rows.length-8} 位成员</summary>${rows.slice(8).join('')}</details>` : ''
  return card('成员发言排行', rows.slice(0,8).join('') + rest || '<p>暂无发言</p>','<small>点击查看个人画像</small>')
}

function leaders(d) {
  const categories = {image_sender:'图片',emoji_sender:'表情',file_sender:'文件',wallet_sender:'红包与转账',
    reply_sender:'回复',mention_sender:'提及',forward_sender:'转发',recaller:'撤回',media_sender:'媒体消息'}
  function rows(items) {
    return items.filter(([,m]) => m).map(([title,m]) =>
      `<button class="rank" data-user="${esc(m.qq)}"><span>${esc(title)}</span><strong>${esc(m.name)}</strong>
        <b>${num(m.count)}</b>${icon('right')}</button>`).join('') || '<p>没有对应的消息。</p>'
  }
  return card('各项发言最多的成员',rows(Object.entries(categories).map(([k,v])=>[v,d['top_'+k]])) +
    `<details><summary>按星期和小时查看</summary>
      ${rows(days.map((day,i)=>[day,d.weekday_top_users[i]]))}
      ${rows(Array.from({length:24},(_,i)=>[i+' 时',d.hourly_top_users[i]]))}</details>`)
}

export async function group(ctx) {
  const {root,chat,api,go} = ctx
  const {data:d,warnings} = await api('group',{query:{file:chat.filename}})
  const dates = Object.keys(d.daily_trend).sort()
  const period = dates.length ? dates[0]+' 至 '+dates.at(-1) : '暂无消息'
  const types = {text:'文本',image:'图片',emoji:'表情',link:'链接',forward:'转发',other:'其他'}
  const ratios = Object.keys(types).map(k => d[k+'_ratio'])
  const labels = Object.values(types).map((name,i)=>name+' '+pct(ratios[i]))
  root.innerHTML = heading('群体概览', (chat.title || chat.filename)+' · '+period, saveButton) +
    (warnings.length ? `<details class="notice"><summary>读取提示（${warnings.length}）</summary>${warnings.map(w=>`<p>${esc(w)}</p>`).join('')}</details>` : '') +
    metrics([['消息总数',num(d.total_messages),'preview'],['发言成员',num(d.total_members),'personal'],
      ['活跃日均消息',num(d.daily_average),'group'],['高峰时段',d.peak_hour == null ? '—' : d.peak_hour+':00','time']]) +
    `<div class="two">${card('发言趋势',canvas('trend','消息趋势'),
      '<div class="segmented"><button aria-pressed="true" id="daily">按日</button><button aria-pressed="false" id="monthly">按月</button></div>')}
      ${card('消息类型',canvas('types','消息类型占比'))}</div>` +
    pair(ranking(d),card('消息与互动',stats([
      ['提及',num(d.mention_messages)],['回复',num(d.reply_messages)],['撤回',num(d.recalled_messages)],
      ['含媒体消息',num(d.media_messages)],['系统消息',num(d.system_messages)],['高峰小时消息',num(d.hourly_peak)],
    ])+`<h3>常用表情</h3><div class="chips">${d.hot_emojis.map(x=>`<span>${esc(x.emoji)} ${num(x.count)}</span>`).join('') || '<p>暂无表情记录</p>'}</div>`)) +
    words(d.hot_words) + heatmap(d) + pair(leaders(d),card('每周发言',canvas('weekday','每周发言'))) + elements(d)
  const daily = root.querySelector('#daily'), monthly = root.querySelector('#monthly')
  function trend(byDay) {
    daily.setAttribute('aria-pressed',byDay)
    monthly.setAttribute('aria-pressed',!byDay)
    const values = byDay ? d.daily_trend : d.monthly_trend
    const keys = Object.keys(values).sort()
    plot(ctx,'trend',keys,keys.map(k=>values[k]),'line',byDay ? date=>go('preview',{date}) : null)
  }
  daily.onclick = () => trend(true)
  monthly.onclick = () => trend(false)
  trend(true)
  plot(ctx,'types',labels,ratios.map(n=>+(n*100).toFixed(2)),'doughnut')
  plot(ctx,'weekday',days,days.map((_,i)=>d.weekday_totals[i].count))
  linkWords(ctx)
  root.querySelectorAll('[data-user]').forEach(b=>b.onclick=()=>go('personal',{member:b.dataset.user}))
  enableSave(ctx,'group',d)
}

export async function personal(ctx) {
  const {root,chat,api,go,params} = ctx
  const {users} = await api('personal/list/'+encodeURIComponent(chat.filename))
  root.innerHTML = heading('个人画像','按昵称、历史群名片或账号查找成员。') +
    `<div class="card row picker"><label class="search">${icon('search')}<input type="search" aria-label="搜索成员" placeholder="搜索成员"></label>
      <select aria-label="选择成员"></select><button class="primary" id="analyze">查看画像</button></div><div class="stack" id="profile"></div>`
  const input = root.querySelector('input'), select = root.querySelector('select')
  const button = root.querySelector('#analyze')
  function search() {
    const term = input.value.trim().toLowerCase()
    const matches = users.filter(u=>[u.name,u.qq,u.uid,u.id,...u.names,...u.aliases].some(v=>String(v || '').toLowerCase().includes(term)))
    select.innerHTML = matches.map(u=>option(u.id,u.name+' · '+(u.qq || u.uid || u.id),params.member)).join('') || option('','没有匹配的成员')
    button.disabled = !matches.length
  }
  input.oninput = search
  input.onkeydown = e => { if (e.key === 'Enter') button.click() }
  button.onclick = () => go('personal',{member:select.value})
  search()
  const out = root.querySelector('#profile')
  if (!select.value) { out.innerHTML = empty('没有可分析的成员'); return }
  out.innerHTML = wait('正在分析发言记录…')
  const {data:d} = await api('personal/'+encodeURIComponent(select.value),{query:{file:chat.filename}})
  out.innerHTML = `<div class="spread"><div><h2>${esc(d.display_name)}</h2>
    <p>${esc(d.uin || d.uid || d.participant_id)} · ${esc(d.first_message_date || '暂无记录')} — ${esc(d.last_message_date || '暂无记录')}</p>
    <p>${esc(d.memberNames.filter(n=>n!==d.display_name).join(' / '))}</p></div><div class="row"><button id="history">查看消息</button>${saveButton}</div></div>` +
    metrics([['发言条数',num(d.total_messages),'preview'],['活跃天数',num(d.active_days),'time'],
      ['最长连续发言',num(d.max_streak_days)+' 天','check'],['平均文本长度',num(d.avg_clean_chars_per_message),'reports']]) +
    pair(card('按月发言',canvas('months','按月发言')),card('发言时段',canvas('hours','发言时段'))) +
    pair(card('互动统计',stats([['主动提及',num(d.at_count)],['被提及',num(d.being_at_count)],['回复',num(d.reply_count)],
      ['链接',num(d.link_count)],['撤回',num(d.recall_count)],['文本总字数',num(d.total_clean_chars)]]) +
      '<h3>经常提及</h3>'+(d.top_interactions.length ? stats(d.top_interactions) : '<p>暂无记录</p>')),
      card('每周发言',canvas('weekday','每周发言'))) + words(d.top_words) + elements(d)
  out.querySelector('#history').onclick = () => go('preview',{member:d.participant_id})
  const months = Object.keys(d.monthly_messages).sort()
  plot(ctx,'months',months,months.map(m=>d.monthly_messages[m]),'line')
  plot(ctx,'hours',Array.from({length:12},(_,i)=>i*2+' 时'),d.time_distribution_12)
  plot(ctx,'weekday',days,d.weekday_messages)
  linkWords(ctx,d.participant_id)
  enableSave(ctx,'personal',d)
}
