#!/usr/bin/env python3
"""Public search-result discovery. No logins, CAPTCHA evasion, or paid APIs."""
import argparse,csv,json,re,time
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit,parse_qs,unquote
import requests
from bs4 import BeautifulSoup
from pipeline import normalize
ROOT=Path(__file__).resolve().parent
QUERIES = [('English', '"USDT" "daily profit" "referral commission"'), ('English', '"USDT" "5% daily" "investment plan"'), ('English', '"crypto" "daily returns" "minimum deposit"'), ('Arabic', '"USDT" "أرباح يومية" "إيداع"'), ('Arabic', '"ربح يومي" "عمولة الإحالة"'), ('Arabic', '"استثمار" "أرباح يومية" "5%"'), ('Russian', '"USDT" "ежедневная прибыль"'), ('Russian', '"USDT" "5% в день"'), ('Russian', '"ежедневный доход" "реферальная программа"'), ('Chinese', '"USDT" "每日收益" "充值"'), ('Chinese', '"USDT" "日收益" "投资"'), ('Chinese', '"USDT" "每日返利"')]
BLOCK = {
    'coinbase.com', 'switchere.com',
    'pibbank.com', 'saib.com.sa',
    'investsaudi.sa', 'sprixportal.jp',
    'alefed.com', 'almanasa.iq',
    'classera.com', 'academia.ly',
    'biblegateway.com',
    
    'google.com', 'bing.com', 'duckduckgo.com',
    'youtube.com', 'reddit.com', 'facebook.com',
    'instagram.com', 'tiktok.com', 'telegram.org',
    't.me', 'wikipedia.org', 'medium.com',
    'github.com', 'coindesk.com', 'cointelegraph.com',
    'sec.gov', 'investor.gov', 'fca.org.uk',
    'across.to', 'coinmarketcap.com', 'binance.com',
    'investopedia.com', 'crypto.com', 'tether.to',
    'coingate.com', 'tradingview.com'
}
def candidate(url):
    if not url.startswith(('https://','http://')):return None
    p=urlsplit(url)
    if p.hostname in ('www.google.com','www.bing.com','www.duckduckgo.com'):return None
    host=(p.hostname or '').lower().removeprefix('www.')
    if not host or host in BLOCK or any(host.endswith('.'+b) for b in BLOCK):return None

    if any(x in host.split('.') for x in
           ('gov', 'edu', 'gouv', 'ac')):
        return None
    try:return normalize(url)[1]
    except ValueError:return None

def search_bing_rss(query,timeout):
    r=requests.get('https://www.bing.com/search',params={'q':query,'format':'rss'},timeout=timeout,headers={'User-Agent':'Mozilla/5.0 (compatible; academic-research/1.0)'})
    r.raise_for_status()
    s=BeautifulSoup(r.text,'xml')
    if not s.find('rss'):raise ValueError('Search provider did not return RSS (blocked or changed)')
    return [(x.title.get_text(' ',strip=True) if x.title else '',x.link.get_text(' ',strip=True) if x.link else '') for x in s.find_all('item')]

def search_ddg_html(query,timeout):
    r=requests.get('https://html.duckduckgo.com/html/',params={'q':query},timeout=timeout,headers={'User-Agent':'Mozilla/5.0 (compatible; academic-research/1.0)'})
    r.raise_for_status();s=BeautifulSoup(r.text,'html.parser')
    if not s.select('a.result__a'):raise ValueError('No recognizable search results (possibly blocked)')
    out=[]
    for a in s.select('a.result__a'):
        link=a.get('href','')
        if link.startswith('//'):link='https:'+link
        if 'uddg=' in link:link=unquote(parse_qs(urlsplit(link).query).get('uddg',[''])[0])
        out.append((a.get_text(' ',strip=True),link))
    return out

def main():
    p=argparse.ArgumentParser();p.add_argument('--engine',choices=['bing','duckduckgo'],default='bing');p.add_argument('--timeout',type=int,default=15);p.add_argument('--max-new',type=int,default=25);p.add_argument('--pause',type=float,default=2);args=p.parse_args()
    seed={normalize(x)[0] for x in (ROOT/'data/urls.txt').read_text().splitlines() if x.strip()}
    out=ROOT/'output';out.mkdir(exist_ok=True)
    found={};errors=[];fn=search_bing_rss if args.engine=='bing' else search_ddg_html
    for language,query in QUERIES:
        try:
            results=fn(query,args.timeout)
            for title,url in results:
                url=candidate(url)
                if not url:continue
                host,_=normalize(url)
                if host in seed:continue
                if host not in found:found[host]={'domain':host,'url':url,'query':query,'query_language':language,'search_engine':args.engine,'search_title':title,'discovered_utc':datetime.now(timezone.utc).isoformat(),'status':'UNVERIFIED_SEARCH_LEAD'}
        except Exception as e:errors.append({'query':query,'error':str(e)[:250]})
        print(f'{language}: {query} | new unique leads: {len(found)}',flush=True)
        if len(found)>=args.max_new:break
        time.sleep(max(0,args.pause))
    rows=list(found.values())[:args.max_new]
    with (out/'discovered_leads.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=['domain','url','query','query_language','search_engine','search_title','discovered_utc','status']);w.writeheader();w.writerows(rows)
    (out/'discovery_errors.json').write_text(json.dumps(errors,indent=2,ensure_ascii=False),encoding='utf-8')
    (out/'new_urls.txt').write_text('\n'.join(x['url'] for x in rows)+'\n',encoding='utf-8')
    print(f'Found {len(rows)} new UNVERIFIED leads; errors={len(errors)}. Saved output/discovered_leads.csv and output/new_urls.txt')
if __name__=='__main__':main()
