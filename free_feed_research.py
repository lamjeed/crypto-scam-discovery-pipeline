#!/usr/bin/env python3
"""No-key, metadata-only phishing feed triage. Never visits listed destinations."""
import argparse,csv,ipaddress,re,sys
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit,unquote
import requests

FEEDS={
 'phishunt': 'https://phishunt.io/feed/feed.txt',
 'openphish': 'https://openphish.com/feed.txt',
}
KEYWORDS=('crypto','bitcoin','btc','ethereum','eth','usdt','tether','trc20','bep20','wallet','mining','invest','investment','trading','profit','yield','staking','binance','coinbase','bybit','metamask','trustwallet','blockchain','arb','tron','solana','exchange','крипт','инвест','прибыл','доход','кошел','майнинг','استثمار','ارباح','أرباح','تعدين','محفظة','عملات','加密','投资','收益','钱包','挖矿','交易')
FIELDNAMES=['observed_utc','source','url','host','matched_keywords','status','notes']

def safe_url(url):
    try:
        p=urlsplit(url.strip())
        if p.scheme not in ('http','https') or not p.hostname or p.username or p.password: return None
        if p.port and p.port not in (80,443):return None
        host=p.hostname.lower()
        if host in ('localhost','localhost.localdomain') or host.endswith(('.local','.internal','.onion')):return None
        try:
            ip=ipaddress.ip_address(host)
            if not ip.is_global:return None
        except ValueError:pass
        return host
    except ValueError:return None

def extract_rows(source,lines,existing,stamp):
    rows=[];seen=set()
    for raw in lines:
        url=raw.strip()
        if not url or url.startswith('#'):continue
        host=safe_url(url)
        if not host or host in existing or host in seen:continue
        searchable=unquote(url).lower()
        hits=[k for k in KEYWORDS if k in searchable]
        if not hits:continue
        seen.add(host)
        rows.append({'observed_utc':stamp,'source':source,'url':url,'host':host,'matched_keywords':';'.join(hits),'status':'UNVERIFIED_FEED_LEAD_NOT_VISITED','notes':'URL string match only; not evidence of crypto investment fraud or language'})
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',default='output/free_feed_candidates.csv')
    p.add_argument('--seeds',default='data/urls.txt')
    p.add_argument('--feed',choices=['all',*FEEDS],default='all')
    p.add_argument('--input-file',help='Use a local plain-text feed for offline testing; no network')
    p.add_argument('--max-rows',type=int,default=200)
    args=p.parse_args()
    existing=set()
    seed=Path(args.seeds)
    if seed.exists():
        for x in seed.read_text(encoding='utf-8').splitlines():
            h=safe_url(x)
            if h:existing.add(h)
    stamp=datetime.now(timezone.utc).isoformat()
    rows=[];errors=[]
    if args.input_file:
        inputs=[('local_file',Path(args.input_file).read_text(encoding='utf-8').splitlines())]
    else:
        inputs=[]
        for name,url in FEEDS.items():
            if args.feed not in ('all',name):continue
            try:
                response=requests.get(url,timeout=20,headers={'User-Agent':'AcademicFeedResearch/1.0'},stream=True)
                response.raise_for_status()
                data=bytearray()
                for chunk in response.iter_content(16384):
                    data.extend(chunk)
                    if len(data)>5_000_000:raise ValueError('Feed exceeds 5 MB safety limit')
                inputs.append((name,data.decode('utf-8','replace').splitlines()))
            except (requests.RequestException,ValueError) as exc:
                errors.append((name,str(exc)))
    for name,lines in inputs:
        found=extract_rows(name,lines,existing,stamp)
        for r in found:
            if r['host'] not in existing:
                rows.append(r);existing.add(r['host'])
        print(f'{name}: {len(found)} keyword-matching domains (not verified)')
    rows=rows[:max(0,args.max_rows)]
    out=Path(args.output);out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=FIELDNAMES);writer.writeheader();writer.writerows(rows)
    print(f'Saved {len(rows)} candidates to {out}; original 22-site results untouched.')
    print('No listed phishing URLs were visited. Do NOT automatically pass these feed URLs to pipeline.py.')
    for name,error in errors:print(f'Feed unavailable ({name}): {error}',file=sys.stderr)
    if errors and not inputs:sys.exit(1)
if __name__=='__main__':main()
