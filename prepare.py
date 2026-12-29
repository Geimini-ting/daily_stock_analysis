"""Build a fresh research input. Never amend published forecasts."""
from datetime import datetime, timedelta, date
import json
from zoneinfo import ZoneInfo
from pathlib import Path
from screen import screen, get

def prepare(now):
    out={'created':now.isoformat(timespec='minutes'),'markets':{}}
    for m,s in [('A','sh603019'),('HK','r_hk00700'),('US','usMSFT')]:
        try:
            a=get('https://qt.gtimg.cn/q='+s).decode('gb18030','replace').split('~')
            day=datetime.strptime(''.join(c for c in a[30] if c.isdigit())[:8],'%Y%m%d').date()
            if m!='US' and (day!=now.date() or (now.hour,now.minute)<(16,30)):
                raise ValueError('No fresh completed Asian session')
            if m=='US' and not 1<=(now.date()-day).days<=5:
                raise ValueError('Check previous US session')
            data=screen(m,str(day))
            rows=data.pop('rows')
            data.update(valid=len(rows),up=sum(r['d1']>0 for r in rows),
                        candidates=[r for r in rows if r.get('routes')],
                        closes={r['code']:r['close'] for r in rows})
            out['markets'][m]=data
            print(m,day,len(rows),len(data['candidates']))
        except Exception as exc:
            out['markets'][m]={'error':str(exc)[:150]}
            print(m,'unavailable',str(exc)[:100])
    return out

if __name__=='__main__':
    obj=prepare(datetime.now(ZoneInfo('Asia/Shanghai')))
    if not any('candidates' in s for s in obj['markets'].values()):
        raise SystemExit('No fresh markets')
    Path('candidates.json').write_text(json.dumps(obj,ensure_ascii=False,indent=1,allow_nan=False)+'\n')
