const key='radar-public-v1'
let raw, prefs=JSON.parse(localStorage.getItem(key)||'{"feedback":{},"topics":null}')
function personalize(){
  const d=structuredClone(raw), bias=new Map()
  for(const x of Object.values(prefs.feedback)){
    bias.set(x.topic,(bias.get(x.topic)||0)+({saved:4,useful:5,hidden:-4}[x.action]||0))
    if(x.action==='saved'&&!d.items.some(i=>i.url===x.url))d.items.push({...x})
  }
  d.items=d.items.filter(x=>{
    x.action=prefs.feedback[x.url]?.action||''
    x.bias=Math.max(-15,Math.min(15,bias.get(x.topic)||0))
    x.score=Math.min(100,x.score+x.bias)
    return x.action==='saved'||(x.action!=='hidden'&&(!prefs.topics||prefs.topics.includes(x.topic)||x.topic==='India policy'))
  }).sort((a,b)=>b.score-a.score)
  d.topics=prefs.topics||raw.topics
  d.alerts=d.items.filter(x=>x.score>=80&&x.related.length&&Date.now()/1000-x.t<86400).slice(0,3).map(x=>({...x,id:x.url,t:x.first}))
  return d
}
async function post(path,x){
  if(path==='/scan')return refresh(true)
  if(path==='/topics')prefs.topics=x.topics
  else if(x.action)prefs.feedback[x.url]={...raw.items.find(i=>i.url===x.url),...x}
  else delete prefs.feedback[x.url]
  try{localStorage.setItem(key,JSON.stringify(prefs))}catch{toast('Browser storage full');return false}
  data=personalize();change('Inbox');return true
}
function settings(){
  panel('Following','<p>Choose from the hourly public searches. India policy stays visible. Preferences and saves live in this browser.</p>'+raw.topics.map((t,i)=>'<p><label><input type="checkbox" value="'+i+'" '+(data.topics.includes(t)?'checked':'')+'> '+esc(t)+'</label></p>').join('')+'<button class="primary" onclick="save()">Apply</button>')
}
async function save(){
  const topics=[...document.querySelectorAll('#panel input:checked')].map(i=>raw.topics[i.value])
  if(await post('/topics',{topics}))$('modal').close()
}
