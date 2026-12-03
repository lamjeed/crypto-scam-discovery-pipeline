#!/usr/bin/env python3
"""Evidence-first multilingual website triage. No login, forms, deposits, or downloads."""
import argparse, csv, hashlib, html, json, re, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
import requests
from bs4 import BeautifulSoup

ROOT=Path(__file__).resolve().parent
HEADERS={'User-Agent':'BYU-Crypto-Research-Triage/1.0 (+manual academic review; no automated account activity)', 'Accept':'text/html,application/xhtml+xml'}
MAX_BYTES=1_500_000
RULES=[
 ('pay_to_release','critical',5,[r'fees? (?:must be |need to be )?paid (?:before|to) (?:release|unlock|withdraw)',r'pay (?:a |the )?(?:fee|tax) (?:to|before) (?:withdraw|release|unlock)',r'دفع الرسوم.{0,45}(?:الأرباح|سحب)',r'تُحجز الأرباح.{0,55}دفع الرسوم',r'оплат(?:ить|ы).{0,35}(?:комисси|вывод)']),
 ('principal_restriction','high',4,[r'capital (?:is )?released? (?:once|only|after)',r'капитал высвобождается.{0,100}(?:150%|прибыли)',r'principal.{0,50}(?:locked|unlocked|released)']),
 ('guaranteed_returns','high',4,[r'guaranteed (?:daily |weekly |monthly )?(?:profit|return)',r'безрисков.{0,30}(?:прибыл|доход)',r'أرباح مضمونة',r'100% (?:safe|secure|guaranteed)']),
 ('daily_returns','high',5,[r'\b\d{1,3}(?:[.,]\d+)?\s*%\s*(?:daily|per day|/day)',r'\b\d{1,3}(?:[.,]\d+)?\s*%\s*(?:أرباح يومية|يومياً|يوميًا)',r'\b\d{1,3}(?:[.,]\d+)?\s*%\s*(?:ежедневно|в день|в сутки)',r'أرباح يومية',r'ежедневн.{0,15}доход']),
 ('high_monthly_result','high',3,[r'28[.,]6\s*%',r'\b(?:2[0-9]|[3-9][0-9])(?:[.,]\d+)?\s*%\s*(?:monthly|per month)',r'\b(?:2[0-9]|[3-9][0-9])(?:[.,]\d+)?\s*%\s*(?:месячн|в месяц)']),
 ('referral_incentives','medium',2,[r'referral (?:commission|bonus|reward)',r'برنامج الإحالة',r'مكافأة.{0,35}إيداعات',r'реферал.{0,35}(?:бонус|комисси)',r'маркетологов']),
 ('admin_withdrawals','medium',2,[r'withdrawal.{0,60}(?:admin|approval|review)',r'مراجعة إدارية.{0,70}(?:سحب|طلب)',r'إيداع وسحب.{0,80}مراجعة إدارية']),
 ('manual_prices','medium',3,[r'تُحدَّث يدويًا من الإدارة',r'الأسعار داخل المنصة تحددها الإدارة',r'prices (?:are |set |updated )?.{0,30}manually']),
 ('crypto_deposit','low',1,[r'\b(?:deposit|invest|пополни|أودع|إيداع).{0,75}\bUSDT\b',r'\bUSDT\b.{0,45}\b(?:TRC20|BEP20)\b']),
 ('risk_disclosure','context',0,[r'not guaranteed',r'не являются фиксированной или гарантированной',r'الأرباح المعروضة تقديرية',r'قد يؤدي إلى خسارة',r'you may lose capital'])
]
LANG={'Arabic':r'[\u0600-\u06ff]','Russian':r'[\u0400-\u04ff]','Chinese':r'[\u3400-\u9fff]'}
FIELDS=['domain','requested_url','final_url','http_status','fetch_status','checked_utc','language','language_counts','title','risk_score','priority','rule_ids','evidence_count','evidence','historical_lead_unverified','content_sha256','snapshot_path','source_type','error']


# Improved multilingual red-flag detection
EXTRA_PATTERNS = {
    'daily_returns': [
        r'daily\s+(?:profit|returns?|roi|income)\s*:?\s*\d+(?:[.,]\d+)?\s*%',
        r'أرباح يومية.{0,40}\d+(?:[.,]\d+)?\s*%',
        r'每日.{0,15}(?:收益|利润|回报).{0,15}\d+(?:[.,]\d+)?\s*%',
        r'\d+(?:[.,]\d+)?\s*%.{0,10}(?:每日|每天)',
        r'ежедневн.{0,20}(?:прибыл|доход).{0,30}\d+(?:[.,]\d+)?\s*%'
    ],
    'guaranteed_returns': [
        r'保本保息',
        r'保证收益',
        r'稳赚不赔',
        r'гарантированн.{0,20}(?:доход|прибыл)'
    ],
    'referral_incentives': [
        r'\d+(?:[.,]\d+)?\s*%\s*referral\b',
        r'نظام إحالات',
        r'推荐奖励',
        r'邀请返佣'
    ],
    'pay_to_release': [
        r'支付.{0,20}(?:手续费|税费).{0,20}提现',
        r'提现前.{0,20}(?:缴费|付款|支付)'
    ]
}

for rule, severity, weight, patterns in RULES:
    patterns.extend(EXTRA_PATTERNS.get(rule, []))

def normalize(url):
    p=urlsplit(url.strip()); host=(p.hostname or '').lower().removeprefix('www.')
    if p.scheme not in ('https','http') or not host or p.username or p.password: raise ValueError('Invalid URL')
    return host,urlunsplit((p.scheme,p.netloc,p.path or '/',p.query,''))

def extract(raw):
    soup=BeautifulSoup(raw,'html.parser')
    for el in soup(['script','style','noscript','svg','iframe']):el.decompose()
    title=soup.title.get_text(' ',strip=True) if soup.title else ''
    for el in soup.select('nav,footer,header'): el.decompose()
    body=soup.get_text(' ',strip=True)
    return title,re.sub(r'\s+',' ',body)[:120000]

def language(text):
    # Use letter proportions, not raw counts. UI boilerplate often has many Latin characters.
    counts={name:len(re.findall(regex,text)) for name,regex in LANG.items()}
    latin=len(re.findall(r'[A-Za-z]',text))
    counts['English/Latin']=latin
    nonlatin={k:v for k,v in counts.items() if k!='English/Latin'}
    best=max(nonlatin,key=nonlatin.get)
    if nonlatin[best]>=40 and nonlatin[best]>=latin*0.25:
        return best,counts
    english_hits=len(re.findall(r'\b(?:the|and|with|your|investment|returns|profit|website|capital|withdrawal|daily|account|platform|risk|investing)\b',text,re.I))
    if english_hits>=4 and latin>=80:return 'English (heuristic)',counts
    return ('Latin-script (language unverified)' if latin>=30 else 'Unknown'),counts

def analyze(text):
    matches=[];score=0
    for rule,severity,weight,patterns in RULES:
        excerpts=[]
        for pattern in patterns:
            for m in re.finditer(pattern,text,re.I|re.U):
                excerpt=re.sub(r'\s+',' ',text[max(0,m.start()-85):min(len(text),m.end()+100)]).strip()[:230]
                if not any(excerpt in e or e in excerpt for e in excerpts):
                    excerpts.append(excerpt)
                if len(excerpts)>=3:break
            if len(excerpts)>=3:break
        if excerpts:
            score+=weight
            matches.extend({'rule':rule,'severity':severity,'excerpt':e} for e in excerpts)
    priority='HIGH_REVIEW' if score>=7 or any(m['rule']=='daily_returns' for m in matches) else 'MEDIUM_REVIEW' if score>=3 else 'LOW_REVIEW'
    return score,priority,matches

def fetch(url,timeout,save_dir):
    with requests.Session() as s:
        s.max_redirects=5
        with s.get(url,headers=HEADERS,timeout=(timeout,timeout),stream=True,allow_redirects=True) as r:
            if r.status_code>=400: return r.status_code,r.url,'HTTP_ERROR','','',''
            ctype=r.headers.get('Content-Type','').lower()
            if 'text/html' not in ctype and 'application/xhtml' not in ctype:return r.status_code,r.url,'NON_HTML','','',''
            data=bytearray()
            for chunk in r.iter_content(16384):
                data.extend(chunk)
                if len(data)>MAX_BYTES:return r.status_code,r.url,'OVERSIZE','','',''
            digest=hashlib.sha256(data).hexdigest()
            name=hashlib.sha256(url.encode()).hexdigest()[:16]+'.html'
            save_dir.mkdir(parents=True,exist_ok=True)
            (save_dir/name).write_bytes(data)
            enc=r.encoding or r.apparent_encoding or 'utf-8'
            return r.status_code,r.url,'OK',data.decode(enc,errors='replace'),digest,str(Path('snapshots')/name)

def row_for(url,timeout,save_dir,notes):
    host,_=normalize(url)
    row=dict.fromkeys(FIELDS,'');row.update(domain=host,requested_url=url,checked_utc=datetime.now(timezone.utc).isoformat(),historical_lead_unverified=notes.get(host,{}).get('note',''))
    try:
        status,final,state,raw,digest,snap=fetch(url,timeout,save_dir)
        row.update(http_status=status,final_url=final,fetch_status=state,content_sha256=digest,snapshot_path=snap,source_type='live_http_fetch')
        if state=='OK':
            title,text=extract(raw);lang,counts=language(text);score,priority,matches=analyze(text)
            row.update(title=title,language=lang,language_counts=json.dumps(counts,ensure_ascii=False),risk_score=score,priority=priority,rule_ids=';'.join(dict.fromkeys(x['rule'] for x in matches)),evidence_count=len(matches),evidence=json.dumps(matches,ensure_ascii=False))
            if len(text)<120:
                row.update(fetch_status='TOO_LITTLE_TEXT',priority='UNASSESSED',risk_score='',evidence_count=0,evidence='[]',rule_ids='')
            elif len(text)<500 and re.search(r'enable javascript|loading|just a moment|checking your browser',text,re.I):
                row.update(fetch_status='JS_OR_CHALLENGE',priority='UNASSESSED',risk_score='',evidence_count=0,evidence='[]',rule_ids='')
    except requests.RequestException as e:row.update(fetch_status='FETCH_ERROR',error=str(e)[:350])
    except Exception as e:row.update(fetch_status='PROCESS_ERROR',error=f'{type(e).__name__}: {str(e)[:300]}')
    return row

def report(rows,out):
    stats={s:sum(r['fetch_status']==s for r in rows) for s in sorted({r['fetch_status'] for r in rows})}
    lines=['# Multilingual Crypto Investment Website Triage','',f'Generated (UTC): {datetime.now(timezone.utc).isoformat()}','',f'Input websites: **{len(rows)}**. Fetch status counts: **{json.dumps(stats)}**.','', '> **No automated classification establishes fraud.** Unreachable pages, JavaScript shells and blocked requests are **unassessed**, not safe. Historical leads are not fresh verification.','', '| Domain | Language | Fetch | Score | Priority | Flags |','|---|---|---|---:|---|---|']
    for r in rows:
        lines.append('| '+ ' | '.join([r['domain'],r['language'] or 'Not assessed',r['fetch_status'],str(r['risk_score'] or '—'),r['priority'] or 'UNASSESSED',(r['rule_ids'] or '—').replace('|','/')])+' |')
    lines+=['','## Evidence and provenance','']
    for r in rows:
        lines+=['### '+r['domain'],'',f"URL: {r['requested_url']}  ",f"Fetch: {r['fetch_status']}  ",f"Prior note (unverified): {r['historical_lead_unverified'] or 'None'}",'']
        for m in json.loads(r['evidence'] or '[]')[:12]:lines.append(f"- **{m['rule']}**: {m['excerpt']}")
        lines.append('')
    (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    html_lines=['<!doctype html><html lang="en"><meta charset="utf-8"><title>Crypto research triage</title><style>body{font:15px system-ui;max-width:1250px;margin:30px auto;padding:0 18px;line-height:1.5}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ddd;padding:8px;text-align:left;vertical-align:top}th{background:#eee}code{overflow-wrap:anywhere}details{max-width:480px}small{color:#555}</style><h1>Crypto investment website triage</h1><p>22 supplied leads; scores are investigation priorities, not proof of fraud. Missing fetch ≠ legitimate.</p><table><thead><tr>'+''.join(f'<th>{html.escape(x)}</th>' for x in ['Domain','Language','Fetch','Score','Priority','Evidence','Historical lead (unverified)'])+'</tr></thead><tbody>']
    for r in rows:
        ev=json.loads(r['evidence'] or '[]');e='<details><summary>'+str(len(ev))+' matches</summary><ul>'+''.join('<li><b>'+html.escape(m['rule'])+'</b>: '+html.escape(m['excerpt'])+'</li>' for m in ev)+'</ul></details>'
        cells=[r['domain'],r['language'] or 'Not assessed',r['fetch_status'],str(r['risk_score'] or '—'),r['priority'] or 'UNASSESSED']
        html_lines.append('<tr>'+''.join('<td>'+html.escape(v)+'</td>' for v in cells)+'<td>'+e+'</td><td>'+html.escape(r['historical_lead_unverified'])+'</td></tr>')
    html_lines.append('</tbody></table></html>');(out/'report.html').write_text('\n'.join(html_lines),encoding='utf-8')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--urls',default=str(ROOT/'data/urls.txt'));p.add_argument('--timeout',type=float,default=12);p.add_argument('--workers',type=int,default=4);p.add_argument('--offline',action='store_true',help='Do not fetch: emit 22 unassessed leads with historical notes');p.add_argument('--seeded-offline',action='store_true',help='Analyze available user-provided excerpts and HTML, mark other sites unassessed');args=p.parse_args()
    urls=[];seen=set()
    for line in Path(args.urls).read_text().splitlines():
        if not line.strip() or line.lstrip().startswith('#'):continue
        host,normalized=normalize(line)
        if host not in seen:urls.append(normalized);seen.add(host)
    notes=json.loads((ROOT/'data/historical_leads.json').read_text())
    out=ROOT/'output';out.mkdir(exist_ok=True)
    if args.offline or args.seeded_offline:
        rows=[]
        for url in urls:
            host,_=normalize(url);r=dict.fromkeys(FIELDS,'');r.update(domain=host,requested_url=url,fetch_status='NOT_FETCHED_OFFLINE',checked_utc=datetime.now(timezone.utc).isoformat(),historical_lead_unverified=notes.get(host,{}).get('note',''),source_type='historical_lead_only');
            if args.seeded_offline:
                folder=ROOT/'data/seed_pages';path=next((folder/(host+ext) for ext in ('.html','.txt') if (folder/(host+ext)).exists()),None)
                if path:
                    raw=path.read_text(encoding='utf-8',errors='replace');title,body=extract(raw) if path.suffix=='.html' else ('',raw)
                    lang,counts=language(body);score,priority,matches=analyze(body)
                    r.update(fetch_status='USER_SUPPLIED_SNAPSHOT',source_type='user_supplied_snapshot_not_live',title=title,language=lang,language_counts=json.dumps(counts,ensure_ascii=False),risk_score=score,priority=priority,rule_ids=';'.join(dict.fromkeys(x['rule'] for x in matches)),evidence_count=len(matches),evidence=json.dumps(matches,ensure_ascii=False),content_sha256=hashlib.sha256(raw.encode()).hexdigest(),snapshot_path=str(path.relative_to(ROOT)))
            rows.append(r)
    else:
        rows_by_url={}
        with ThreadPoolExecutor(max_workers=max(1,min(args.workers,6))) as pool:
            jobs={pool.submit(row_for,url,args.timeout,ROOT/'snapshots',notes):url for url in urls}
            for future in as_completed(jobs):
                r=future.result();rows_by_url[jobs[future]]=r;print(f"[{len(rows_by_url)}/{len(urls)}] {r['domain']}: {r['fetch_status']} / {r['priority'] or 'UNASSESSED'}",flush=True)
        rows=[rows_by_url[u] for u in urls]
    extra_fields = [
        'search_engine', 'search_term', 'discovery_method',
        'red_flags', 'needs_investigation', 'urlscan_report',
        'similar_websites', 'takedown_status', 'notes'
    ]

    history = {}
    history_file = ROOT / 'data/search_history.csv'

    if history_file.exists():
        with history_file.open(encoding='utf-8-sig') as f:
            for item in csv.DictReader(f):
                host, _ = normalize(item['website_url'])
                history[host] = item

    for r in rows:
        h = history.get(r['domain'], {})
        r['search_engine'] = h.get('search_engine') or 'Unknown'
        r['search_term'] = h.get('search_term') or 'Unknown'
        r['discovery_method'] = h.get('discovery_method') or 'Unknown'
        r['red_flags'] = r['rule_ids'].replace('_', ' ').replace(';', '; ')
        r['priority'] = r['priority'] or 'UNASSESSED'
        r['needs_investigation'] = (
            'YES' if r['priority'] != 'LOW_REVIEW'
            else 'LOW PRIORITY'
        )
        r['urlscan_report'] = h.get('urlscan_report', '')
        r['similar_websites'] = h.get('similar_websites', '')
        r['takedown_status'] = h.get('takedown_status') or 'Unknown'
        r['notes'] = h.get('notes', '')

    FIELDS.extend(x for x in extra_fields if x not in FIELDS)

    # Simplified research report
    summary_fields = {
        'Website URL': 'requested_url',
        'Search Engine': 'search_engine',
        'Search Term': 'search_term',
        'Discovery Method': 'discovery_method',
        'Language': 'language',
        'Red Flags': 'red_flags',
        'Risk Score': 'risk_score',
        'Priority': 'priority',
        'Needs Investigation': 'needs_investigation',
        'Fetch Status': 'fetch_status',
        'URLscan Report': 'urlscan_report',
        'Similar Websites': 'similar_websites',
        'Takedown Status': 'takedown_status',
        'Notes': 'notes'
    }

    def safe_cell(value):
        value = str(value if value is not None else '')
        if value.lstrip().startswith(('=', '+', '-', '@')):
            return "'" + value
        return value

    with (out/'research_summary.csv').open(
        'w', newline='', encoding='utf-8-sig'
    ) as f:
        writer = csv.DictWriter(
            f, fieldnames=list(summary_fields)
        )
        writer.writeheader()

        for r in rows:
            writer.writerow({
                heading: safe_cell(r.get(key, ''))
                for heading, key in summary_fields.items()
            })

    print("Created output/research_summary.csv")

    with (out/'results.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=FIELDS);writer.writeheader();writer.writerows(rows)
    (out/'results.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False),encoding='utf-8')
    report(rows,out)
    print(f"Wrote {len(rows)} rows to {out}/results.csv, results.json, report.md and report.html")
if __name__=='__main__':main()