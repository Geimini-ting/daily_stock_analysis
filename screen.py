"""Research shortlist only. Never assigns direction, target or final order.
Usage: python3 screen.py HK 2026-12-28 [live] (market-local completed session).
"""
import json, sys, statistics, math, concurrent.futures
from datetime import date
import requests, re, threading
from datetime import datetime
blocked=threading.Event()
def backup(m,code):
    path=('stocks/'+code.lower() if m=='US' else 'quote/hkg/'+code[1:] if m=='HK' else 'quote/'+('sha' if code[0]=='6' else 'she')+'/'+code)
    page=get('https://stockanalysis.com/'+path+'/history/').decode()
    bars=[]
    for row in re.findall(r'<tr.*?</tr>',page,re.S):
        cells=re.findall(r'<td[^>]*>(.*?)</td>',row,re.S)
        if len(cells)!=8: continue
        try: day=datetime.strptime(cells[0],'%b %d, %Y').date()
        except ValueError: continue
        bars.append([str(day)]+[cells[k].replace(',','') for k in (1,4,2,3,7)])
    return sorted(bars)
UNIVERSE={
'A':{'光通信':'002281 300308 300394 300502 300548 300570 600487','芯片设备':'002049 002371 600584 603986 688008 688012 688041 688256 688981 688099 688072 688120','软件':'002230 688111 600588 300454 688561','算力网络':'000063 000977 601138 603019 000938 002236 002415','电子制造':'002463 002916 300476 002475 002241 002384 300433 002938 002600'},
'HK':{'云与互联网':'00700 09988 09888 01024 09626 01810 09999','半导体':'00981 01347 00522 00856 01385','硬件':'00992 02382 02018 00285 01478 00763 06682','软件与AI':'00020 03888 09660 09880 00354 00268 02498 02513'},
'US':{'计算':'NVDA AMD AVGO QCOM INTC MRVL ARM MU TXN ADI MPWR MCHP','晶圆设备':'LRCX AMAT KLAC TER ON NXPI','网络硬件':'ANET.N CSCO DELL.N HPE.N GLW.N AAPL SMCI WDC STX SNDK COHR.N LITE','软件':'MSFT ORCL.N ADBE CRM.N NOW.N INTU PLTR APP DDOG SNOW.N NET.N TEAM MDB','网络安全':'CRWD PANW FTNT ZS OKTA','云与平台':'GOOGL META AMZN NFLX'}}
def symbol(m,c):
    if m=='US':return 'us'+c+('' if '.' in c else '.OQ')
    return ('hk' if m=='HK' else 'sh' if c[0]=='6' else 'sz')+c
def get(url):
    for _ in range(3):
        try:
            r=requests.get(url,timeout=10); r.raise_for_status(); return r.content
        except Exception:pass
    raise ValueError('quote unavailable')
def screen(m,asof,live=False):
    group={symbol(m,c):g for g,codes in UNIVERSE[m].items() for c in codes.split()}
    tick={};rows=[];missing=[]
    for i in range(0,len(group),18):
        ids=[('r_'+s if m=='HK' else s.split('.')[0]) for s in list(group)[i:i+18]]
        for line in get('https://qt.gtimg.cn/q='+','.join(ids)).decode('gb18030','replace').split(';'):
            a=line.split('~')
            if len(a)>33:tick[a[2].split('.')[0]]=a
    def one(s):
        try:
            code=s[2:].split('.')[0]; a=tick[code]
            url='https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param='+s+',day,,,35,'
            try:
                if blocked.is_set(): raise ValueError('use alternate feed')
                res=requests.get(url,timeout=8)
                if res.status_code in (403,429,501):blocked.set()
                res.raise_for_status()
                raw=res.json()['data'][s]['day']
                feed='Tencent'
            except (requests.RequestException,ValueError,KeyError):
                raw=backup(m,code)
                feed='Stock Analysis'
            b=[r for r in raw if r[0]<=asof][-21:]
            if len(b)!=21 or b[-1][0]!=asof or sorted(set(r[0] for r in b))!=[r[0] for r in b]:raise ValueError('dates')
            p=[float(r[2]) for r in b];v=[float(r[5]) for r in b]
            stamp=''.join(x for x in a[30] if x.isdigit())
            if min(p+v)<=0 or not all(map(math.isfinite,p+v)):raise ValueError('values')
            if live:
                if stamp[:8]!=date.today().strftime('%Y%m%d') or stamp[:8]<=asof.replace('-','') or float(a[3])<=0:raise ValueError('not live')
            elif stamp[:8]!=asof.replace('-','') or (m=='A' and stamp[8:12]<'1500') or (m=='US' and stamp[8:12]<'1300') or (m=='HK' and stamp[8:12]<'1200'):raise ValueError('stale')
            if abs(float(a[4 if live else 3])-p[-1])>0.0051:raise ValueError('price mismatch')
            pos=(p[-1]-float(b[-1][4]))/max(0.0001,float(b[-1][3])-float(b[-1][4]))
            ret=lambda n:round(100*(p[-1]/p[-1-n]-1),2)
            return dict(feed=feed,code=code,name=a[1],sector=group[s],close=p[-1],d1=ret(1),d5=ret(5),d20=ret(20),volume=round(v[-1]/statistics.median(v[-11:-1]),2),position=round(pos,2),stamp=a[30],last=float(a[3]),change=float(a[32]))
        except Exception as e:missing.append([s,str(e)])
    with concurrent.futures.ThreadPoolExecutor(6) as pool: rows=[r for r in pool.map(one,group) if r]
    if len(rows)<len(group)*.65:raise ValueError(str(missing))
    # Two routes per sector: sustained relative strength or intraday strength or close near the high.
    for g in UNIVERSE[m]:
        part=[r for r in rows if r['sector']==g and r['volume']>=.35 and abs(r['d1'])<15]
        for r in part:r['routes']=[]
        for name,f in [('延续',lambda r:r['d5']),('修复',lambda r:(r['change'] if live else r['position']))]:
            for r in sorted(part,key=f,reverse=True)[:2]:r['routes'].append(name)
    return dict(market=m,asof=asof,live=live,total=len(group),missing=missing,rows=rows)
if __name__=='__main__':
    m,d=sys.argv[1:3];date.fromisoformat(d)
    print(json.dumps(screen(m,d,sys.argv[3:]==['live']),ensure_ascii=False,indent=2))
