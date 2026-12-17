import {esc,icon,num,pct,heading,card,metrics,empty,download} from './common.js'
import {saveButton,enableSave} from './insights.js'

const colors = ['#5269ef','#15a99c','#ed9651','#9b6dda','#ee7794','#468abc']

// 分层展示无向关系网：先以加权连接数较高的成员为根，再按最短连接距离分层。
function hierarchyLevels(nodes, edges) {
  const byId = new Map(nodes.map(node=>[node.id,node]))
  const neighbors = new Map(nodes.map(node=>[node.id,[]]))
  const strengths = new Map(nodes.map(node=>[node.id,0]))
  for (const edge of edges) {
    if (!neighbors.has(edge.from) || !neighbors.has(edge.to)) continue
    const weight = Number(edge.value) || 0
    neighbors.get(edge.from).push({id:edge.to,weight})
    neighbors.get(edge.to).push({id:edge.from,weight})
    strengths.set(edge.from,strengths.get(edge.from)+weight)
    strengths.set(edge.to,strengths.get(edge.to)+weight)
  }

  const compareNames = (left,right) => {
    const leftName = String(byId.get(left)?.label ?? left)
    const rightName = String(byId.get(right)?.label ?? right)
    return leftName.localeCompare(rightName,'zh-CN') || String(left).localeCompare(String(right))
  }
  const roots = [...neighbors.keys()].sort((left,right)=>
    strengths.get(right)-strengths.get(left) || compareNames(left,right))
  const remaining = new Set(roots)
  const levels = new Map()

  for (const root of roots) {
    if (!remaining.has(root)) continue
    remaining.delete(root)
    levels.set(root,0)
    const queue = [root]
    for (let cursor=0;cursor<queue.length;cursor++) {
      const current = queue[cursor]
      const next = neighbors.get(current).slice().sort((left,right)=>
        right.weight-left.weight || compareNames(left.id,right.id))
      for (const neighbor of next) {
        if (!remaining.has(neighbor.id)) continue
        remaining.delete(neighbor.id)
        levels.set(neighbor.id,levels.get(current)+1)
        queue.push(neighbor.id)
      }
    }
  }
  return levels
}

// 移动视口逐块重绘矢量图，保留标签清晰度，并在完成后恢复浏览位置。
async function exportPNG(graph, host, factor, api, signal) {
  const canvas = host.querySelector('canvas')
  const center = graph.getViewPosition(), scale = graph.getScale()
  const {clientWidth:w,clientHeight:h} = canvas
  const data = new FormData()
  data.set('scale',factor)
  if (factor**2 * canvas.width * canvas.height > 32000000 && factor > 1) {
    throw Error('图片过大，请缩小窗口或降低导出倍率。')
  }
  try {
    for (let i = 0; i < factor**2; i++) {
      signal.throwIfAborted()
      const x = center.x + (i%factor - (factor-1)/2)*w/(scale*factor)
      const y = center.y + (Math.floor(i/factor) - (factor-1)/2)*h/(scale*factor)
      graph.moveTo({position:{x,y},scale:scale*factor})
      graph.redraw()
      const tile = await new Promise(resolve=>canvas.toBlob(resolve,'image/png'))
      if (!tile) throw Error('无法读取画布，请重试。')
      if (factor === 1) return tile
      data.append('tile',tile,'part.png')
    }
  } finally {
    if (!signal.aborted) graph.moveTo({position:center,scale})
  }
  return (await api('export/network/png',{body:data,raw:true})).blob()
}

export async function network(ctx) {
  const {root,chat,api,signal,go,params} = ctx
  const query = {file:chat.filename,max_nodes:Number(params.nodes) || 100,max_edges:Number(params.edges) || 300,
    limit_compute:params.limit === 0 ? 0 : 1}
  const {data:d} = await api('network',{query})
  const pair = d.most_active_pair
  root.innerHTML = heading('关系网络','连线按对话互动 85%、文本相似度 15%计算。节点和统计基于当前筛选范围。',saveButton) +
    metrics([['成员节点',num(d.total_nodes),'personal'],['互动连线',num(d.total_edges),'network'],
      ['网络密度',pct(d.network_density),'group'],['平均聚类系数',num(d.average_clustering),'compare']]) +
    `<section class="card stack graph">
      <form class="row">
        <label>节点上限 <input name="nodes" type="number" min="2" max="500" required value="${query.max_nodes}"></label>
        <label>连线上限 <input name="edges" type="number" min="1" max="5000" required value="${query.max_edges}"></label>
        <label><input name="limit" type="checkbox" ${query.limit_compute ? 'checked' : ''}> 仅计算活跃成员</label>
        <button>应用</button>
      </form>
      <div id="stage" class="stack">
        <div class="spread">
          <div class="row"><label class="search">${icon('search')}<input type="search" aria-label="定位成员" placeholder="昵称或成员 ID"></label>
          <select aria-label="图谱布局" id="layout"><option value="force">自由布局</option><option value="circle">环形布局</option><option value="tree">中心层级</option></select></div>
          <div class="row"><button class="icon" id="fit" title="适应视图" aria-label="适应视图">${icon('fit')}</button>
          <button class="icon" id="full" title="切换全屏" aria-label="切换全屏">${icon('full')}</button>
          <select id="scale" aria-label="导出倍率"><option value="1">原图</option><option value="2">2 倍</option><option value="3">3 倍</option><option value="4">4 倍</option></select>
          <button id="png">${icon('download')}导出 PNG</button></div>
        </div>
        <div id="map"></div><div id="details" class="row"></div>
      </div>
      <small>筛选前共有 ${num(d.original_nodes_count)} 个节点、${num(d.original_edges_count)} 条连线。可拖动节点、滚轮缩放，点击节点查看关系，点击连线查看互动权重。</small>
    </section>` +
    card('网络特征',`<dl><div><dt>中心成员</dt><dd>${esc(d.most_popular_user?.name || '—')}</dd></div>
      <div><dt>最活跃的组合</dt><dd>${pair ? esc(pair.name1+' ↔ '+pair.name2)+' · '+num(pair.weight) : '—'}</dd></div>
      <div><dt>关键连接者</dt><dd>${esc(d.key_connectors.map(x=>x.name).join('、') || '—')}</dd></div>
      <div><dt>平均路径长度</dt><dd>${num(d.average_path_length)}</dd></div></dl>
      <details><summary>互动圈子（${d.communities.length}）</summary><div id="circles"></div></details>`)
  enableSave(ctx,'network',d)
  root.querySelector('form').onsubmit = e => {
    e.preventDefault()
    const f = e.target.elements
    go('network',{nodes:+f.nodes.value,edges:+f.edges.value,limit:+f.limit.checked})
  }
  const stage = root.querySelector('#stage')
  if (!d.nodes.length) {
    stage.innerHTML = empty('暂时没有足够的互动，请调整筛选范围。','','network')
    return
  }
  const host = stage.querySelector('#map'), info = stage.querySelector('#details')
  const names = new Map(d.nodes.map(n=>[n.id,n.label]))
  const groups = new Map()
  root.querySelector('#circles').innerHTML = d.communities.map((ids,i)=>{
    ids.forEach(id=>groups.set(id,i))
    return `<p>${i+1}　${esc(ids.map(id=>names.get(id)).join('、'))}</p>`
  }).join('')
  let graph
  signal.addEventListener('abort',()=>graph?.destroy(),{once:true})
  function build(layout) {
    graph?.destroy()
    const levels = layout==='tree' ? hierarchyLevels(d.nodes,d.edges) : null
    const nodes = d.nodes.map(({id,label,value},i)=>{
      const a = 2*Math.PI*i/d.nodes.length
      const r = Math.max(200, d.nodes.length*18)
      const pos = layout==='circle' ? {x:r*Math.cos(a),y:r*Math.sin(a)} : {}
      const level = levels?.get(id)
      const title = `${label} (${id})${level === undefined ? '' : ` · 距核心 ${level} 层`}`
      return {id,label,value,title,...pos,...(level === undefined ? {} : {level}),color:colors[(groups.get(id) || 0)%colors.length]}
    })
    const edges = d.edges.map(({from,to,value},id)=>({id,from,to,value}))
    graph = new vis.Network(host,{nodes,edges},{
      nodes:{shape:'dot',font:{color:'#273555',size:15,strokeWidth:3,strokeColor:'#fff'},borderWidth:0,scaling:{min:8,max:25}},
      edges:{color:{color:'#c3cde3',highlight:'#4f67e8'},
        smooth:layout==='tree' ? {enabled:true,type:'cubicBezier',forceDirection:'vertical',roundness:.35} : false,
        scaling:{min:.6,max:4}},
      layout:{randomSeed:19,hierarchical:layout==='tree' ? {
        enabled:true,direction:'UD',sortMethod:'hubsize',shakeTowards:'roots',
        levelSeparation:150,nodeSpacing:120,treeSpacing:180,edgeMinimization:true,blockShifting:true,
      } : false},
      physics:layout==='force' ? {stabilization:{iterations:160},barnesHut:{gravitationalConstant:-4300,springLength:145}} : false,
      interaction:{hover:true},
    })
    const instance = graph
    instance.once('stabilized',()=>instance.setOptions({physics:false}))
    instance.on('click',({nodes,edges})=>{
      const link = d.edges[edges[0]]
      if (nodes.length || !link) return describe(nodes[0])
      info.textContent = `${names.get(link.from)} ↔ ${names.get(link.to)} · 互动权重 ${num(link.value)}`
    })
    describe()
  }
  function describe(id) {
    if (!id) {
      info.textContent = layout.value==='tree'
        ? '层级视图以每个关系圈子的核心成员为起点，层级表示连接距离，不代表身份等级。'
        : '点击图中成员或输入关键词定位。'
      return
    }
    const links = d.edges.filter(e=>e.from===id || e.to===id).sort((a,b)=>b.value-a.value)
    info.innerHTML = `<button class="link">${esc(names.get(id))} ${icon('personal')}</button><span>关联 ${links.length} 人</span>` +
      links.slice(0,5).map(e=>`<span class="tag">${esc(names.get(e.from===id ? e.to : e.from))} · ${num(e.value)}</span>`).join('')
    info.querySelector('button').onclick = () => go('personal',{member:id})
  }
  const layout = stage.querySelector('#layout')
  layout.onchange = () => {
    stage.querySelector('input').value = ''
    build(layout.value)
  }
  build(layout.value)
  stage.querySelector('input').oninput = e => {
    const term = e.target.value.trim().toLowerCase()
    if (!term) { graph.unselectAll(); graph.fit(); describe(); return }
    const hit = d.nodes.find(n=>(n.label+' '+n.id).toLowerCase().includes(term))
    if (!hit) { graph.unselectAll(); info.textContent = '当前范围内没有匹配的成员。'; return }
    graph.selectNodes([hit.id])
    graph.focus(hit.id,{scale:1.2})
    describe(hit.id)
  }
  stage.querySelector('#fit').onclick = () => graph.fit()
  stage.querySelector('#full').onclick = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen()
      else await stage.requestFullscreen()
      graph.fit()
    } catch { info.textContent = '当前浏览器无法全屏显示。' }
  }
  const png = stage.querySelector('#png')
  png.onclick = async () => {
    stage.inert = true
    png.textContent = '导出中…'
    graph.stopSimulation()
    try {
      const blob = await exportPNG(graph,host,+stage.querySelector('#scale').value,api,signal)
      if (!signal.aborted) download(blob,'关系网络.png')
    } catch(e) { if (!signal.aborted) info.textContent = e.message }
    finally { stage.inert = false; png.innerHTML = icon('download')+'导出 PNG' }
  }
}
