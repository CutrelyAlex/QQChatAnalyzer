import {esc, icon, empty, wait, request, dialog, modal, toast, showError} from './common.js'
import {library, importFiles, switcher} from './library.js'
import {preview, compare} from './browse.js'
import {group, personal} from './insights.js'
import {network} from './graph.js'
import {trends, relays} from './topics.js'
import {reports} from './reports.js'
import {ai} from './summary.js'

const pages = {
  files: ['工作区','文件库',library],
  preview: ['工作区','消息预览',preview,true],
  group: ['数据分析','群体概览',group,true],
  personal: ['数据分析','个人画像',personal,true],
  network: ['数据分析','关系网络',network,true],
  trends: ['数据分析','热词兴衰',trends,true],
  relays: ['数据分析','话题接力',relays,true],
  compare: ['数据分析','文件对比',compare],
  ai: ['报告与工具','AI总结',ai],
  reports: ['报告与工具','报告导出',reports],
}
const $ = selector => document.querySelector(selector)
const current = () => Object.hasOwn(pages,location.hash.slice(1)) ? location.hash.slice(1) : 'files'
let files = [], maxSize, chat, controller, busy = false
let opening, deferredNavigation = false
let section = ''
for (const [key, [name,title]] of Object.entries(pages)) {
  if (section !== name) {
    $('#nav').insertAdjacentHTML('beforeend', `<h3>${name}</h3>`)
    section = name
  }
  $('#nav').insertAdjacentHTML('beforeend',`<a href="#${key}">${icon(key)}${title}${key === 'files' ? '<small></small>' : ''}</a>`)
}
document.querySelectorAll('[data-icon]').forEach(el => el.innerHTML = icon(el.dataset.icon))

function menu(open) {
  $('#sidebar').classList.toggle('open',open)
  $('#scrim').hidden = !open
  $('#menu').setAttribute('aria-expanded',open)
}

function go(page, params = {}) {
  // 消息内容和用户标识不写入地址栏。切换会话后忽略旧的筛选条件。
  history.pushState({params, file:chat?.filename},'', '#' + page)
  render()
}

async function render() {
  if (busy) return
  menu(false)
  modal.close()
  controller?.abort()
  controller = new AbortController()
  const {signal} = controller
  const page = current()
  const [name,title,view,requiresFile] = pages[page]
  document.title = title + ' · QQ 聊天分析'
  $('#section').textContent = name
  $('#page-name').textContent = title
  $('#nav small').textContent = files.length
  for (const a of document.querySelectorAll('#nav a')) {
    if (a.hash === '#' + page) a.setAttribute('aria-current','page')
    else a.removeAttribute('aria-current')
  }
  $('.source').innerHTML = `${icon('files')}<span>${esc(chat?.filename || '选择聊天文件')}</span>${icon('down')}`
  $('.source').title = chat?.filename || '选择聊天文件'
  const root = document.createElement('div')
  root.className = 'view'
  $('#content').replaceChildren(root)
  window.scrollTo(0,0)
  const disconnected = maxSize == null
  $('.source').disabled = disconnected
  if (disconnected) {
    root.innerHTML = `<div class="card">${empty('无法读取文件库，请检查本地服务是否在运行。','<button class="primary" id="retry">重新连接</button>','refresh')}</div>`
    root.querySelector('#retry').onclick = refresh
    return
  }
  if (requiresFile && !chat) {
    root.innerHTML = `<div class="card">${empty('请先选择一份聊天记录', '<button class="primary" data-action="switch">选择文件</button>')}</div>`
    return
  }
  root.innerHTML = wait('正在准备' + title + '…')
  const api = (path,opts) => request(path,{signal,...opts})
  const params = history.state?.file === chat?.filename ? history.state?.params || {} : {}
  try {
    // 本地图表库只在首次打开对应视图时加载。
    if (['group','personal','trends'].includes(page)) await import('/static/vendor/chart.umd.js')
    if (page === 'network') await import('/static/vendor/vis-network.min.js')
    if (signal.aborted) return
    await view({root,chat,signal,api,params,go,files,maxSize,select,refresh})
  } catch (e) {
    if (signal.aborted) return
    root.innerHTML = `<div class="card">${empty(e.message,'<button id="retry">重试</button>','refresh')}</div>`
    root.querySelector('button').onclick = render
  }
}

async function select(filename) {
  if (busy) return
  busy = true
  const pending = new AbortController()
  opening = pending
  const cancel = () => pending.abort()
  dialog('打开聊天文件',wait('正在读取并整理聊天记录…') + '<button id="cancel">取消</button>')
  modal.oncancel = cancel
  $('#cancel').onclick = () => modal.close()
  modal.addEventListener('close',cancel,{once:true})
  try {
    const loaded = await request('load',{body:{filename},signal:pending.signal})
    if (!modal.open || pending.signal.aborted) return
    chat = loaded
    busy = false
    go(pages[current()][3] ? current() : 'group')
  } catch (e) {
    if (!pending.signal.aborted) {
      const body = dialog('无法打开文件',`<p class="error">${esc(e.message)}</p><button>重新选择</button>`)
      body.querySelector('button').onclick = () => switcher(files,chat,select)
    }
  } finally {
    busy = false
    opening = null
    modal.removeEventListener('close',cancel)
    if (deferredNavigation) render()
    deferredNavigation = false
  }
}

async function scan() {
  try {
    const data = await request('files')
    files = data.files
    maxSize = data.max_size_mb
    $('#service').textContent = '服务已连接'
    $('#service').className = 'online'
    return true
  } catch (e) {
    $('#service').className = ''
    $('#service').textContent = '服务连接失败'
    showError(e)
    return false
  }
}

async function refresh() {
  if (await scan()) {
    if (chat && !files.some(f=>f.name===chat.filename)) chat = null
    render()
    toast('文件库已更新')
  }
}

async function upload(list) {
  if (!list.length || busy || maxSize == null) return
  busy = true
  menu(false)
  try {
    await importFiles([...list], maxSize, async () => {
      await scan()
      busy = false
      if (deferredNavigation) render()
      else go('files')
      deferredNavigation = false
    },select)
  } finally {
    busy = false
  }
}

function help() {
  dialog('使用指南',`<h3>1　准备聊天记录</h3>
    <p>选择或拖入新版 QQ 导出的 JSON、UTF-8 编码的 TXT 文件。导入会将副本保存到本地服务的 texts 目录，不覆盖同名文件。也可以直接放入该目录，再点「重新扫描」。</p>
    <h3>2　查看分析</h3><p>打开文件后，在群体概览中点击成员查看个人画像，点击热词查看例句。通过右上角切换文件。按 / 可聚焦当前页面的搜索框。</p>
    <h3>3　追踪话题</h3><p>在「热词兴衰」按日、周或月查看升降榜，点击图表选择周期。「话题接力」按共同用词和发言间隔推断话题，点击关键词可回看趋势。</p>
    <h3>4　保存与分享</h3><p>在「报告导出」创建年度回顾，可用 AI 生成年度卡片，也可生成纯数据版。任务会在后台持续运行，完成后可浏览或下载 HTML 报告。报告可能含昵称和聊天内容，分享前请检查。</p>
    <h3>数据与隐私</h3><p>日常分析在本地服务完成。只有主动使用 AI总结时才会向配置的模型服务发送分析数据和聊天样本。</p>`)
}

document.addEventListener('click',e => {
  const action = e.target.closest('[data-action]')?.dataset.action
  if (action === 'switch') switcher(files,chat,select)
  if (action === 'help') { menu(false); help() }
  if (action === 'upload') $('#upload').click()
  if (e.target.closest('#nav a,.brand')) menu(false)
})
$('#menu').onclick = () => menu(true)
$('#scrim').onclick = () => menu(false)
$('.skip').onclick = e => { e.preventDefault(); $('#content').focus() }
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') menu(false)
  if (e.key === '/' && !modal.open && !e.target.matches('input,select,textarea,[contenteditable]')) {
    const input = $('main input[type=search]')
    if (input) { e.preventDefault(); input.focus() }
  }
})
$('#upload').onchange = e => {
  upload(e.target.files)
  e.target.value = ''
}
window.addEventListener('dragover',e => {
  if (!e.dataTransfer.types.includes('Files')) return
  e.preventDefault()
  if (!modal.open && !busy && maxSize != null) $('#drop').hidden = false
})
window.addEventListener('dragleave',e => { if (!e.relatedTarget) $('#drop').hidden = true })
window.addEventListener('drop',e => {
  e.preventDefault()
  $('#drop').hidden = true
  if (!modal.open && !busy) upload(e.dataTransfer.files)
})
// 浏览器前进或后退时，即使在同一页面切换成员或图谱参数，也要恢复该历史记录。
window.addEventListener('popstate',() => {
  if (!busy) return render()
  deferredNavigation = true
  opening?.abort()
})
scan().then(render)
