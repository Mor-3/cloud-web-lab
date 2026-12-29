import csv, io, json, zipfile, urllib.request, datetime as dt, xml.etree.ElementTree as ET, sys, tempfile, pathlib
from zoneinfo import ZoneInfo
from collections import defaultdict
ROOT=pathlib.Path(__file__).resolve().parents[1]; DATA=ROOT/'data'; DATA.mkdir(exist_ok=True)
TZ=ZoneInfo('Asia/Jerusalem')
def get(url): return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'IsraelDashboard/2.0'}),timeout=180)
def save(name,obj):
 p=DATA/name; tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf-8'); tmp.replace(p)
def news():
 items=[]; seen=set()
 for name,url in [('ynet','https://www.ynet.co.il/Integration/StoryRss1854.xml'),('Google News','https://news.google.com/rss?hl=he&gl=IL&ceid=IL:he')]:
  try:
   with get(url) as r: root=ET.fromstring(r.read())
   for i in root.findall('.//item')[:15]:
    title=i.findtext('title',''); link=i.findtext('link','')
    if title and title not in seen and link.startswith(('https://','http://')):
     seen.add(title); items.append(dict(title=title,url=link,source=name,date=i.findtext('pubDate','')))
  except Exception as e: print(name,e,file=sys.stderr)
 if not items: raise RuntimeError('All news feeds failed')
 save('news.json',dict(updated=dt.datetime.now(TZ).isoformat(),items=items))
def rail():
 with tempfile.TemporaryFile() as f:
  with get('https://gtfs.mot.gov.il/gtfsfiles/israel-public-transportation.zip') as r:
   import shutil; shutil.copyfileobj(r,f)
  with zipfile.ZipFile(f) as z:
   def rows(n):
    with z.open(n+'.txt') as b:
     yield from csv.DictReader(io.TextIOWrapper(b,encoding='utf-8-sig'))
   routes={r['route_id']:r for r in rows('routes') if r['route_type']=='2'}
   trips={r['trip_id']:r for r in rows('trips') if r['route_id'] in routes}
   now=dt.datetime.now(TZ).date(); days=[now+dt.timedelta(days=i) for i in range(-1,4)]; dates={d.strftime('%Y%m%d'):d for d in days}; services=defaultdict(set)
   if 'calendar.txt' in z.namelist():
    for r in rows('calendar'):
     for k,d in dates.items():
      if r['start_date']<=k<=r['end_date'] and r[d.strftime('%A').lower()]=='1': services[r['service_id']].add(k)
   if 'calendar_dates.txt' in z.namelist():
    for r in rows('calendar_dates'):
     if r['date'] in dates:
      (services[r['service_id']].add if r['exception_type']=='1' else services[r['service_id']].discard)(r['date'])
   trips={k:v for k,v in trips.items() if services[v['service_id']]}; stops={r['stop_id']:r for r in rows('stops')}; calls=defaultdict(list)
   for r in rows('stop_times'):
    if r['trip_id'] in trips: calls[r['trip_id']].append(r)
   stations={}; departures=defaultdict(list)
   for tid,seq in calls.items():
    seq.sort(key=lambda r:int(r['stop_sequence'])); dest=stops[seq[-1]['stop_id']]; t=trips[tid]
    for r in seq[:-1]:
     if r.get('pickup_type')=='1': continue
     s=stops[r['stop_id']]; name=s['stop_name']; key=s.get('parent_station') or name; stations[key]=name
     h,m,sec=map(int,r['departure_time'].split(':'))
     for day in services[t['service_id']]:
      when=dt.datetime.combine(dates[day],dt.time(),TZ)+dt.timedelta(hours=h,minutes=m,seconds=sec)
      departures[key].append([int(when.timestamp()),dest['stop_name'],routes[t['route_id']].get('route_short_name','')])
   if not departures: raise RuntimeError('No rail departures')
   save('rail.json',dict(updated=dt.datetime.now(TZ).isoformat(),stations=[dict(id=k,name=v) for k,v in sorted(stations.items(),key=lambda x:x[1])],departures={k:sorted(v) for k,v in departures.items()}))
if __name__=='__main__':
 for task in sys.argv[1:]: globals()[task]()
