#!/usr/bin/env python3
"""Multilingual crypto research lead intake and optional Brave search discovery.
No logins, ad-library scraping, CAPTCHA bypass, or claims of verified fraud.
"""
import argparse,csv,json,os,re,subprocess,sys,time
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit,parse_qs,unquote
import requests

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'output';DATA=ROOT/'data'
FIELDS=['source','source_url','ad_id','advertiser','ad_language','ad_text','destination_url','observed_utc','notes']
LEADFIELDS=['domain','url','source','source_url','ad_id','advertiser','ad_language','ad_text','observed_utc','status','reason']
QUERIES=[('Arabic','USDT أرباح يومية استثمار تسجيل'),('Arabic','استثمر USDT خطط ربح يومي'),('Russian','USDT ежедневный доход инвестиции регистрация'),('Russian','USDT инвестиционные планы реферальная программа'),('Chinese','USDT 每日收益 投资 注册'),('Chinese','USDT 投资计划 推荐奖励 充值')]
EXCLUDE={'microsoft.com','google.com','youtube.com','facebook.com','instagram.com','reddit.com','wikipedia.org','binance.com','coinmarketcap.com','coingecko.com','investopedia.com','tradingview.com','tether.to','crypto.com','github.com','sec.gov','investor.gov','coindesk.com','cointelegraph.com','brave.com','nytimes.com','bbc.com','reuters.com','apnews.com','bloomberg.com'}
TOKENS=re.compile(r'usdt|trc20|bep20|crypto|cryptocurrency|bitcoin|investment|invest|profit|returns?|yield|deposit|referral|earn|staking|استثمار|أرباح|ربح|إيداع|عائد|تداول|инвест|прибыл|доход|вклад|депозит|заработ|投资|收益|利润|充值|存款|返利|理财',re.I)

def domain(url):
    try:
        p=urlsplit(url.strip());h=(p.hostname or '').lower().removeprefix('www.')
        if p.scheme not in ('https','http') or not h or p.username or p.password or h in ('localhost',) or h.endswith(('.local','.internal')):return ''
        return h
    except ValueError:return ''

def blocked(h):return any(h==b or h.endswith('.'+b) for b in EXCLUDE)

def read_ads(path):
    if not path.exists():return []
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames or not set(FIELDS).issubset(reader.fieldnames):raise ValueError('Ad CSV must contain: '+', '.join(FIELDS))
        return [dict(r) for r in reader]

def brave(api_key,limit,timeout):
    results=[];errors=[]
    for lang,q in QUERIES:
        try:
            r=requests.get('https://api.search.brave.com/res/v1/web/search',headers={'X-Subscription-Token':api_key,'Accept':'application/json'},params={'q':q,'count':min(limit,20)},timeout=timeout)
            r.raise_for_status()
            for item in r.json().get('web',{}).get('results',[]):
                results.append({'source':'brave_search','source_url':item.get('url',''),'ad_id':'','advertiser':'','ad_language':lang,'ad_text':re.sub('<[^>]+>',' ',item.get('title','')+' '+item.get('description','')),'destination_url':item.get('url',''),'observed_utc':datetime.now(timezone.utc).isoformat(),'notes':'SEARCH RESULT, NOT VERIFIED AD'})
        except (requests.RequestException,ValueError) as e:errors.append({'query':q,'error':str(e)[:200]})
        time.sleep(0.3)
    return results,errors

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ads',default='data/ad_observations.csv',help='CSV of manually observed advertisements')
    p.add_argument('--brave',action='store_true',help='Use official Brave Search API; requires BRAVE_SEARCH_API_KEY')
    p.add_argument('--scan',action='store_true',help='Scan accepted leads using existing pipeline.py')
    p.add_argument('--timeout',type=int,default=15)
    p.add_argument('--per-query',type=int,default=10)
    a=p.parse_args();OUT.mkdir(exist_ok=True)
    observations=read_ads(ROOT/a.ads);errors=[]
    if a.brave:
        key=os.environ.get('BRAVE_SEARCH_API_KEY','').strip()
        if not key:print('ERROR: BRAVE_SEARCH_API_KEY not set. Existing ad CSV can still be processed without --brave.',file=sys.stderr);return 2
        found,errors=brave(key,a.per_query,a.timeout);observations+=found
    known={domain(s) for s in (DATA/'urls.txt').read_text().splitlines() if s.strip() and not s.startswith('#')}
    accepted={};rejected=[]
    for item in observations:
        url=(item.get('destination_url') or '').strip();h=domain(url)
        reason=''
        if not h:reason='missing_or_invalid_destination_url'
        elif blocked(h):reason='general_information_or_platform_domain'
        elif h in known:reason='already_in_original_22'
        elif h in accepted:reason='duplicate_domain'
        elif not TOKENS.search(' '.join((item.get('ad_text') or '',item.get('notes') or ''))):reason='no_crypto_investment_terms_in_source_text'
        row={'domain':h,'url':url,'source':item.get('source',''),'source_url':item.get('source_url',''),'ad_id':item.get('ad_id',''),'advertiser':item.get('advertiser',''),'ad_language':item.get('ad_language',''),'ad_text':item.get('ad_text',''),'observed_utc':item.get('observed_utc',''),'status':'UNVERIFIED_LEAD','reason':reason}
        if reason:rejected.append(row)
        else:accepted[h]=row
    def write(name,rows):
        with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=LEADFIELDS);w.writeheader();w.writerows(rows)
    write('candidate_leads.csv',list(accepted.values()))
    write('excluded_leads.csv',rejected)
    (OUT/'candidate_urls.txt').write_text(''.join(v['url']+'\n' for v in accepted.values()),encoding='utf-8')
    (OUT/'discovery_api_errors.json').write_text(json.dumps(errors,indent=2,ensure_ascii=False),encoding='utf-8')
    print(f'Observations: {len(observations)} | New candidate domains: {len(accepted)} | Excluded: {len(rejected)} | API errors: {len(errors)}')
    print('Saved output/candidate_leads.csv, excluded_leads.csv, candidate_urls.txt')
    if a.scan:
        if not accepted:print('No new leads to scan. Original 22-site results remain unchanged.');return 0
        import tempfile
        # pipeline.py always writes to output/. Temporarily run an isolated copy, preserving existing results.
        from shutil import copy2
        with tempfile.TemporaryDirectory(prefix='crypto_leads_') as td:
            tmp=Path(td);(tmp/'data').mkdir();(tmp/'output').mkdir()
            copy2(ROOT/'pipeline.py',tmp/'pipeline.py')
            copy2(DATA/'historical_leads.json',tmp/'data/historical_leads.json')
            copy2(OUT/'candidate_urls.txt',tmp/'candidate_urls.txt')
            cmd=[sys.executable,str(tmp/'pipeline.py'),'--urls',str(tmp/'candidate_urls.txt'),'--timeout',str(a.timeout)]
            print('Scanning new candidates separately...',flush=True)
            result=subprocess.run(cmd,cwd=tmp)
            if result.returncode:print('Scanner failed; original 22 results preserved.',file=sys.stderr);return result.returncode
            for name in ('results.csv','results.json','report.md','report.html'):
                copy2(tmp/'output'/name,OUT/('candidate_'+name))
            # Preserve page snapshots with unique names, and update their paths.
            snapdst=OUT/'candidate_snapshots';snapdst.mkdir(exist_ok=True)
            for src in (tmp/'snapshots').glob('*.html') if (tmp/'snapshots').exists() else []:copy2(src,snapdst/src.name)
            for name in ('candidate_results.csv','candidate_results.json'):
                path=OUT/name
                if name.endswith('.json'):
                    rows=json.loads(path.read_text(encoding='utf-8'))
                    for r in rows:
                        if r.get('snapshot_path'):r['snapshot_path']='output/candidate_'+r['snapshot_path']
                    path.write_text(json.dumps(rows,indent=2,ensure_ascii=False),encoding='utf-8')
                else:
                    with path.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f));cols=list(rows[0]) if rows else []
                    for r in rows:
                        if r.get('snapshot_path'):r['snapshot_path']='output/candidate_'+r['snapshot_path']
                    with path.open('w',encoding='utf-8-sig',newline='') as f:
                        w=csv.DictWriter(f,fieldnames=cols);w.writeheader();w.writerows(rows)
            print('Saved separate output/candidate_results.csv and candidate_report.html; original 22 preserved.')
    return 0
if __name__=='__main__':sys.exit(main())
