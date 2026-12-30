import time,json,re,sqlite3,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from sources import jobs,collect
from tempfile import TemporaryDirectory
from shutil import copyfile
tmp=TemporaryDirectory()
DB=Path(tmp.name)/'public.db'
def now(): return int(time.time())

@contextmanager
def db():
    c=sqlite3.connect(DB,timeout=20)
    c.row_factory=sqlite3.Row
    try:
        with c: yield c
    finally: c.close()

def init():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS config(k TEXT PRIMARY KEY,v TEXT);
        CREATE TABLE IF NOT EXISTS items(url TEXT, source TEXT,topic TEXT,title TEXT,t INTEGER,body TEXT,first INTEGER,PRIMARY KEY(url,topic));
        CREATE TABLE IF NOT EXISTS feedback(url TEXT PRIMARY KEY,topic TEXT,action TEXT);
        CREATE TABLE IF NOT EXISTS alerts(id TEXT PRIMARY KEY,title TEXT,t INTEGER,url TEXT);
        CREATE TABLE IF NOT EXISTS notes(url TEXT PRIMARY KEY,note TEXT);
        """)
        put(c,'defaults',1)
        if not read(c,'topics'):
            put(c,'topics',['AI agents','open source','India hackathon','India startup','developer tools'])

def put(c,k,v): c.execute('replace into config values(?,?)',(k,json.dumps(v)))
def read(c,k,default=None):
    r=c.execute('select v from config where k=?',(k,)).fetchone()
    return json.loads(r[0]) if r else default

def words(s):
    return set(re.findall(r'[a-z][a-z0-9]{3,}',s.lower()))-set('this that your about using with from what when have will just more they their build into news show india startup open source developer tools agents next wave indian startups year predictions agent first best free software than made make only over most work some here like world launches launch'.split())

def rank(c):
    topics=read(c,'topics')+['India policy']
    reactions={r['url']:r['action'] for r in c.execute('select * from feedback')}
    notes=dict(c.execute('select url,note from notes'))
    bias=dict(c.execute("select topic,sum(case action when 'saved' then 4 when 'useful' then 5 else -4 end) from feedback group by topic"))
    rows=[dict(r) for r in c.execute('select * from items where t>? order by t desc limit 3500',(now()-14*86400,))]
    index={}
    for i,x in enumerate(rows):
        for token in words(x['title']): index.setdefault(token,set()).add(i)
    seen=set()
    out=[]
    for x in rows:
        url=x['url']
        action=reactions.get(url,'')
        if x['topic'] not in topics and action!='saved': continue
        if action=='hidden' or url in seen: continue
        seen.add(url)
        tokens=words(x['title'])-words(x['topic'])
        if x['source']=='Google News': x['body']=''
        related={}
        counts={}
        for k in tokens:
            for i in index[k]: counts[i]=counts.get(i,0)+1
        for i in sorted(counts,key=counts.get,reverse=True):
            y=rows[i]
            overlap=tokens & words(y['title'])
            if len(overlap)<3 and (len(overlap)<2 or not any(len(index[k])<8 for k in overlap)): continue
            if y['source']=='Google News': y['body']=''
            if counts[i]<2: break
            if y['source']!=x['source'] and y['url']!=url and y['title'].lower()!=x['title'].lower():
                related.setdefault(y['source'],{k:y[k] for k in ('title','source','url','body')})
        age=(now()-x['t'])/3600
        match=re.search(r'\b(hackathon|fellowship|applications open|scholarship|internship|challenge|apply now|grants?)\b',x['title'],re.I)
        if re.search(r'\b(wins?|won|winner[s]?|concludes?|closed|ended|wrapped up)\b',x['title'],re.I): match=None
        pts=max(-15,min(15,bias.get(x['topic'],0)))
        score=35+max(0,25-int(age/3))+min(20,len(related)*10)+15*bool(match)+pts
        if x['source']=='PIB': score+=5
        if match and re.search(r'applications open|apply now|registration open',x['title'],re.I): score+=10
        if action=='useful': score+=5
        x.update(score=min(100,score),related=list(related.values()),action=action,bias=pts,keyword=match[0] if match else '',note=notes.get(url,''))
        out.append(x)
    for r in c.execute("select items.* from items join feedback using(url,topic) where action='saved'"):
        if r['url'] not in seen:
            out.append(dict(r,score=0,related=[],action='saved',bias=0,keyword='',note=notes.get(r['url'],'')))
    return sorted(out,key=lambda x:-x['score'])


init()
with db() as c:
    topics=read(c,'topics')
    report=[]
    with ThreadPoolExecutor(4) as pool:
        for source,topic,rows,status in pool.map(collect,jobs(topics)):
            print(source,topic,status,len(rows))
            c.executemany('insert or ignore into items values(?,?,?,?,?,?,?)',[row+(row[4],) for row in rows])
            report.append(dict(source=source,topic=topic,status=status,count=len(rows)))
    items=rank(c)
    if not items: raise RuntimeError('Empty feed, preserving last deployment')
    site=Path('site')
    site.mkdir(exist_ok=True)
    copyfile('index.html',site/'index.html')
    copyfile('browser.js',site/'browser.js')
    (site/'feed.json').write_text(json.dumps(dict(items=items,topics=topics,last=now(),report=report)),encoding='utf8')
