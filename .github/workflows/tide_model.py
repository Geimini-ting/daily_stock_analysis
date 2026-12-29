"""Point-in-time tech ranking. Pooled rolling ridge + optional headline rules.
The fixed research universe is not a historical index constituent database.
"""
import math
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

import numpy as np

EXTRA = {
    'A': """000977 浪潮信息 服务器
002371 北方华创 半导体设备
688981 中芯国际 晶圆代工
688012 中微公司 半导体设备
688256 寒武纪 AI芯片
002475 立讯精密 电子制造
002916 深南电路 高速电路板
600183 生益科技 电子材料
603986 兆易创新 内存芯片
688111 金山办公 企业软件
688041 海光信息 处理器
300033 同花顺 金融软件
600570 恒生电子 金融软件
601138 工业富联 服务器""",
    'HK': """00700 腾讯控股 互联网平台
01810 小米集团 消费电子
09618 京东集团 电商平台
03690 美团 互联网平台
01024 快手 视频平台
09888 百度 生成式AI
09626 哔哩哔哩 视频平台
09999 网易 互联网平台
03888 金山软件 企业软件
00020 商汤 生成式AI
00763 中兴通讯 算力网络
01478 丘钛科技 精密器件
03896 金山云 云计算
06082 壁仞科技 AI芯片""",
    'US': """NVDA 英伟达 AI芯片
AMD 超威半导体 处理器
MSFT 微软 云计算
GOOGL 谷歌 云计算
META Meta 互联网平台
AAPL 苹果 消费电子
ORCL 甲骨文 云数据库
DELL 戴尔 服务器
NOW ServiceNow 企业软件
PANW PaloAlto 网络安全
MU 美光 内存芯片
AMAT 应用材料 半导体设备
LRCX 泛林集团 半导体设备
INTC 英特尔 处理器""",
}
EN = dict(zip('CRWD AVGO STX ANET MDB OKTA AMZN MCHP GLW TER NVDA AMD MSFT GOOGL META AAPL ORCL DELL NOW PANW MU AMAT LRCX INTC'.split(),
              'CrowdStrike|Broadcom|Seagate|Arista Networks|MongoDB|Okta|Amazon|Microchip Technology|Corning|Teradyne|Nvidia|AMD|Microsoft|Alphabet|Meta Platforms|Apple|Oracle|Dell Technologies|ServiceNow|Palo Alto Networks|Micron|Applied Materials|Lam Research|Intel'.split('|')))
CLOSE = {'A': ('Asia/Shanghai', 15, 0), 'HK': ('Asia/Hong_Kong', 16, 10),
         'US': ('America/New_York', 16, 0)}
TERMS = (1, 3, 15)
GROUPS = ['内存芯片 AI芯片 处理器 晶圆代工 半导体 半导体设备 芯片测试 定制芯片 封装设备 存储',
          '服务器 算力网络 数据中心 光模块 光器件 光通信',
          '电子材料 高速电路板 精密器件 电子制造 消费电子 车载光学',
          '企业软件 身份安全 网络安全 金融软件 云服务 云数据库 云计算 生成式AI',
          '视频平台 电商平台 互联网平台']
GROUP = {s: i for i, g in enumerate(GROUPS) for s in g.split()}


def universe(seed_stocks):
    """Keep only identifying fields, never import target or price fields."""
    out = {}
    for s in seed_stocks:
        if s['m'] in EXTRA:
            out[s['code']] = {k: s[k] for k in ('code', 'm', 'name', 'sector')}
    for m, block in EXTRA.items():
        for line in block.splitlines():
            code, name, sector = line.split()
            out.setdefault(code, dict(code=code, m=m, name=name, sector=sector))
    return list(out.values())


def _stamp(t):
    dt = datetime.fromisoformat(t.replace('Z', '+00:00'))
    if dt.utcoffset() is None:
        raise ValueError('Timezone required')
    return dt


def _news_rows(xml, company, cutoff):
    """Retain dated headlines about the issuer, deduplicate by headline."""
    seen, rows = set(), []
    pattern = re.escape(company)
    if company.isascii():
        pattern = r'\b' + pattern + r'\b'
    issuer = re.compile(pattern, re.IGNORECASE)
    root = ET.fromstring(xml)
    if root.tag != 'rss':
        raise ValueError('expected RSS')
    for item in root.iter('item'):
        try:
            t = parsedate_to_datetime(item.findtext('pubDate') or '')
            if not timedelta(0) <= cutoff - t <= timedelta(hours=72):
                continue
        except (ValueError, TypeError, OverflowError):
            continue
        title = (item.findtext('title') or '').rsplit(' - ', 1)[0].strip()
        if not issuer.search(title) or title.casefold() in seen:
            continue
        seen.add(title.casefold())
        pos = re.search(r'超预期|上调指引|扭亏|中标|预增|业绩大增|\b(?:beats estimates|raises (?:guidance|outlook)|wins contract)\b', title, re.I)
        neg = re.search(r'不及预期|低于预期|亏损|下调指引|预减|立案|\b(?:misses estimates|cuts (?:guidance|outlook)|profit warning)\b', title, re.I)
        signal = int(bool(pos)) - int(bool(neg))
        if re.search(r'传闻|辟谣|否认|rumou?r|denies|[?？]', title, re.I):
            signal = 0
        rows.append(dict(published=t.isoformat(), title=title[:220], signal=signal,
                         source=item.findtext('source') or '', url=item.findtext('link') or ''))
    return sorted(rows, key=lambda x: _stamp(x['published']), reverse=True)[:4]


def _news(s, cutoff):
    import requests
    en = s['m'] == 'US'
    name = EN.get(s['code'], s['name']) if en else s['name'].removesuffix('控股').removesuffix('集团')
    query = f'"{name}" ' + ('stock' if en else '股票') + ' when:3d'
    opts = ('en-US', 'US', 'US:en') if en else ('zh-CN', 'CN', 'CN:zh-Hans')
    try:
        res = requests.get('https://news.google.com/rss/search', timeout=(3, 5),
                           params=dict(q=query, hl=opts[0], gl=opts[1], ceid=opts[2]))
        res.raise_for_status()
        if len(res.content) > 2_000_000:
            return None
        return _news_rows(res.content, name, cutoff)
    except (requests.RequestException, ET.ParseError, ValueError, LookupError):
        return None


def _panel(stocks, bars, base, cutoff):
    # Use a common session axis. A suspension must not turn 15 sessions into 16.
    days, clean = {}, {}
    for s in stocks:
        code = s['code']
        clean[code] = {}
        for d, row in bars.get(code, {}).items():
            if not isinstance(d, str) or d > base:
                continue
            try:
                day = datetime.strptime(d, '%Y-%m-%d')
                if day.weekday() >= 5 or day.date().isoformat() != d:
                    continue
                if row.get('asof') and _stamp(row['asof']) > cutoff:
                    continue
                if any(isinstance(row[k], bool) for k in ('open', 'close', 'volume')):
                    continue
                o, p, v = (float(row[k]) for k in ('open', 'close', 'volume'))
                if not all(math.isfinite(x) and x > 0 for x in (o, p, v)):
                    continue
            except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
                continue
            clean[code][d] = (o, p, v)
            days[d] = days.get(d, 0) + 1
    ds = sorted(d for d, n in days.items() if n >= 5)[-180:]
    if len(ds) < 55 or ds[-1] != base:
        return None
    x = np.array([[clean[s['code']].get(d, (np.nan,)*3) for s in stocks] for d in ds])
    return ds, x[:, :, 0], x[:, :, 1], x[:, :, 2]


def _features(p, o, vol, groups, t):
    # Every feature and screen uses t and earlier only, including peer sets.
    w = p[t-20:t+1]
    r = np.diff(np.log(w), axis=0)
    sigma = np.std(r, axis=0)
    v = vol[t-20:t+1]
    vrel = np.median(v[-3:], axis=0) / np.median(v[:-3], axis=0)
    # Reject sustained negative momentum, abrupt repricing and implausible
    # volume unit shifts. Ratios compare each instrument only to itself.
    weak = (w[-1] / w[0] < .80) & (w[-1] / w[-6] < .93)
    good = (np.isfinite(w).all(axis=0) & ~weak & (vrel >= .22) & (vrel <= 30) & (sigma >= .001)
            & (sigma <= .09) & (np.max(abs(r), axis=0) <= .30)
            & (p[t] / w.max(axis=0) >= .65))
    ids = np.flatnonzero(good)
    if len(ids) < 5:
        return {}
    r5 = r[-5:].sum(axis=0)
    r20 = r.sum(axis=0)
    m5, m20 = np.median(r5[ids]), np.median(r20[ids])
    rows = {}
    for i in ids:
        peers = ids[(groups[ids] == groups[i]) & (ids != i)]
        sector = np.median(r5[peers]) if len(peers) else m5
        scale = max(.008, sigma[i])
        feats = [r[-1, i]/scale, r5[i]/scale, r20[i]/scale,
                 np.log(p[t, i]/o[t, i])/scale,
                 np.log(vrel[i]), np.log(scale), m5, m20, sector-m5, r5[i]-sector]
        rows[int(i)] = (feats, scale, float(vrel[i]), float(m5), float(sector), len(peers))
    return rows


def _fit(p, frames, h):
    # Walk historical decision dates. Last response ends on the base close.
    xx, yy, wt = [], [], []
    for t in range(20, len(p)-h):
        for i, row in frames[t].items():
            path = np.diff(np.log(p[t:t+h+1, i]))
            if not np.isfinite(path).all() or np.max(abs(path)) > .30:
                continue
            xx.append(row[0])
            yy.append(np.clip(path.sum() / (row[1]*math.sqrt(h)), -3, 3))
            wt.append(2 ** ((t+h+1-len(p))/45))
    if len(xx) < 100:
        return None
    x, y, w = np.array(xx), np.array(yy), np.array(wt)
    center, spread = x.mean(axis=0), x.std(axis=0).clip(min=1e-6)
    z = ((x-center)/spread).clip(-4, 4)
    design = np.column_stack([np.ones(len(z)), z])
    weighted = design.T*w
    reg = np.eye(design.shape[1]) * w.sum() * .20
    beta = np.linalg.solve(weighted @ design + reg, weighted @ y)
    def estimate(features):
        z0 = ((np.array(features)-center)/spread).clip(-4, 4)
        return float(beta[0] + z0 @ beta[1:])
    return estimate, len(y)


def select(m, stocks, bars, base, cutoff, *, news=None):
    """Return ten ranked stocks or []. news=False disables network for tests."""
    cut = _stamp(cutoff)
    zone, hour, minute = CLOSE[m]
    day = datetime.strptime(base, '%Y-%m-%d')
    if day.replace(hour=hour, minute=minute, tzinfo=ZoneInfo(zone)) > cut:
        return []
    stocks = list({s['code']: s for s in stocks if s['m'] == m}.values())
    if len(stocks) < 10:
        return []
    panel = _panel(stocks, bars, base, cut)
    if not panel:
        return []
    ds, o, p, vol = panel
    groups = np.array([str(GROUP.get(s['sector'], s['sector'])) for s in stocks])
    frames = {t: _features(p, o, vol, groups, t) for t in range(20, len(ds))}
    current = {i: row for i, row in frames[len(ds)-1].items()
               if np.isfinite(p[-55:, i]).all()}
    if len(current) < 10:
        return []
    models = [_fit(p, frames, h) for h in TERMS]
    if not all(models):
        return []
    live = os.getenv('GITHUB_ACTIONS') == 'true' and timedelta(0) <= datetime.now(timezone.utc)-cut <= timedelta(hours=2)
    reports = {}
    if live and news is not False:
        with ThreadPoolExecutor(max_workers=4) as pool:
            reports = dict(zip(current, pool.map(lambda i: _news(stocks[i], cut), current)))
    ranked = []
    for i, (x, sigma, vr, m5, industry, peers) in current.items():
        s = stocks[i]
        price = float(p[-1, i])
        headlines = reports.get(i)
        tilt = sum(r['signal'] * math.exp(- (cut-_stamp(r['published'])).total_seconds()/86400)
                   for r in (headlines or []))
        targets, normalized = [], []
        for (estimate, _), h in zip(models, TERMS):
            z = estimate(x) + .08 * math.tanh(tilt) / math.sqrt(h)
            z = max(-1.1, min(1.1, z))
            normalized.append(z)
            target = price * math.exp(z*sigma*math.sqrt(h))
            targets.append(round(target, 3 if price < 10 else 2))
        score = float(np.average(normalized, weights=[.2, .3, .5]))
        evidence = dict(method='rolling-ridge-v1', cutoff=cutoff, firstSession=ds[0], lastSession=base,
                        trainRows=[n for _, n in models], volumeRatio=vr, volatilityScale=sigma,
                        market5=math.expm1(m5), industry5=math.expm1(industry), sectorPeers=peers,
                        newsStatus=('off' if i not in reports else 'unavailable' if headlines is None else 'checked'),
                        headlines=headlines or [], score=score)
        ranked.append(dict(code=s['code'], name=s['name'], sector=s['sector'], m=m,
                           base=price, targets=targets, evidence=evidence))
    return sorted(ranked, key=lambda s: (-s['evidence']['score'], s['code']))[:10]
