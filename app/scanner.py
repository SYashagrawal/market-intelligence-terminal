import asyncio,time,uuid,os,datetime
from .engine import *
from .providers import Providers

class Scanner:
    def __init__(self,store,api):
        self.store=store;self.api=api;self.lock=asyncio.Lock();self.rows=[];self.products={};self.tickers={};self.stats={'state':'Idle','discovered':0,'eligible':0,'liquid':0,'analysed':0,'waiting':0,'rejected':0,'long':0,'short':0,'last':None,'next':None};self.last_quotes=0;self.task=None;self.stop=False;self.last_monitor=0;self.started=time.time()
    @property
    def cfg(self):return self.store.data['settings']
    def limits(self,mode='real'):
        c=self.cfg;tr=[t for t in self.store.data['trades'] if t['mode']==mode];active=[t for t in tr if t['state']=='Open'];closed=[t for t in tr if t['state']=='Closed'];day=int((time.time()+19800)//86400);daily=sum(e['net'] for t in tr for e in t.get('exits',[]) if int((e['at']+19800)//86400)==day);losses=0
        for t in sorted(closed,key=lambda t:-t.get('exit_at',0)):
            if t.get('realized',0)<0:losses+=1
            else:break
        budget=(c['capital'] if mode=='real' else c['paper_capital']+sum(t.get('realized',0) for t in tr))-sum(t['margin']*t['remaining']/t['qty'] for t in active);risk_left=c['portfolio_risk']-sum(t['risk']*t['remaining']/t['qty'] for t in active)
        reason='Daily loss limit' if daily<=-c['daily_loss'] else 'Maximum open positions' if len(active)>=c['max_positions'] else 'Portfolio risk exhausted' if risk_left<=0 else 'Consecutive-loss cooldown' if losses>=c['cooldown_losses'] and closed and time.time()-max(t.get('exit_at',0) for t in closed)<3600 else ''
        return budget,risk_left,reason
    async def notify(self,key,message):
        alerts=self.store.data['alerts'];old=alerts.get(key)
        if old and (old['state']=='Sent' or old['state']=='Unconfirmed' or time.time()-old['time']<60):return
        if os.getenv('TELEGRAM_ENABLED','false').lower()!='true':return
        alerts[key]={'state':'Pending','time':time.time(),'message':message[:3900]};self.store.save()
        try:await self.api.telegram(message);alerts[key]['state']='Sent'
        except RuntimeError:alerts[key]['state']='Unconfirmed' # timeout might have sent; avoid duplicate automatic retry
        self.store.save()
    def fresh(self,t):
        ts=num(t.get('timestamp'));now=time.time()
        if ts and ts>1e15:ts/=1e6
        elif ts and ts>1e12:ts/=1000
        return ts is not None and -10<=now-ts<=120
    def eligible(self,p):
        if p.get('contract_type') not in ('futures','perpetual_futures') or p.get('state')!='live' or p.get('trading_status')!='operational':return 'Inactive or not futures'
        tags={str(x).lower() for x in (p.get('product_specs') or {}).get('tags',[])};asset=(p.get('underlying_asset') or {}).get('symbol','').upper()
        if tags & {'rwa','stocks','equity','forex','commodities','commodity','stock','indices','etf','tokenized_stocks'} or asset in ('XAUT','PAXG','SLVON','OIL','SPX','GOLD','SILVER'):return 'Non-crypto underlying'
        if asset not in {'BTC','ETH','SOL','XRP','ADA','DOGE','BNB','AVAX','LINK','LTC','BCH','DOT','TRX','XMR','UNI','SUI','NEAR','ETC','HBAR','ATOM','FIL','APT','ARB','OP','AAVE','INJ'} and (time.time()-self.api.crypto_at>3600 or asset not in self.api.crypto_symbols):return 'Crypto classification unverified (CoinGecko coverage limited)'
        try:spec(p)
        except ValueError as e:return str(e)
        return ''
    async def scan(self):
        if self.lock.locked():return
        async with self.lock:
            c=dict(self.cfg);self.stats.update(state='Discovering',analysed=0,waiting=0,rejected=0,long=0,short=0,eligible=0,liquid=0);self.rows=[]
            try:
                await self.api.refresh_context();self.products=await self.api.products();self.tickers=await self.api.tickers();self.last_quotes=time.time();self.stats['discovered']=len(self.products);queue=[]
                for sym,p in self.products.items():
                    t=self.tickers.get(sym,{});reason=self.eligible(p);q=t.get('quotes') or {};a=num(q.get('best_ask'));b=num(q.get('best_bid'));turn=num(t.get('turnover_usd'),0)
                    if not reason:
                        self.stats['eligible']+=1
                        if not self.fresh(t):reason='Stale or missing ticker timestamp'
                        elif turn<c['min_turnover']:reason='Low turnover'
                        elif not a or not b or a<b or (a-b)/((a+b)/2)*10000>c['max_spread_bps']:reason='Missing or wide bid/ask'
                    if reason:self.rows.append({'symbol':sym,'status':'Rejected','reason':reason,'price':num(t.get('close'))})
                    else:queue.append((sym,p,t,turn))
                queue.sort(key=lambda x:-x[3]);self.stats.update(state='Analysing',liquid=len(queue));budget,riskleft,block=self.limits();c['risk']=min(c['risk'],max(riskleft,0));
                if c['news_blackout'] and any(n['severity']=='High' and n['source']=='Federal Reserve' and time.time()-n['time']<c['news_blackout_minutes']*60 for n in self.api.news):block='Recent high-impact Fed release'
                async def analyse(sym,p,t,_):
                    try:
                        # Native 15m/1h core; all eight intervals available in coin view.
                        a,b=await asyncio.gather(self.api.history(sym,'15m'),self.api.history(sym,'1h'))
                        if not contiguous(a,900) or not contiguous(b,3600):raise ValueError('Insufficient contiguous candle history')
                        if time.time()-(a[-1]['time']+900)>1800 or time.time()-(b[-1]['time']+3600)>7200:raise ValueError('Stale closed candle history')
                        i,h=indicators(a),indicators(b);asset=p['underlying_asset']['symbol'].upper();row=setup(p,t,i,h,c,lambda d:self.api.context(asset,d),budget);row.update(symbol=sym,created=time.time(),expires=time.time()+900,alignment={'15m':i['trend'],'1h':h['trend']},indicators=i,derivatives={k:t.get(k) for k in ('oi','funding_rate','mark_price','spot_price','quotes')})
                        if block or c['kill'] or self.api.market_status=='maintenance' or any(t0['state']=='Open' and t0['mode']=='real' and t0['symbol']==sym for t0 in self.store.data['trades']):row.update(status='Rejected',reason=block or 'Kill switch / existing exposure')
                        if not self.fresh(t):row.update(status='Rejected',reason='Quote expired during scan')
                        if row['status']=='Qualified':
                            row['id']=hashlib.sha256(f'{sym}:{row["direction"]}:{row["strategy"]}:{a[-1]["time"]}'.encode()).hexdigest()[:20];old=next((x for x in self.store.data['signals'] if x['id']==row['id']),None)
                            if old:row['created']=old['created'];row['expires']=old['expires'];row['status']=old['status'] if old['status']!='Qualified' else ('Expired' if time.time()>old['expires'] else 'Qualified')
                            else:self.store.data['signals'].append(row.copy());self.store.data['signals']=self.store.data['signals'][-1000:];self.store.save();await self.notify('signal:'+row['id'],f"MARKET INTELLIGENCE TERMINAL\n{sym} {row['direction']} | {row['strategy']}\nEntry {row['entry']} | Stop {row['stop']} | Target {row['target']}\nScore {row['score']}/100 (not probability) | Net R/R {row['rr']:.2f}\nPlanned risk INR {row['risk']:.2f}\nManual decision only. {os.getenv('APP_BASE_URL','')}")
                        self.stats['analysed']+=1;return row
                    except (ValueError,RuntimeError,KeyError,ZeroDivisionError) as e:
                        self.stats['waiting']+=int('history' in str(e) or isinstance(e,RuntimeError));return {'symbol':sym,'status':'Rejected','reason':str(e),'price':num(t.get('close'))}
                for pos in range(0,len(queue),8):
                    if time.time()-self.last_quotes>40:
                        self.tickers=await self.api.tickers();self.last_quotes=time.time()
                    self.rows.extend(await asyncio.gather(*(analyse(sym,p,self.tickers.get(sym,t),turn) for sym,p,t,turn in queue[pos:pos+8])))
                self.rows.sort(key=lambda r:(r['status']=='Qualified',r.get('score',0)),reverse=True);self.stats.update(state='Complete',last=time.time(),rejected=sum(r['status']=='Rejected' for r in self.rows),long=sum(r['status']=='Qualified' and r['direction']=='LONG' for r in self.rows),short=sum(r['status']=='Qualified' and r['direction']=='SHORT' for r in self.rows))
            except Exception as e:self.stats.update(state='Unavailable',error=type(e).__name__)
            finally:self.stats['next']=time.time()+self.cfg['interval'];self.store.save()
    async def monitor(self):
        active=[t for t in self.store.data['trades'] if t['state']=='Open'];signals=[x for x in self.store.data['signals'] if x['status']=='Qualified'];now=time.time()
        if not active and not signals and not self.products:return
        try:quotes=await self.api.tickers();self.tickers.update(quotes);self.last_quotes=now
        except RuntimeError:
            for t in active:t['recommendation']='DATA UNAVAILABLE'
            return
        for x in signals:
            q=quotes.get(x['symbol'],{});px=num(q.get('close'));s=1 if x['direction']=='LONG' else -1;status='Expired' if now>x['expires'] else 'Invalidated' if px and self.fresh(q) and s*(px-x['stop'])<=0 else 'Qualified'
            if status!='Qualified':x['status']=status;await self.notify(x['id']+status,f"{x['symbol']} signal {status}")
        for t in active:
            q=quotes.get(t['symbol'],{});book=q.get('quotes') or {};price=num(book.get('best_bid' if t['direction']=='LONG' else 'best_ask'))
            if not price or not self.fresh(q):t['recommendation']='DATA UNAVAILABLE';continue
            gross,net,_=pnl(t['entry'],price,t['remaining'],t['direction'],t['multiplier'],t['fx'],t['fee'],t['slip'],t['funding']);t.update(price=price,gross=gross,unrealized=net,last_seen=now);st=trade_status(t,price)
            if st!=t.get('recommendation'):
                t['recommendation']=st;await self.notify(t['id']+st,f"{t['symbol']} {t['mode']} | {st}\nPrice {price} | Estimated open P&L INR {net:.2f}\nNo exchange order placed.")
            if t['mode']=='paper' and st in ('STOP-LOSS REACHED','TARGET REACHED'):self.exit(t,price,t['remaining'])
            elif t['mode']=='paper' and st=='PARTIAL EXIT CONSIDERATION':
                step=t.get('step',1);part=math.floor(t['remaining']*self.cfg['partial_pct']/100/step)*step
                if 0<part<t['remaining']:self.exit(t,price,part)
            elif st=='MOVE STOP TO BREAKEVEN CONSIDERATION' and t['mode']=='paper':
                side=1 if t['direction']=='LONG' else -1
                if side*(t['entry']-t['stop'])>0:t['stop']=t['entry']
        self.store.save()
    def exit(self,t,price,qty):
        if not (0<qty<=t['remaining'] and price>0 and qty%t.get('step',1)==0):raise ValueError('Invalid exit quantity or price')
        _,net,_=pnl(t['entry'],price,qty,t['direction'],t['multiplier'],t['fx'],t['fee'],t['slip'],t['funding']);t['realized']+=net;t['remaining']-=qty;t['exit_at']=time.time();t['partial_done']=True;t.setdefault('exits',[]).append({'price':price,'qty':qty,'net':net,'at':time.time()})
        if t['remaining']==0:t.update(state='Closed',unrealized=0)
        self.store.save()
    async def loop(self):
        while not self.stop:
            try:
                if time.time()-self.last_monitor>15:await self.monitor();self.last_monitor=time.time()
                if self.cfg['auto'] and time.time()>=(self.stats['next'] or 0) and not self.lock.locked():self.task=asyncio.create_task(self.scan());self.stats['next']=time.time()+self.cfg['interval']
            except Exception:self.stats['monitor_error']='Monitoring failed; check provider/database'
            await asyncio.sleep(3)
