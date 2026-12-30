"""Read-only collectors. No provider response is executed."""
import json, re, html, os, time, datetime as dt, email.utils
from urllib.request import urlopen, Request
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl, quote_plus
from xml.etree import ElementTree as ET

def clean(s):
    return " ".join(re.sub('<[^>]*>', ' ', html.unescape(s or '')).split())[:700]

def canonical(url):
    p=urlsplit(url)
    if p.scheme not in ('http','https') or not p.hostname or p.username:
        return ''
    return urlunsplit((p.scheme,p.netloc.lower(),p.path.rstrip('/'),urlencode([(k,v) for k,v in parse_qsl(p.query) if not k.startswith('utm_') and k not in ('fbclid','gclid')]),''))

def get(url, headers=None, xml=False):
    req=Request(url,headers={'User-Agent':'LocalRadar/1.0 personal research',**(headers or {})})
    with urlopen(req,timeout=12) as r:
        body=r.read(4000000)
    return ET.fromstring(body) if xml else json.loads(body)

def stamp(s):
    if isinstance(s,(int,float)): return int(s)
    try: return int(dt.datetime.fromisoformat(s).timestamp())
    except Exception: return int(email.utils.parsedate_to_datetime(s).timestamp())

def rss(url):
    for i in get(url,xml=True).findall('.//item')[:80]:
        yield i.findtext('title'),i.findtext('link'),i.findtext('pubDate'),i.findtext('description')

def github(topic):
    since=(dt.date.today()-dt.timedelta(days=10)).isoformat()
    data=get('https://api.github.com/search/repositories?'+urlencode(dict(q=f'"{topic}" in:name,description created:>{since}',sort='stars',per_page=15)))
    for i in data['items']:
        yield i['full_name'],i['html_url'],i['created_at'],f"{i['stargazers_count']} stars · {i['description'] or ''}"

def hn(topic):
    for kind in ['story']:
        data=get('https://hn.algolia.com/api/v1/search_by_date?'+urlencode(dict(query=topic,tags=kind,hitsPerPage=12)))
        for i in data['hits']:
            yield i.get('title') or i.get('story_title'),'https://news.ycombinator.com/item?id='+i['objectID'],i['created_at_i'],i.get('comment_text') or i.get('story_text') or i.get('url')

def jobs(topics):
    yield 'PIB','India policy',rss,'https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=1'
    yield 'Google News','India policy',rss,'https://news.google.com/rss/search?q=site%3Apib.gov.in+when%3A2d&hl=en-IN&gl=IN&ceid=IN%3Aen'
    for topic in topics:
        yield 'Google News',topic,rss,'https://news.google.com/rss/search?q='+quote_plus(topic+' when:2d')+'&hl=en-IN&gl=IN&ceid=IN:en'
        yield 'Hacker News',topic,hn,topic
        yield 'GitHub',topic,github,topic

def collect(job):
    source,topic,fn,arg=job
    rows=[]
    status='OK'
    try:
        for title,url,date,body in fn(arg):
            try:
                url=canonical(url)
                title=clean(title)
                t=stamp(date)
                if url and title and time.time()-14*86400<t<time.time()+900:
                    rows.append((url,source,topic,title,t,clean(body)))
            except Exception: continue
    except Exception as e:
        status=type(e).__name__+' '+str(getattr(e,'code',''))
    return source,topic,rows,status
