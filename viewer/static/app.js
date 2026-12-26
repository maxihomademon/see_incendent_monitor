'use strict'
const $ = id => document.getElementById(id)
const els = selector => [...document.querySelectorAll(selector)]
const paths = {
  settings:'M9 3L10 1.8H14L15 5L17 6L20 5.6L22 9L20 11V13L22 15L20 18.4L17 18L15 19L14 22H10L9 19L7 18L4 18.4L2 15L4 13V11L2 9L4 5.6L7 6L9 5ZM16 12A4 4 0 1 1 8 12A4 4 0 1 1 16 12',
  info:'M22 12A10 10 0 1 1 2 12A10 10 0 1 1 22 12M12 11V16M12 7.5V7.6',
  activity:'M2 12H7L10 3L14 21L17 12H22',
  eye:'M2 12Q12 -3 22 12Q12 27 2 12ZM15 12A3 3 0 1 1 9 12A3 3 0 1 1 15 12',
  arrow:'M4 12H20M13 5L20 12L13 19',chevDown:'M6 9L12 15L18 9',right:'M9 6L15 12L9 18',left:'M15 6L9 12L15 18',
  logout:'M10 3H5Q3 3 3 5V19Q3 21 5 21H10M10 12H21M16 7L21 12L16 17',
  exchange:'M3 9H9V15H3ZM15 3H21V9H15ZM15 15H21V21H15ZM9 12H12M15 6H12V18H15',
  pause:'M6 5H9V19H6ZM15 5H18V19H15Z',play:'M6 4L20 12L6 20Z',
  download:'M4 15V19Q4 21 6 21H18Q20 21 20 19V15M12 3V15M7 10L12 15L17 10',
  search:'M18 10.5A7.5 7.5 0 1 1 3 10.5A7.5 7.5 0 1 1 18 10.5M16 16L21 21',
  network:'M9 3H15V8H9ZM2 16H8V21H2ZM16 16H22V21H16ZM5 16V12H19V16M12 8V12',
  road:'M7 3L3 21M17 3L21 21M12 3V6M12 10V13M12 17V21',
  box:'M3 7L12 2L21 7V17L12 22L3 17ZM3 7L12 12L21 7M12 12V22M7.5 4.5L16.5 9.5V13',
  clock:'M22 12A10 10 0 1 1 2 12A10 10 0 1 1 22 12M12 6V12L16 14',
  filters:'M3 7H7M11 7H21M3 17H13M17 17H21M11 7A2 2 0 1 1 7 7A2 2 0 1 1 11 7M17 17A2 2 0 1 1 13 17A2 2 0 1 1 17 17',
  reset:'M3 4V10H9M3.3 10A9 9 0 1 1 4 16',
  down:'M12 3V21M5 14L12 21L19 14',up:'M12 3V21M5 10L12 3L19 10',sort:'M8 20V4L4 8M16 4V20L20 16',
  inbox:'M3 12L7 4H17L21 12V19Q21 20 19 20H5Q3 20 3 19ZM3 12H8L10 15H14L16 12H21',
  x:'M6 6L18 18M6 18L18 6',layers:'M2 7L12 2L22 7L12 12ZM2 12L12 17L22 12M2 17L12 22L22 17',
  alert:'M10.4 4.5Q12 1.6 13.6 4.5L22 18.5Q23 21 20 21H4Q1 21 2 18.5ZM12 9V13M12 16.8V17',
  repeat:'M16 2L20 6L16 10M20 6H7Q3 6 3 10V12M8 22L4 18L8 14M4 18H17Q21 18 21 14V12',
  check:'M22 12A10 10 0 1 1 2 12A10 10 0 1 1 22 12M7.5 12L11 15.5L17 9',
  copy:'M10 8H19Q21 8 21 10V19Q21 21 19 21H10Q8 21 8 19V10Q8 8 10 8ZM15 5V4Q15 3 13 3H5Q3 3 3 5V13Q3 15 5 15',
  camera:'M2 7L16 3L21 12L7 16ZM16 3L22 4L21 12M11 15L13 20H20M21 17V22',
  server:'M3 4H21V11H3ZM3 14H21V21H3ZM7 7.5H8M7 17.5H8M16 7.5H17M16 17.5H17',
  gate:'M3 21V12H8V21M2 21H10M3 12L19 3L21 7L8 14M9 9L11 12M14 6L16 9'
}
const icon = name => '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="' + paths[name] + '"/></svg>'
els('[data-icon]').forEach(el => {el.outerHTML = icon(el.dataset.icon)})
const escapeText = text => String(text ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const num = n => n.toLocaleString('ru-RU')
const date = ms => new Date(ms).toLocaleDateString('ru-RU')
const time = ms => new Date(ms).toLocaleTimeString('ru-RU',{hour12:false})
const fullTime = ms => ms ? date(ms)+' · '+time(ms) : '—'
const setText = (id,text) => {$(id).textContent = text}
const kinds = {problem:'Ошибка',repeat:'Повтор',recovery:'Восстановление',unknown:'Без статуса'}
const metrics = {all:['Все сообщения','layers'],problem:['Ошибки','alert'],repeat:['Повторы','repeat'],recovery:['Восстановления','check']}
const streams = {document:'Документ D5',technical:'Техническое',unknown:'Не распознано'}
const states = {unconfigured:'RabbitMQ не настроен',connected:'RabbitMQ подключён',retry:'Нет связи с RabbitMQ',connecting:'Подключение…',stopped:'Приём остановлен'}
const selectKeys = ['cnpl','lane','equipment','hours','stream']
let current, broker, kind='all', order='received', direction='desc', page=1, frozen=null, paused=false
let inFlight, searchTimer, toastTimer, detailId, signature='', active=false
$('timezone').textContent=Intl.DateTimeFormat().resolvedOptions().timeZone || 'местное время'

let activeView=location.hash==='#active', selectedLane=null, incidentPage=1, incidentData=null
let lanesRendered='', incidentsRendered=''

function resetIncidents(){
  selectedLane=incidentData=null
  incidentPage=1
  lanesRendered=incidentsRendered=''
  $('laneSearch').value=''
  for(const name of ['laneList','activeLane','incidentList','laneTitle','laneTotal','activeTotal'])$(name).replaceChildren()
  $('noIncidents').hidden=$('activePager').hidden=$('activeTotal').hidden=true
}
function showView(){
  $('listPage').classList.toggle('showActive',activeView)
  $('journalPanel').hidden=$('pause').hidden=$('download').hidden=$('zoneNote').hidden=activeView
  $('activePanel').hidden=$('activeNote').hidden=!activeView
  setText('pageTitle',activeView?'Активные ошибки':'Журнал сообщений')
  setText('cancelBrokerLabel',activeView?'К активным ошибкам':'К журналу')
  for(const id of ['tabJournal','tabActive']){
    const selected=(id==='tabActive')===activeView
    $(id).setAttribute('aria-selected',String(selected))
    $(id).tabIndex=selected?0:-1
  }
}
function selectView(next){
  if(next===activeView)return
  activeView=next
  clearTimeout(searchTimer)
  if(next&&incidentData===null&&$('lane').value&&current){
    const lane=$('lane').value, cnpl=$('cnpl').value
    selectedLane={lane,cnpl:cnpl||null}
  }
  $('banner').hidden=true
  setText('refresh','Обновление…')
  showView()
  refresh()
}
$('tabActive').onclick=()=>{location.hash='active'}
$('tabJournal').onclick=()=>{location.hash='journal'}
window.addEventListener('hashchange',()=>selectView(location.hash==='#active'))
$('viewTabs').onkeydown=ev=>{
  if(!['ArrowLeft','ArrowRight','Home','End'].includes(ev.key))return
  ev.preventDefault()
  const toActive=ev.key==='End'||(ev.key!=='Home'&&!activeView)
  const tab=$(toActive?'tabActive':'tabJournal')
  tab.focus()
  tab.click()
}
function incidentParams(){
  const p=new URLSearchParams({page:incidentPage})
  if(selectedLane){
    p.set('lane',selectedLane.lane)
    if(selectedLane.cnpl!==null)p.set('cnpl',selectedLane.cnpl)
  }
  return p
}
function laneText(lane){
  if(!lane)return 'Все полосы'
  return lane.lane?'Полоса '+lane.lane:lane.cnpl?'Без номера':'Без полосы'
}
function selectLane(lane){
  selectedLane=lane?{lane:lane.lane,cnpl:lane.cnpl}:null
  incidentPage=1
  $('incidentList').replaceChildren()
  incidentsRendered=''
  $('noIncidents').hidden=$('activePager').hidden=true
  setText('laneTitle',laneText(selectedLane))
  setText('laneTotal','…')
  updateLanes()
  refresh()
}
function counter(id,value){
  $(id).hidden=false
  $(id).classList.toggle('raised',value>0)
  setText(id,num(value))
}
function updateLanes(){
  if(!incidentData)return
  const filter=$('laneSearch').value.trim().toLowerCase()
  const {lanes,active_total}=incidentData
  const key=JSON.stringify([lanes,active_total,selectedLane,filter])
  if(key===lanesRendered)return
  lanesRendered=key
  const selected=selectedLane?lanes.findIndex(l=>l.lane===selectedLane.lane&&l.cnpl===selectedLane.cnpl):-1
  let choices=[],buttons=[]
  for(let i=-1;i<lanes.length;i++){
    const l=lanes[i],name=laneText(l),coord=l?.cnpl?'CNPL '+l.cnpl:'',count=l?.count??active_total
    const caption=name+(coord?' · '+coord:'')
    choices.push(new Option(caption+' ('+num(count)+')',String(i),false,i===selected))
    if(l&&filter&&!caption.toLowerCase().includes(filter))continue
    buttons.push('<button class="laneChoice" data-lane="'+i+'" aria-pressed="'+(i===selected)+'">'+icon(l?'road':'layers')+
      '<span class="laneName">'+escapeText(name)+(coord?'<small>'+escapeText(coord)+'</small>':'')+'</span>'+
      '<span class="laneCount'+(count?' raised':'')+'">'+num(count)+'</span></button>')
  }
  if(filter&&buttons.length===1)buttons.push('<p class="laneNone">Полоса не найдена</p>')
  const focused=document.activeElement?.dataset.lane
  $('laneList').innerHTML=buttons.join('')
  if(focused!==undefined)$('laneList').querySelector('[data-lane="'+focused+'"]')?.focus({preventScroll:true})
  $('activeLane').replaceChildren(...choices)
}
$('laneSearch').oninput=updateLanes
$('laneList').onclick=ev=>{
  const button=ev.target.closest('[data-lane]')
  if(button)selectLane(incidentData.lanes[Number(button.dataset.lane)])
}
$('activeLane').onchange=()=>selectLane(incidentData.lanes[Number($('activeLane').value)])
function incidentRow(e){
  const count=e.count>1?'<span class="hitCount" aria-label="Получено сообщений: '+e.count+'" title="Получено с начала ошибки, включая первое сообщение">'+icon('repeat')+'×'+num(e.count)+'</span>':''
  return '<div class="incident"><div class="incidentText"><div class="rowHead"><span class="code">'+escapeText(e.code)+
    '</span><span class="badge problem">Ошибка</span>'+count+'</div><div class="desc">"'+escapeText(e.description)+'"</div></div>'+
    '<button class="plain" data-incident="'+e.id+'" aria-label="Копировать код и текст" title="Копировать код и текст">'+icon('copy')+'</button></div>'
}
$('incidentList').onclick=ev=>{
  const button=ev.target.closest('[data-incident]')
  if(button)copy(line(incidentData.items.find(e=>e.id===Number(button.dataset.incident))))
}
function liveStatus(online){
  $('liveState').className=online?'live online':'live'
  setText('liveText',online?'Обновляется':'Нет обновлений')
}
function renderIncidents(d){
  incidentData=d
  incidentPage=d.page
  if(selectedLane){
    const matching=d.lanes.filter(l=>l.lane===selectedLane.lane&&(selectedLane.cnpl===null||selectedLane.cnpl===l.cnpl))
    if(selectedLane.cnpl===null&&matching.length===1)selectedLane={lane:matching[0].lane,cnpl:matching[0].cnpl}
    else if(!matching.length||selectedLane.cnpl===null)d.lanes.unshift({...selectedLane,count:d.total})
  }
  updateLanes()
  setText('laneTitle',laneText(selectedLane))
  counter('laneTotal',d.total)
  const online=d.broker.state==='connected'
  liveStatus(online)
  const key=d.items.map(e=>e.id).join(',')
  if(incidentsRendered!==key){
    $('incidentList').innerHTML=d.items.map(incidentRow).join('')
    incidentsRendered=key
  }
  $('noIncidents').hidden=!!d.total
  if(!d.total){
    const waiting=!online||!d.lanes.length
    $('noIncidents').classList.toggle('waiting',waiting)
    $('activeArt').innerHTML=icon(waiting?'inbox':'check')
    setText('noIncidentsTitle',!online?'Нет связи с источником':waiting?'Ожидаем сообщения':'Активных ошибок нет')
    setText('noIncidentsInfo',!online?'Проверьте подключение к RabbitMQ.':waiting?'Полосы появятся после получения первых оповещений.':selectedLane?'На выбранной полосе нет открытых ошибок.':'В полученных сообщениях нет открытых ошибок.')
  }
  $('activePager').hidden=d.total<=d.limit
  $('previousActive').disabled=d.page<=1
  $('nextActive').disabled=d.page*d.limit>=d.total
  setText('activeRange',num((d.page-1)*d.limit+1)+'–'+num(Math.min(d.page*d.limit,d.total))+' из '+num(d.total))
  setText('refresh',online?'Обновлено в '+time(d.now)+' · каждые 3 с':'Показано последнее известное состояние')
}
function turnActive(step){
  incidentPage+=step
  refresh()
  document.querySelector('.incidentPanel').scrollIntoView()
}
$('previousActive').onclick=()=>turnActive(-1)
$('nextActive').onclick=()=>turnActive(1)

function toast(text){
  clearTimeout(toastTimer)
  const box=$('toaster')
  ;($('drawer').open ? $('drawer') : document.body).append(box)
  box.hidden=false
  box.textContent=text
  toastTimer=setTimeout(()=>{box.hidden=true},2600)
}

async function copy(text){
  try{
    await navigator.clipboard.writeText(text)
  }catch{
    const field=document.createElement('textarea')
    field.value=text
    field.className='sr'
    const focused=document.activeElement
    ;($('drawer').open ? $('drawer') : document.body).append(field)
    field.select()
    let ok=false
    try{ok=document.execCommand('copy')}catch{}
    field.remove()
    focused?.focus({preventScroll:true})
    if(!ok){toast('Выделите текст и нажмите Ctrl+C');return}
  }
  toast('Скопировано')
}

async function api(url,body,signal){
  const options=body===undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json','X-Rutoll-Messages':'1'},body:JSON.stringify(body)}
  const response=await fetch('/api/'+url,{...options,signal})
  const data=await response.json().catch(()=>({}))
  if(!response.ok){
    if(response.status===401 && url!=='login') loginScreen()
    throw Error(typeof data.detail==='string' ? data.detail : 'Ошибка запроса ('+response.status+')')
  }
  return data
}

function loginScreen(message=''){
  active=false
  resetIncidents()
  $('viewTabs').hidden=true
  hideSettings()
  $('listPage').hidden=true
  inFlight?.abort()
  clearTimeout(searchTimer)
  detailId=null
  current=broker=frozen=null
  paused=false
  signature=''
  $('drawer').close()
  $('journal').hidden=$('startup').hidden=true
  $('auth').hidden=false
  $('loginForm').reset()
  $('password').type='password'
  $('loginError').hidden=!message
  setText('loginError',message)
  for(const name of ['rows','metrics','details','exchange','vhost','accountName','banner','counter','pages']) $(name).replaceChildren()
  for(const name of ['cnpl','lane','equipment']) $(name).options.length=1
  resetFilters()
  $('username').focus()
}
function enter(user){
  active=true
  $('startup').hidden=$('auth').hidden=true
  $('password').value=''
  $('journal').hidden=false
  setText('accountName',user)
  setText('avatar',user.slice(0,1).toUpperCase())
  buildMetrics()
  refresh()
}
$('reveal').onclick=()=>{
  const visible=$('password').type==='text'
  $('password').type=visible ? 'password':'text'
  $('reveal').setAttribute('aria-label', visible ? 'Показать пароль':'Скрыть пароль')
}
$('loginForm').onsubmit=async event=>{
  event.preventDefault()
  $('enter').disabled=true
  $('loginError').hidden=true
  try{
    const result=await api('login',{username:$('username').value,password:$('password').value})
    enter(result.user)
  }catch(e){
    $('loginError').hidden=false
    setText('loginError',e.message)
  }finally{$('enter').disabled=false}
}
function accountMenu(show){
  $('accountMenu').hidden=!show
  $('accountButton').setAttribute('aria-expanded',String(show))
}
$('accountButton').onclick=()=>accountMenu($('accountMenu').hidden)
document.addEventListener('click',event=>{if(!event.target.closest('.account')) accountMenu(false)})
document.addEventListener('keydown',event=>{if(event.key==='Escape') accountMenu(false)})
$('exit').onclick=async()=>{
  accountMenu(false)
  try{await api('logout',{});loginScreen()}catch{toast('Не удалось выйти. Повторите ещё раз.')}
}

function spark(data,key){
  const limit=Math.max(...data,1)
  const points=data.map((n,i)=>[i*4,+(37-33*n/limit).toFixed(1)])
  let line='M'+points[0]
  for(let i=1;i<points.length;i++){
    const [x,y]=points[i]
    line+='C'+[x-2,points[i-1][1],x-2,y,x,y]
  }
  return '<svg class="spark" viewBox="0 0 124 40" preserveAspectRatio="none" aria-hidden="true">'+
   '<defs><linearGradient id="spark'+key+'" x1="0" x2="0" y1="0" y2="1"><stop stop-color="currentColor" stop-opacity=".19"/><stop offset="1" stop-color="currentColor" stop-opacity=".01"/></linearGradient></defs>'+
   '<path d="'+line+'V40H0Z" fill="url(#spark'+key+')"/><path d="'+line+'" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>'
}
function buildMetrics(){
  $('metrics').innerHTML=Object.entries(metrics).map(([key,[name,img]])=>
    '<button class="metric '+key+'" data-kind="'+key+'" id="metric-'+key+'"><span class="caption"><span class="metricIcon">'+icon(img)+'</span>'+name+'</span><strong>—</strong><span class="graph"></span></button>').join('')
}
function summary(d){
  for(const key of Object.keys(metrics)){
    const card=$('metric-'+key)
    card.setAttribute('aria-pressed',String(kind===key))
    card.querySelector('strong').textContent=num(d.counts[key])
    const plot=card.querySelector('.graph')
    if(plot.dataset.values!==String(d.series[key])){
      plot.dataset.values=d.series[key]
      plot.innerHTML=spark(d.series[key],key)
    }
    card.title=metrics[key][0]+' за выбранный период'
  }
}
function equipIcon(e){
  const name=(e.equipment+' '+e.role).toLowerCase()
  if(/камер|camera|camtrx/.test(name))return 'camera'
  if(/шлагбаум|barrier/.test(name))return 'gate'
  if(/server|controller|контроллер|сервер|компьютер/.test(name))return 'server'
  if(/коммутатор|switch|router|сеть/.test(name))return 'network'
  return 'box'
}
const line=e=>e.code+' "'+e.description+'"'
function message(e){
  const pos=e.description.indexOf(';')
  const description=pos>0 && pos<160 ? '<b>'+escapeText(e.description.slice(0,pos))+'</b>'+escapeText(e.description.slice(pos)) : escapeText(e.description)
  return '<div class="rowHead"><span class="code">'+escapeText(e.code)+'</span>'+
   '<span class="badge '+e.kind+'">'+kinds[e.kind]+'</span>'+
   (e.notes.length ? '<span class="indicator" title="'+escapeText(e.notes.join(' '))+'">'+icon('alert')+'Проверить</span>':'')+
   '</div><div class="desc">"'+description+'"</div>'
}
function renderRow(e){
  return '<tr tabindex="0" data-id="'+e.id+'"><td><div class="time">'+time(e.received)+'</div><div class="date">'+date(e.received)+'</div></td>'+
    '<td><span class="cnplText">'+escapeText(e.cnpl || '—')+'</span></td>'+
    '<td><span class="laneChip">'+escapeText(e.lane || '—')+'</span></td>'+
    '<td><div class="equip"><div class="equipIcon">'+icon(equipIcon(e))+'</div><div><b>'+escapeText(e.equipment || 'Не определено')+'</b><div class="sub">'+escapeText(e.address)+'</div></div></div></td>'+
    '<td>'+message(e)+'</td><td><div class="actionsCell"><button class="plain" data-copy title="Копировать код и текст" aria-label="Копировать код и текст">'+icon('copy')+'</button>'+
    '<button class="plain" title="Открыть сообщение" aria-label="Открыть сообщение">'+icon('right')+'</button></div></td></tr>'
}
function list(d){
  const ids=d.items.map(e=>e.id).join(',')
  if(signature!==ids){
    $('rows').innerHTML=d.items.map(renderRow).join('')
    signature=ids
  }
  $('empty').hidden=!!d.total
  $('download').disabled=!d.total
  if(!d.total){
    const filters=kind!=='all'||$('issues').checked||$('query').value||selectKeys.some(k=>k==='hours' ? $(k).value!=='168':$(k).value)
    const online=d.broker.state==='connected'
    setText('emptyTitle',filters?'Совпадений нет':paused?'Список на паузе':online?'Ожидаем сообщения':'Сообщений пока нет')
    setText('emptyHelp',filters?'Попробуйте изменить период или параметры поиска.':paused?'Возобновите обновление списка, чтобы увидеть новые сообщения.':online?'Здесь появятся новые сообщения из exchange. История рабочих очередей не загружается.':'Откройте параметры RabbitMQ и проверьте состояние подключения.')
    $('emptyButton').hidden=!filters && !paused && online
    setText('emptyButton',filters?'Сбросить фильтры':paused?'Продолжить':'Подключение')
    $('emptyButton').onclick=filters ? resetFilters : paused ? togglePause : connectionDetails
  }
}
function options(choices){
  for(const [key,values] of Object.entries(choices)){
    const select=$(key), value=select.value
    if(value&&!values.includes(value))values.push(value)
    if(select.length!==values.length+1||values.some((v,i)=>select.options[i+1].value!==v)){
      select.length=1
      for(const v of values)select.add(new Option(key==='lane'?'Полоса '+v:v,v))
      select.value=value
    }
  }
  for(const key of selectKeys){
    const select=$(key)
    select.parentNode.classList.toggle('chosen',key==='hours'?select.value!=='168':!!select.value)
    select.title=select.selectedOptions[0].text
  }
  $('more').classList.toggle('active',!!$('stream').value||$('issues').checked||kind==='unknown')
}
function sorting(){
  const arrow=direction==='asc'?'up':'down'
  $('mobileSort').value=order
  $('mobileDirection').innerHTML=icon(arrow)
  for(const button of els('[data-sort]')){
    const selected=button.dataset.sort===order
    button.classList.toggle('active',selected)
    button.parentNode.setAttribute('aria-sort',selected?(direction==='asc'?'ascending':'descending'):'none')
    if(!button.dataset.name)button.dataset.name=button.textContent
    button.innerHTML=button.dataset.name+icon(selected?arrow:'sort')
  }
}
function pagination(d){
  const limit=Number($('limit').value), pages=Math.max(1,Math.ceil(d.total/limit)), start=(page-1)*limit
  setText('counter',d.total ? num(start+1)+'–'+num(start+d.items.length)+' из '+num(d.total) : '0 сообщений')
  const go=(n,label,desc)=>'<button data-page="'+n+'" aria-label="'+desc+'"'+(n<1||n>pages?' disabled':'')+(n===page?' aria-current="page"':'')+'>'+label+'</button>'
  let nav=go(page-1,icon('left'),'Назад'), previous=0
  for(let n=1;n<=pages;n++){
    if(n===1||n===pages||Math.abs(n-page)<=1||pages<=5){
      if(n>previous+1)nav+='<span>…</span>'
      nav+=go(n,n,'Страница '+n)
      previous=n
    }
  }
  nav+=go(page+1,icon('right'),'Вперёд')
  if($('pages').dataset.state!==page+'/'+pages){
    $('pages').dataset.state=page+'/'+pages
    $('pages').innerHTML=nav
  }
}
const connectionClass=b=>'connection '+(b.state==='connected'?'online':b.state==='retry'?'disconnected':'')
function status(b){
  broker=b
  $('connection').className=connectionClass(b)
  setText('connectText',states[b.state])
  setText('exchange',b.exchange)
  setText('vhost',b.vhost)
  const note=$('banner')
  const notices=[]
  if(b.hint)notices.push(escapeText(b.hint)+' <button id="manage">Подключение</button>')
  if(frozen&&!activeView){
    const count=Math.max(0,current.latest_id-frozen.snapshot)
    notices.push((paused?'Список на паузе':'Список зафиксирован для просмотра страниц')+' с '+time(frozen.until)+'. Новых сообщений во всём журнале — '+num(count)+'. <button id="unfreeze">К новым сообщениям</button>')
  }
  note.hidden=!notices.length
  note.innerHTML=notices.join('<br>')
  if($('manage'))$('manage').onclick=connectionDetails
  if($('unfreeze'))$('unfreeze').onclick=unfreeze
  $('pause').classList.toggle('subtle',paused)
  $('pause').innerHTML=paused ? icon('play')+'Продолжить' : icon('pause')+'Пауза'
  $('pause').title=paused?'Возобновить обновление списка':'Приостановить обновление списка, сохранив приём сообщений'
  if(detailId==='connection'&&$('drawer').open&&$('details').dataset.broker!==JSON.stringify(b))connectionDetails()
}
function filters(){
  const params=new URLSearchParams({q:$('query').value.trim(),kind,issues:$('issues').checked,sort:order,direction,page,limit:$('limit').value,...frozen})
  for(const k of selectKeys)params.set(k,$(k).value)
  return params
}
async function refresh(){
  if(!active||editing)return
  inFlight?.abort()
  const controller=inFlight=new AbortController()
  const timer=setTimeout(()=>controller.abort('timeout'),12000)
  try{
    const url=activeView?'active?'+incidentParams():'messages?'+filters()
    const d=await api(url,undefined,controller.signal)
    if(controller!==inFlight||!active)return
    if(editing)return
    if(!d.broker.configured){
      broker=d.broker
      $('connection').className='connection'
      setText('connectText',states.unconfigured)
      showSettings()
      return
    }
    $('listPage').hidden=$('viewTabs').hidden=false
    showView()
    if(broker&&broker.source!==d.broker.source){
      broker=d.broker
      resetIncidents()
      paused=false
      frozen=null
      resetFilters()
      return
    }
    counter('activeTotal',d.active_total)
    if(activeView){
      renderIncidents(d)
      status(d.broker)
      return
    }
    current=d
    page=d.page
    if(!paused&&page===1&&frozen){frozen=null;refresh();return}
    options(d.choices)
    summary(d)
    list(d)
    sorting()
    pagination(d)
    status(d.broker)
    setText('refresh',frozen?'Список на '+fullTime(frozen.until):'Обновлено в '+time(d.now)+' · каждые 3 с')
    setText('pending',d.counts.unknown?'Без статуса — '+num(d.counts.unknown):'')
  }catch(e){
    if(controller===inFlight&&active){
      $('banner').hidden=false
      setText('banner','Не удалось обновить журнал. Повторяем подключение…')
      $('connection').className='connection disconnected'
      setText('connectText','Нет связи с журналом')
      if(activeView){liveStatus(false);setText('refresh','Не удалось получить текущее состояние')}
    }
  }finally{
    clearTimeout(timer)
    if(controller===inFlight)inFlight=null
  }
}
function change(){
  clearTimeout(searchTimer)
  page=1
  if(!paused)frozen=null
  refresh()
}
function resetFilters(){
  for(const k of selectKeys)$(k).value=k==='hours'?'168':''
  $('query').value=''
  $('issues').checked=$('unknown').checked=false
  kind='all'
  order='received'
  direction='desc'
  delete $('pages').dataset.state
  change()
}
function freeze(){
  if(!frozen&&current)frozen={until:current.now,snapshot:current.snapshot}
}
function unfreeze(){paused=false;change()}
function togglePause(){
  if(paused){unfreeze();return}
  if(!current)return
  freeze()
  paused=true
  refresh()
}
function sortBy(key){
  direction=key===order ? (direction==='asc'?'desc':'asc') : (key==='received'?'desc':'asc')
  order=key
  change()
}
$('pause').onclick=togglePause
$('reset').onclick=resetFilters
$('query').oninput=()=>{clearTimeout(searchTimer);searchTimer=setTimeout(change,250)}
for(const k of [...selectKeys,'issues','limit'])$(k).onchange=change
$('unknown').onchange=()=>{kind=$('unknown').checked?'unknown':'all';change()}
$('metrics').onclick=event=>{
  const button=event.target.closest('button')
  if(!button)return
  kind=kind===button.dataset.kind?'all':button.dataset.kind
  $('unknown').checked=false
  change()
}
$('more').onclick=()=>{
  $('extra').hidden=!$('extra').hidden
  $('more').setAttribute('aria-expanded',String(!$('extra').hidden))
}
for(const button of els('[data-sort]'))button.onclick=()=>sortBy(button.dataset.sort)
$('mobileSort').onchange=()=>sortBy($('mobileSort').value)
$('mobileDirection').onclick=()=>sortBy(order)
$('pages').onclick=event=>{
  const btn=event.target.closest('[data-page]')
  if(!btn||btn.disabled||Number(btn.dataset.page)===page)return
  page=Number(btn.dataset.page)
  if(page>1)freeze()
  else if(!paused)frozen=null
  refresh()
  document.querySelector('.panel').scrollIntoView()
}
$('download').onclick=()=>{
  const params=filters()
  if(current){params.set('until',current.now);params.set('snapshot',current.snapshot)}
  const link=document.createElement('a')
  link.download='rutoll-messages.csv'
  link.href='/api/export.csv?'+params
  link.click()
}

const fields=values=>'<dl>'+values.map(([label,value,mono])=>'<div><dt>'+label+'</dt><dd'+(mono?' class="mono"':'')+'>'+escapeText(value||'—')+'</dd></div>').join('')+'</dl>'
function show(title,html){
  setText('dialogTitle',title)
  $('details').innerHTML=html
  if(!$('drawer').open){
    $('drawer').showModal()
    $('drawer').scrollTop=0
  }
}
function connectionDetails(){
  const b=broker
  if(!b||editing)return
  const stop=b.state!=='stopped'
  detailId='connection'
  $('details').dataset.broker=JSON.stringify(b)
  show('Подключение к RabbitMQ',
    '<div class="'+connectionClass(b)+'"><span class="dot"></span>'+states[b.state]+'</div>'+
    (b.hint?'<div class="notice">'+escapeText(b.hint)+'</div>':'')+
    fields([['Сервер',b.host+':'+b.port,true],['Логин',b.login,true],['TLS',b.tls?'Включён':'Выключен'],['Виртуальный хост',b.vhost,true],['Exchange',b.exchange,true],['Ключ привязки',b.binding,true],
      ['Временная очередь',b.queue,true],['Подключён с',fullTime(b.since)],['Принято за запуск',num(b.received)],['Последнее',fullTime(b.last)]])+
    '<p class="info">Временная очередь получает копии новых публикаций. После отключения она удаляется. Журнал хранит до 10 000 сообщений за 7 дней в пределах 64 МиБ данных.</p>'+
    '<div class="notice">Привязка # принимает все ключи. При mandatory=true отправитель может считать публикацию доставленной, даже если её принял только журнал. Доставку в рабочую очередь проверяйте отдельно.</div>'+
    '<p class="info">Остановка приёма действует для всех пользователей до возобновления или перезапуска контейнера. Кнопка «Пауза» в журнале замораживает только список.</p>'+
    '<div class="brokerButtons"><button id="brokerChange" class="btn">'+icon('settings')+'Настройки</button><button class="btn '+(stop?'':'primary')+'" id="listen">'+(stop?icon('pause')+'Остановить приём':icon('play')+'Возобновить приём')+'</button></div>')
  $('brokerChange').onclick=showSettings
  $('listen').onclick=async()=>{
    $('listen').disabled=true
    try{await api('listen',{enabled:!stop});refresh()}catch(e){if($('listen'))$('listen').disabled=false;toast(e.message)}
  }
}
$('connection').onclick=connectionDetails
async function openMessage(id){
  detailId=id
  show('Сообщение','Загрузка…')
  try{
    const e=await api('messages/'+id)
    if(!active||detailId!==id||!$('drawer').open)return
    const notes=e.notes.length ? '<div class="notice"><b>Замечания к сообщению</b><ul>'+e.notes.map(v=>'<li>'+escapeText(v)+'</li>').join('')+'</ul></div>':
      '<div class="notice good">Базовая проверка полей пройдена.</div>'
    let raw=e.raw
    try{raw=JSON.stringify(JSON.parse(raw),null,2)}catch{}
    show('Сообщение',message(e)+'<button id="copyMessage" class="btn">'+icon('copy')+'Копировать код и текст</button>'+notes+
      fields([['Принято',fullTime(e.received)],['Время события',fullTime(e.happened)],['C.N.P.L.',e.cnpl,true],['Полоса',e.lane],['Участок',e.section],
        ['Оборудование',e.equipment],['Адрес',e.address,true],['device_id',e.device,true],['Формат',streams[e.stream]],['Важность',e.severity],['Причина',e.reason],
        ['Routing key',e.route,true],['event_ref',e.ref,true],['Message ID',e.mid,true],['Размер',num(e.size)+' байт']])+
      '<div class="smallHeader"><h3>'+(e.truncated?'Фрагмент тела':'Тело сообщения')+'</h3><button class="btn" id="copyRaw">'+icon('copy')+'Копировать</button></div><pre>'+escapeText(raw)+'</pre>')
    $('copyMessage').onclick=()=>copy(line(e))
    $('copyRaw').onclick=()=>copy(e.raw)
  }catch(e){if(active&&detailId===id)show('Сообщение',escapeText(e.message))}
}
$('rows').onclick=event=>{
  const tr=event.target.closest('tr')
  if(!tr)return
  const id=Number(tr.dataset.id)
  if(event.target.closest('[data-copy]'))copy(line(current.items.find(e=>e.id===id)))
  else if(!window.getSelection().toString())openMessage(id)
}
$('rows').onkeydown=event=>{if(event.key==='Enter'&&event.target.matches('tr')) openMessage(Number(event.target.dataset.id))}
$('close').onclick=()=>$('drawer').close()
$('drawer').onclick=event=>{if(event.target===$('drawer')&&event.clientX<$('drawer').getBoundingClientRect().left)$('drawer').close()}
$('drawer').onclose=()=>{detailId=null;delete $('details').dataset.broker;$('details').replaceChildren()}
let editing=false, changing=false
function revealBroker(show){
  $('brokerPassword').type=show?'text':'password'
  $('brokerReveal').setAttribute('aria-label',show?'Скрыть пароль':'Показать пароль')
}
function brokerValues(){
  return {host:$('brokerHost').value.trim(),port:Number($('brokerPort').value),login:$('brokerLogin').value.trim(),
    password:$('brokerPassword').value,exchange:$('brokerExchange').value.trim(),vhost:$('brokerVhost').value.trim(),tls:$('brokerTls').checked}
}
function setPasswordMode(){
  const v=brokerValues()
  const keep=broker?.configured&&v.host===broker.host&&v.port===broker.port&&v.login===broker.login&&v.tls===broker.tls
  $('brokerPassword').required=!keep
  $('brokerPassword').placeholder=keep?'Оставить текущий пароль':'Введите пароль'
}
function brokerNotice(msg,level=''){
  $('brokerResult').hidden=!msg
  $('brokerResult').className='brokerResult '+level
  setText('brokerResult',msg)
}
function showSettings(){
  if(!broker||editing)return
  $('drawer').close()
  editing=true
  inFlight?.abort()
  $('listPage').hidden=$('viewTabs').hidden=true
  $('settingsPage').hidden=false
  $('cancelBroker').hidden=!broker.configured
  $('brokerHost').value=broker.host
  $('brokerPort').value=broker.port
  $('brokerLogin').value=broker.login
  $('brokerVhost').value=broker.vhost
  $('brokerExchange').value=broker.exchange
  $('brokerTls').checked=broker.tls
  $('brokerPassword').value=''
  revealBroker(false)
  brokerNotice('')
  setPasswordMode()
  window.scrollTo(0,0)
  $('brokerHost').focus({preventScroll:true})
}
function hideSettings(){
  editing=false
  $('settingsPage').hidden=true
  $('brokerForm').reset()
  revealBroker(false)
  brokerNotice('')
}
$('brokerForm').oninput=()=>{setPasswordMode();brokerNotice('')}
$('brokerReveal').onclick=()=>revealBroker($('brokerPassword').type==='password')
$('brokerTls').onchange=()=>{
  const port=$('brokerPort')
  if($('brokerTls').checked&&port.value==='5672')port.value='5671'
  else if(!$('brokerTls').checked&&port.value==='5671')port.value='5672'
  setPasswordMode()
}
$('editBroker').onclick=showSettings
$('cancelBroker').onclick=()=>{if(!changing){hideSettings();refresh()}}
$('brokerForm').onsubmit=async ev=>{
  ev.preventDefault()
  if(changing||!active)return
  const save=ev.submitter===$('saveBroker')
  changing=true
  const values=brokerValues()
  const controls=els('#brokerForm button,#brokerForm input,#cancelBroker')
  controls.forEach(el=>{el.disabled=true})
  brokerNotice(save?'Проверяем настройки и подключаемся…':'Проверяем соединение и доступ к exchange…')
  try{
    const result=await api(save?'broker':'broker/test',values)
    if(!active)return
    if(save){
      const changed=broker.source!==result.source
      broker=result
      hideSettings()
      if(changed){
        resetIncidents()
        current=null
        frozen=null
        paused=false
        signature=''
        $('rows').replaceChildren()
        resetFilters()
      }else refresh()
      toast('Настройки RabbitMQ сохранены')
    }else{
      brokerNotice('Соединение установлено. Vhost и exchange доступны. Для приёма сообщений сохраните настройки.','good')
    }
  }catch(e){
    if(active)brokerNotice(e.message,'bad')
  }finally{
    changing=false
    controls.forEach(el=>{el.disabled=false})
  }
}

const poll=()=>{if(active&&!document.hidden&&!inFlight)refresh()}
setInterval(poll,3000)
document.addEventListener('visibilitychange',poll)
api('status').then(data=>enter(data.user)).catch(()=>{if($('auth').hidden)loginScreen('Нет связи с сервером журнала.')})
