import asyncio,os,time,hashlib,hmac,xml.etree.ElementTree as ET,email.utils,datetime,re,json
import httpx,math
from .engine import TF,candles,num,contiguous

DELTA='https://api.india.delta.exchange/v2'
class Providers:
    def __init__(self,store=None):
        self.client=None;self.sem=asyncio.Semaphore(5);self.cache={};self.history_repair={};self.crypto_names={};self.crypto_names_at=0;self.health={};self.blocked=0;self.context_at=0;self.news=[];self.macro={};self.fundamentals={};self.crypto_symbols=set();self.crypto_at=0;self.market_status=None;self.marks={};self.ws_task=None
        self.directory_store=store;self.cg_blocked=0.;self.cg_failures=0
        self.restore_directory()
    def restore_directory(self):
        if self.directory_store is None:return
        try:
            rec=self.directory_store.load_coin_directory()
            if not rec:return
            at=float(rec['at']);raw=rec['names'];now=time.time()
            if not math.isfinite(at) or not 0<=now-at<172800 or not isinstance(raw,dict) or not raw:return
            if not all(isinstance(k,str) and k and isinstance(v,list) and v and all(isinstance(n,str) and n for n in v) for k,v in raw.items()):return
            self.crypto_names={k:set(v) for k,v in raw.items()};self.crypto_names_at=at
            self.directory_status('Restored last verified directory')
        except Exception:self.health['Coin directory cache']={'state':'Unavailable','at':time.time(),'detail':'Cache read failed; live verification still required'}
    def directory_status(self,detail):
        age=time.time()-self.crypto_names_at
        valid=bool(self.crypto_names) and 0<=age<172800
        self.health['Coin directory']={'state':'Cached' if valid else 'Unavailable','at':self.crypto_names_at if valid else time.time(),'detail':detail+ (f'; last verified {age/3600:.1f}h ago; expires at 48h' if valid else '; no usable verified directory')}
    def cg_throttled(self):return time.monotonic()<self.cg_blocked
    def cg_backoff(self,headers):
        self.cg_failures=min(7,self.cg_failures+1)
        wait=min(21600,900*2**(self.cg_failures-1))
        raw=headers.get('Retry-After','')
        try:server_wait=float(raw)
        except (ValueError,TypeError):
            try:server_wait=email.utils.parsedate_to_datetime(raw).timestamp()-time.time()
            except (ValueError,TypeError,OverflowError):server_wait=0
        if math.isfinite(server_wait):wait=max(wait,server_wait)
        self.cg_blocked=max(self.cg_blocked,time.monotonic()+wait)
    async def start(self):self.client=httpx.AsyncClient(timeout=12,headers={'User-Agent':'MarketIntelligenceTerminal/1.1','Accept':'application/json'},follow_redirects=False)
    async def close(self):
        if self.ws_task:
            self.ws_task.cancel();await asyncio.gather(self.ws_task,return_exceptions=True)
        await self.client.aclose()
    async def websocket(self):
        import websockets
        delay=2
        while True:
            try:
                async with websockets.connect('wss://public-socket.india.delta.exchange',open_timeout=10,ping_interval=20,ping_timeout=20,max_size=1048576) as ws:
                    await ws.send(json.dumps({'type':'subscribe','payload':{'channels':[{'name':'system_status'},{'name':'mark_price','symbols':['MARK:BTCUSD','MARK:ETHUSD']}]}}))
                    async for raw in ws:
                        d=json.loads(raw);kind=d.get('type');now=time.time()
                        if kind=='system_status':self.market_status=d.get('status')
                        if kind=='mark_price' and d.get('sy') in ('MARK:BTCUSD','MARK:ETHUSD'):
                            self.marks[d['sy'][5:]]={'price':num(d.get('p')),'timestamp':d.get('ts'),'received':now}
                        if kind in ('system_status','mark_price'):self.health['WebSocket']={'state':'Live','at':now};delay=2
            except asyncio.CancelledError:raise
            except Exception:self.health['WebSocket']={'state':'Unavailable; REST fallback','at':time.time()};self.market_status=None
            await asyncio.sleep(delay);delay=min(60,delay*2)
    async def get(self,url,params=None,headers=None,kind='Delta'):
        async with self.sem:
            failure='request failed'
            for attempt in range(3):
                if kind=='Delta' and self.blocked>time.monotonic():raise RuntimeError('Delta rate limit cooldown')
                if kind in ('CoinGecko','Coin directory') and self.cg_throttled():raise RuntimeError('CoinGecko shared rate limit cooldown')
                try:
                    r=await self.client.get(url,params=params,headers=headers)
                    if r.status_code==429:
                        delay=max(2,num(r.headers.get('X-RATE-LIMIT-RESET'),2000)/1000) if kind=='Delta' else 60
                        if kind=='Delta':self.blocked=time.monotonic()+delay
                        if kind in ('CoinGecko','Coin directory'):self.cg_backoff(r.headers)
                        raise RuntimeError('Rate limit; retry on later refresh')
                    r.raise_for_status();data=r.json()
                    if isinstance(data,dict) and (data.get('success') is False or data.get('status')=='error'):raise RuntimeError('Provider rejected request or entitlement unavailable')
                    self.health[kind]={'state':'Live','at':time.time()};return data
                except (httpx.HTTPError,ValueError,RuntimeError) as e:
                    failure=str(e) if isinstance(e,RuntimeError) else f'HTTP {e.response.status_code}' if isinstance(e,httpx.HTTPStatusError) else 'network timeout' if isinstance(e,httpx.TimeoutException) else type(e).__name__
                    self.health[kind]={'state':'Unavailable','at':time.time(),'detail':failure}
                    if isinstance(e,RuntimeError) or isinstance(e,httpx.HTTPStatusError) and e.response.status_code<500:break
                    if attempt<2:await asyncio.sleep(2**attempt)
            raise RuntimeError(kind+': '+failure)
    async def products(self):
        out={};cursor=None;seen=set()
        for _ in range(100):
            q={'page_size':100,'contract_types':'futures,perpetual_futures','states':'live'}
            if cursor:q['after']=cursor
            d=await self.get(DELTA+'/products',q)
            for p in d['result']:out[p['symbol']]=p
            cursor=(d.get('meta') or {}).get('after')
            if not cursor:return out
            if cursor in seen:raise RuntimeError('Repeated pagination cursor')
            seen.add(cursor)
        raise RuntimeError('Product pagination exceeded safe limit')
    async def tickers(self):
        d=await self.get(DELTA+'/tickers',{'contract_types':'futures,perpetual_futures'});return {p['symbol']:p for p in d['result']}
    async def history(self,symbol,tf,count=350,start=None,end=None):
        step=TF[tf]; now=int(time.time());end=now if end is None else int(end);key=(symbol,tf);cached=self.cache.get(key,[]) if start is None else [];begin=int(start) if start is not None else max(end-step*(count+5),cached[-1]['time']-step if cached else 0)
        if cached and cached[-1]['time']+2*step>now and contiguous(cached,step,min(count,210)) and start is None:return cached[-count:]
        rows=list(cached); pos=begin
        while pos<end:
            until=min(end,pos+step*1800);d=await self.get(DELTA+'/history/candles',{'symbol':symbol,'resolution':tf,'start':pos,'end':until});rows.extend(d['result']);pos=until
        rows=candles(rows,step,min(now,end));
        if start is None and not contiguous(rows,step,min(count,210)) and self.history_repair.get(key)!=now//step:
            self.history_repair[key]=now//step
            # One bounded full-window repair per closed-candle period; never invent candles.
            d=await self.get(DELTA+'/history/candles',{'symbol':symbol,'resolution':tf,'start':max(0,end-step*(count+5)),'end':end});rows=candles(rows+d['result'],step,min(now,end))
        if start is None:
            self.cache[key]=rows[-max(count,350):]
            if len(self.cache)>450:
                old=next(iter(self.cache));self.cache.pop(old);self.history_repair.pop(old,None)
        return rows[-count:] if start is None else rows
    async def account(self):
        key=os.getenv('DELTA_API_KEY');secret=os.getenv('DELTA_API_SECRET')
        if not key or not secret or os.getenv('DELTA_READ_ONLY','false').lower()!='true':raise RuntimeError('Read-only access not enabled')
        path='/v2/wallet/balances';ts=str(int(time.time()));signature=hmac.new(secret.encode(),('GET'+ts+path).encode(),hashlib.sha256).hexdigest()
        return (await self.get('https://api.india.delta.exchange'+path,headers={'api-key':key,'timestamp':ts,'signature':signature},kind='Delta account'))['result']
    async def telegram(self,msg):
        if os.getenv('TELEGRAM_ENABLED','false').lower()!='true':raise RuntimeError('Telegram disabled')
        token=os.getenv('TELEGRAM_BOT_TOKEN');chat=os.getenv('TELEGRAM_CHAT_ID')
        if not token or not chat:raise RuntimeError('Telegram credentials missing')
        try:
            r=await self.client.post('https://api.telegram.org/bot'+token+'/sendMessage',json={'chat_id':chat,'text':msg[:3900],'disable_web_page_preview':True});r.raise_for_status()
            if not r.json().get('ok'):raise ValueError('Rejected')
            self.health['Telegram']={'state':'Live','at':time.time()}
        except Exception:
            self.health['Telegram']={'state':'Unavailable','at':time.time()};raise RuntimeError('Telegram delivery unconfirmed') from None
    async def refresh_context(self):
        now=time.time()
        if now-self.context_at<900:return
        self.context_at=now
        key=os.getenv('TWELVE_DATA_API_KEY')
        if key:
            async def td():
                out={}
                for sym in ('BTC/USD','ETH/USD','USD/INR','XAU/USD','SPY'):
                    try:
                        d=await self.get('https://api.twelvedata.com/time_series',{'symbol':sym,'interval':'1h','outputsize':25,'apikey':key},kind='Twelve Data');v=d['values'];out[sym]={'change':float(v[0]['close'])/float(v[-1]['close'])-1,'price':float(v[0]['close']),'timestamp':v[0]['datetime'],'retrieved':now}
                    except Exception:out[sym]={'state':'Unavailable'}
                try:out['usage']=await self.get('https://api.twelvedata.com/api_usage',{'apikey':key},kind='Twelve Data')
                except Exception:pass
                self.macro=out
        else:
            async def td():self.health['Twelve Data']={'state':'Not configured'}
        async def cg():
            if self.cg_throttled():
                self.health['CoinGecko']={'state':'Cached' if self.fundamentals else 'Unavailable','at':self.crypto_at or now,'detail':'Shared rate limit cooldown; fundamental data not refreshed'};return
            try:
                d=await self.get('https://api.coingecko.com/api/v3/coins/markets',{'vs_currency':'usd','per_page':250,'page':1},headers={'x-cg-demo-api-key':os.getenv('COINGECKO_API_KEY')} if os.getenv('COINGECKO_API_KEY') else None,kind='CoinGecko'); counts={}
                if not isinstance(d,list) or not d:raise ValueError('Invalid markets response')
                for r in d:counts[r['symbol'].upper()]=counts.get(r['symbol'].upper(),0)+1
                self.fundamentals={r['symbol'].upper():{k:r.get(k) for k in ('id','name','symbol','market_cap','fully_diluted_valuation','circulating_supply','max_supply','price_change_percentage_24h','last_updated')} for r in d if counts[r['symbol'].upper()]==1}
                self.crypto_symbols=set(self.fundamentals);self.crypto_at=time.time();self.cg_failures=0
            except Exception:
                self.health['CoinGecko']={'state':'Cached' if self.fundamentals else 'Unavailable','at':self.crypto_at or now,'detail':'Market refresh failed; fundamental data not refreshed'}
        async def crypto_directory():
            age=now-self.crypto_names_at
            if self.crypto_names and 0<=age<86400:return
            if self.cg_throttled():self.directory_status('Shared rate limit cooldown');return
            try:
                data=await self.get('https://api.coingecko.com/api/v3/coins/list',headers={'x-cg-demo-api-key':os.getenv('COINGECKO_API_KEY')} if os.getenv('COINGECKO_API_KEY') else None,kind='Coin directory')
                if not isinstance(data,list) or not data:raise ValueError('Invalid coin directory')
                names={}
                for item in data:
                    sym=item['symbol'].upper();name=re.sub(r'[^a-z0-9]','',item['name'].lower())
                    if not sym or not name:continue
                    names.setdefault(sym,set()).add(name)
                if not names:raise ValueError('Empty coin directory')
                self.crypto_names=names;self.crypto_names_at=time.time();self.cg_failures=0
                if self.directory_store is not None:
                    try:
                        self.directory_store.save_coin_directory({'at':self.crypto_names_at,'names':{k:sorted(v) for k,v in names.items()}})
                        self.health['Coin directory cache']={'state':'Saved','at':self.crypto_names_at,'detail':'PostgreSQL' if self.directory_store.pg else 'SQLite; Render may discard on redeploy'}
                    except Exception:self.health['Coin directory cache']={'state':'Unavailable','at':time.time(),'detail':'Cache write failed; live directory still in memory'}
            except Exception:self.directory_status('Directory refresh failed')
        async def coin_context():
            # Directory has priority; avoid two simultaneous requests on a shared quota.
            await crypto_directory();await cg()
        async def feeds():
            items=[];successful=0
            for source,url in [('Federal Reserve','https://www.federalreserve.gov/feeds/press_all.xml'),('CoinDesk','https://www.coindesk.com/arc/outboundfeeds/rss/'),('Cointelegraph','https://cointelegraph.com/rss')]:
                try:
                    r=await self.client.get(url);r.raise_for_status();root=ET.fromstring(r.content);successful+=1
                    for x in root.findall('.//item')[:25]:
                        title=x.findtext('title','').strip();link=x.findtext('link','');dt=email.utils.parsedate_to_datetime(x.findtext('pubDate',''));ts=dt.timestamp()
                        if not title or ts>now+300 or now-ts>86400*3:continue
                        words=title.lower();bull=any(z in words for z in ('rally','surge','approval','inflows','adoption'));bear=any(z in words for z in ('hack','exploit','crash','outflows','lawsuit','ban '));critical=any(z in words for z in ('hack','exploit','emergency','bankruptcy','interest rate decision','fomc statement'))
                        assets=[s for s,aliases in [('BTC',('bitcoin','btc')),('ETH',('ethereum','ether','eth')),('SOL',('solana','sol'))] if any(re.search(r'\b'+z+r'\b',words) for z in aliases)]
                        items.append({'headline':title,'source':source,'url':link if link.startswith('https://') else '', 'time':ts,'sentiment':'Uncertain' if bull==bear else 'Bullish' if bull else 'Bearish','severity':'High' if critical else 'Low','assets':assets,'verification':'Publisher RSS; content not independently verified','horizon':'Unvalidated'})
                except Exception:continue
            seen=set();self.news=[]
            for x in sorted(items,key=lambda x:-x['time']):
                k=re.sub(r'\W+','',x['headline'].lower());
                if k not in seen:self.news.append(x);seen.add(k)
            self.health['News']={'state':'Live' if successful else 'Unavailable','at':now,'feeds':successful}
        await asyncio.gather(td(),feeds(),coin_context())
    def context(self,asset,direction):
        desired='Bullish' if direction=='LONG' else 'Bearish';recent=[x for x in self.news if asset in x['assets'] and time.time()-x['time']<21600 and x['sentiment']!='Uncertain'];m=[self.macro.get(k,{}) for k in ('BTC/USD','ETH/USD')];vals=[x['change'] for x in m if 'change' in x and time.time()-x['retrieved']<1800];return {'news': all(x['sentiment']==desired for x in recent) if recent else None,'macro':all(v>0 if direction=='LONG' else v<0 for v in vals) if len(vals)==2 else None}
