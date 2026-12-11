import asyncio,time,uuid,os,datetime,re
from .engine import *
from .providers import Providers
from .entry import latest_closed,watch_candidate,refine_entry,WATCH_LIMIT,WATCH_INTERVAL
from .timing import short_context,exhaustion_reason,research_setup,FAST_BATCH
from .streamlined import streamlined_setup,StructuredRejection,classic_scores,score_paper_setup,PAPER_SCORE_MIN

class Scanner:
    def __init__(self,store,api,streamlined=False):
        self.streamlined=streamlined
        self.store=store;self.api=api;self.lock=asyncio.Lock();self.rows=[];self.products={};self.tickers={};self.stats={'state':'Idle','discovered':0,'eligible':0,'liquid':0,'analysed':0,'attempted':0,'data_failed':0,'no_setup':0,'watchlist':0,'excluded':0,'waiting':0,'rejected':0,'long':0,'short':0,'last':None,'next':None};self.last_quotes=0;self.task=None;self.stop=False;self.last_monitor=0;self.started=time.time();self.last_watch=0;self.watch_task=None;self.watch_times={};self.stats.update(watch_checked=0,watch_last=None,watch_next=None,watch_error=None,watch_tracked=0,watch_promoted=0)
        self.fast_rows={};self.fast_times={};self.stats.update(fast_checked=0,fast_attempted=0,fast_last=None,fast_pending=0,fast_error=None)
    @property
    def cfg(self):return self.store.data['settings']
    def limits(self,mode='real'):
        c=self.cfg;tr=[t for t in self.store.data['trades'] if t['mode']==mode];active=[t for t in tr if t['state']=='Open'];closed=[t for t in tr if t['state']=='Closed'];day=int((time.time()+19800)//86400);daily=sum(e['net'] for t in tr for e in t.get('exits',[]) if int((e['at']+19800)//86400)==day);losses=0
        for t in sorted(closed,key=lambda t:-t.get('exit_at',0)):
            if t.get('realized',0)<0:losses+=1
            else:break
        budget=(c['capital'] if mode=='real' else c['paper_capital']+sum(t.get('realized',0) for t in tr))-sum(t['margin']*t['remaining']/t['qty'] for t in active);reserved=sum(t['risk']*t['remaining']/t['qty'] for t in active);risk_left=max(0.,min(c['portfolio_risk'],c['daily_loss']+min(0.,daily))-reserved)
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
        asset_data=p.get('underlying_asset') or {};asset=str(asset_data.get('symbol','')).upper();symbol=str(p.get('symbol','')).upper()
        tags={re.sub(r'[^a-z0-9]+','_',str(x).lower()).strip('_') for x in (p.get('product_specs') or {}).get('tags',[]) or []}
        text=' '.join(str(v or '') for v in (asset_data.get('name'),p.get('description'),p.get('name'))).lower()
        noncrypto={'rwa','stocks','equity','forex','commodities','commodity','stock','indices','etf','tokenized_stocks','tokenised_stocks','us_stocks','stock_futures','tradfi','equities'}
        stock_symbols={'NVDA','AAPL','COIN','META','SPY','CRCL','AMZN','TSLA','MSFT','GOOGL','GOOG','QQQ','MSTR','HOOD','AMD','NFLX','PLTR','ANT'}
        if tags & noncrypto or any(t.startswith(('rwa_','stock_','equity_','tokenized_stock','tokenised_stock')) for t in tags) or asset in {'XAUT','PAXG','SLVON','OIL','SPX','GOLD','SILVER','XAU','XAG'} or (symbol.endswith('BUSD') and symbol[:-4] in stock_symbols) or re.search(r'\b(tokeni[sz]ed (?:stock|equity)|stock futures?|equities|etf|nvidia|apple inc|coinbase global|meta platforms|tesla inc|amazon\.com)\b',text):return 'Excluded: non-crypto underlying'
        # A token ticker alone is insufficient: match asset name to full coin directory or known crypto identifiers.
        known={'BTC','ETH','SOL','XRP','ADA','DOGE','BNB','AVAX','LINK','LTC','BCH','DOT','TRX','XMR','UNI','SUI','NEAR','ETC','HBAR','ATOM','FIL','APT','ARB','OP','AAVE','INJ','SOLV','ETHFI','TON','POL','ALGO','ICP','PEPE','SHIB','WIF','BONK','SEI','TIA','JUP','JTO','ENA','ONDO','RENDER','FET','WLD','MKR','LDO','CRV','DYDX','GRT','RUNE','STX','IMX','SAND','MANA','AXS','ZEC','DASH','COMP','SNX','SUSHI','PENDLE','PYTH','STRK','ZK','NOT','XLM','KAS','VET','EOS','XTZ','BTT','FLOW','S','HYPE','TRUMP','PENGU','W','ORDI','SATS','NEO','THETA','AR','EGLD','IOTA','KAVA','ZRO','MNT','AERO','BERA','TAO','QNT','CAKE','GALA','ACH','CHZ','ENS','BAT','1INCH','ZRX','LRC','MINA','CELO','ROSE','ANKR','JASMY','BLUR','APE','MEME','TURBO','FLOKI','BRETT','BOME','MEW','POPCAT','MOODENG','PNUT','ACT','VIRTUAL','AI16Z','FARTCOIN','KAITO','IP','MOVE','SAGA','DYM','ALT','ZETA','PORTAL','PIXEL','AEVO','OMNI','REZ','LISTA','IO','ZENT','BIGTIME','ACE','NTRN','MANTA','XAI','WOO','GMT','MASK','LPT','API3','UMA','YFI','BAL','BAND','ICX','ONT','KSM','WAVES','RVN','COTI','SKL','STORJ','OCEAN','NKN','CELR','IOTX','QTUM','ZEN','RSR','DENT','HOT','ONE','CKB','SXP','CFX','ORDI','LUNA','LUNC','USTC','XEC','WAXP','DCR','DGB','COMP','TRB','GLM','SSV','RPL','METIS','AUDIO','LQTY','HIGH','MAGIC','ILV','GAS','FLUX','AGLD','CYBER','ARKM','NMR','OXT','PERP','GMX','GNS','BLZ','BICO','STG','RDNT','HOOK','ID','T','ACH','ALICE','CTSI','C98','HFT','JOE','MDT','RLC','DUSK','BNT','KNC','ENJ','YGG','SPELL','PEOPLE','1000PEPE','1000SHIB','1000BONK'}
        name=re.sub(r'[^a-z0-9]','',str(asset_data.get('name') or '').lower());directory=getattr(self.api,'crypto_names',{}) if time.time()-getattr(self.api,'crypto_names_at',0)<172800 else {}
        verified=bool(name and name in directory.get(asset,set()))
        # Exclude unknown BUSD-style stock tokens unless underlying is a known crypto.
        if (symbol.endswith('BUSD') and symbol!=asset+'USD') or (asset not in known and (not verified or symbol.endswith('BUSD'))):return 'Crypto classification unverified (asset identity not confirmed)'
        try:spec(p)
        except ValueError as e:return str(e)
        return ''
    def block_reason(self,sym,c):
        _,_,reason=self.limits()
        if c['kill'] or self.cfg['kill']:return 'Kill switch'
        if self.api.market_status=='maintenance':return 'Exchange maintenance'
        if reason:return reason
        if any(t['state']=='Open' and t['mode']=='real' and t['symbol']==sym for t in self.store.data['trades']):return 'Existing exposure'
        if c['news_blackout'] and any(n['severity']=='High' and n['source']=='Federal Reserve' and time.time()-n['time']<c['news_blackout_minutes']*60 for n in self.api.news):return 'Recent high-impact Fed release'
        return ''
    def quote_reason(self,p,t,c):
        reason=self.eligible(p)
        if reason:return reason
        if not self.fresh(t):return 'Stale or missing ticker timestamp'
        if num(t.get('turnover_usd'),0)<c['min_turnover']:return 'Low turnover'
        q=t.get('quotes') or {};a=num(q.get('best_ask'));b=num(q.get('best_bid'))
        if not a or not b or a<b or (a-b)/((a+b)/2)*10000>c['max_spread_bps']:return 'Missing or wide bid/ask'
        return ''
    def signal_quote_reason(self,row,q):
        if not self.fresh(q):return 'Signal quote unavailable or stale'
        if row.get('trigger_tf')=='5m' and any(not 0<=time.time()-ts<TF[tf] for tf,ts in row.get('confirmation_times',{}).items()):return 'Execution or context candle changed'
        book=q.get('quotes') or {};a=num(book.get('best_ask'));b=num(book.get('best_bid'))
        if not a or not b or a<b or (a-b)/((a+b)/2)*10000>self.cfg['max_spread_bps']:return 'Missing or wide bid/ask'
        d=1 if row['direction']=='LONG' else -1;e=a if d==1 else b;exit_px=b if d==1 else a
        if d*(exit_px-row['stop'])<=0 or d*(exit_px-row['target'])>=0:return 'Stop or target already reached'
        atr=num(row.get('entry_atr'),0)
        if atr and abs(e-row['entry'])>.6*atr:return 'Entry price moved away; revalidation required'
        if abs(e-row['stop'])/e*100>min(1.,self.cfg['max_stop_pct'])+1e-9:return 'Current entry exceeds stop distance cap'
        if all(k in row for k in ('multiplier','fx','fee','funding')):
            slip=(self.cfg['slippage_bps']+(a-b)/((a+b)/2)*5000)/10000
            _,loss,_=pnl(e,row['stop'],1,row['direction'],row['multiplier'],row['fx'],row['fee'],slip,row['funding'])
            _,reward,_=pnl(e,row['target'],1,row['direction'],row['multiplier'],row['fx'],row['fee'],slip,row['funding'])
            if loss>=0 or reward/(-loss)+1e-9<MIN_NET_RR:return 'Current net reward below economic floor'
        return ''
    async def confirm_entry(self,row,p,t,i,h,c,budget,left,asset):
        sym=row['symbol'];wide=row.get('reason','').startswith('Structural stop exceeds')
        try:
            f,g=await asyncio.gather(self.api.history(sym,'5m'),self.api.history(sym,'4h'))
            if not latest_closed(f,'5m',time.time()) or not latest_closed(g,'4h',time.time()):raise ValueError('Latest 5m/4h candle pending')
            fi,gi=indicators(f),indicators(g);row['confirmation_times']={'5m':f[-1]['time']+300,'4h':g[-1]['time']+14400}
            for tf,x in (('5m',fi),('4h',gi)):
                row['alignment'][tf]=x['trend'];reason=extra_confirmation(x,row['direction'],tf,row.get('qualification_path','Strict'))
                if reason:return {**row,'status':'Watchlist','reason':reason}
            m=await self.api.history(sym,'1m')
            mi,three=short_context(m,time.time())
            timing=exhaustion_reason(row['direction'],fi,mi,three,m)
            if timing:return {**row,'status':'Watchlist','reason':timing}
            row['timing_review_at']=time.time();row['confirmation_times']['1m']=m[-1]['time']+60
            if wide:
                try:row=refine_entry(p,t,row,i,h,fi,mi,f,m,c,self.api.context(asset,row['direction']),budget,left)
                except ValueError as e:return {**row,'status':'Watchlist','reason':'Refinement: '+str(e)}
                row['entry_atr']=mi['atr'];row['alignment']['1m']=mi['trend']
            if not self.fresh(t):return {**row,'status':'Rejected','reason':'Quote expired during extended confirmation'}
            return {**row,'status':'Qualified','reason':'Parent strategy, entry confirmation and estimated risk passed','revalidated_at':time.time()}
        except (RuntimeError,ValueError,KeyError,TypeError,IndexError) as e:
            return {**row,'status':'Watchlist','reason':'Entry confirmation unavailable: '+str(e)}
    async def evaluate_candidates(self,sym,p,t,a,i,h,c,budget,left,asset):
        if self.streamlined:
            scores=classic_scores(i,h,t);best=max(scores,key=scores.get)
            base={'symbol':sym,'parent_time':a[-1]['time'],'analysis_state':'Analysed','created':time.time(),'price':num(t.get('close')),'entry_path':'15m context / 5m execution','classic_scores':scores,'core_score':scores[best],'diagnostic_core_score':scores[best],'paper_direction':best,'paper_core_score':scores[best]}
            reason=self.quote_reason(p,t,c)
            if reason:return {**base,'status':'Rejected','reason':reason,'paper_reason':reason}
            try:
                f,hr,g=await asyncio.gather(self.api.history(sym,'5m'),self.api.history(sym,'1h'),self.api.history(sym,'4h'))
                now=time.time();series={'5m':f,'15m':a,'1h':hr,'4h':g};prepared=tuple(indicators(series[k]) for k in ('5m','15m','1h','4h'))
                scores=classic_scores(prepared[1],prepared[2],t);best=max(scores,key=scores.get)
                base.update(classic_scores=scores,core_score=scores[best],diagnostic_core_score=scores[best],paper_direction=best,paper_core_score=scores[best])
                if scores[best]>=PAPER_SCORE_MIN:
                    pb,pl,pr=self.limits('paper');pr=self.paper_block_reason(sym,c) or pr
                    if pr:base['paper_reason']=pr
                    else:
                        pcfg={**c,'capital':c['paper_capital']+sum(x.get('realized',0) for x in self.store.data['trades'] if x['mode']=='paper')}
                        try:
                            preview=score_paper_setup(p,t,series,pcfg,lambda d:self.api.context(asset,d),now,pb,pl,best,prepared=prepared)
                            base.update(paper_reason='Risk checks passed at scan; fresh recheck on click',paper_preview={k:preview[k] for k in ('entry','stop','target','rr','stop_distance_pct','risk')})
                        except (ValueError,KeyError,TypeError,ZeroDivisionError) as ex:base['paper_reason']=str(ex)
                reason=self.block_reason(sym,c)
                if reason:return {**base,'status':'Rejected','reason':reason}
                r=streamlined_setup(p,t,series,c,lambda d:self.api.context(asset,d),now,budget,left,prepared=prepared)
                return {**base,**r,'structured_score':r['core_score'],'core_score':scores[r['direction']],'expires':r['entry_trigger_time']+300,'revalidated_at':now}
            except (ValueError,RuntimeError,KeyError,TypeError,IndexError,ZeroDivisionError) as ex:
                msg=str(ex)
                if isinstance(ex,StructuredRejection) and ex.candidate:
                    candidate=ex.candidate
                    return {**base,**candidate,'structured_score':candidate['core_score'],'core_score':scores[candidate['direction']],'reason':msg}
                data=msg.startswith(('Fresh valid','Delta:','Delta rate','Executable quote','Invalid execution ATR')) or isinstance(ex,(IndexError,KeyError,RuntimeError))
                if data:base.pop('paper_preview',None);base['paper_reason']=msg
                return {**base,'status':'Data failure' if data else 'No setup','analysis_state':'Data failure' if data else 'Analysed','reason':msg}
        candidates=setup(p,t,i,h,c,lambda d:self.api.context(asset,d),budget,left,return_all=True)
        first=None;checked=[];attempts=0
        for row in candidates:
            row.update(symbol=sym,parent_time=a[-1]['time'],analysis_state='Analysed',created=time.time(),expires=time.time()+900,alignment={'15m':i['trend'],'1h':h['trend']},indicators=i,entry_atr=i['atr'],entry_path='15m confirmed')
            reason=self.block_reason(sym,c)
            if not self.fresh(t):reason='Quote expired during analysis'
            if reason:
                if row['status']!='No setup':row.update(status='Rejected',reason=reason)
                return row
            eligible=row['status'] in ('Qualified','Pending confirmation') or (row.get('reason','').startswith('Structural stop exceeds') and row.get('core_score',0)>=c['min_score'])
            if eligible and attempts<3:
                attempts+=1;row=await self.confirm_entry(row,p,t,i,h,c,budget,left,asset)
            elif eligible:
                row.update(status='Watchlist',reason='Alternative confirmation budget reached')
            checked.append({'strategy':row.get('strategy'),'direction':row.get('direction'),'status':row['status'],'reason':row.get('reason')})
            if first is None:first=row
            if row['status']=='Qualified':row['alternatives_checked']=checked;return row
        first['alternatives_checked']=checked
        return first

    async def publish(self,row,a,c):
        sym=row['symbol'];reason=self.block_reason(sym,c)
        if any(self.cfg[k]!=v for k,v in c.items() if k not in ('auto','interval','research_auto_paper')):reason='Settings changed during analysis'
        if row.get('parent_time')!=a[-1]['time'] or not latest_closed(a,'15m',time.time()):reason='Parent candle changed; recheck required'
        if row.get('entry_trigger_time') and not 0<=time.time()-row['entry_trigger_time']<TF[row.get('trigger_tf','1m')]:reason='Entry trigger expired before publication'
        if any(not 0<=time.time()-ts<TF[tf] for tf,ts in row.get('confirmation_times',{}).items()):reason='Confirmation candle changed; recheck required'
        if not reason:reason=self.quote_reason(self.products.get(sym,{}),self.tickers.get(sym,{}),c) or self.signal_quote_reason(row,self.tickers.get(sym,{}))
        budget,left,_=self.limits()
        if row.get('risk',0)>left+1e-9 or row.get('margin',0)>budget+1e-9:reason='Risk or margin budget changed'
        if reason:row.update(status='Rejected',reason=reason);return
        # No duplicate alert for the same direction, strategy and parent candle.
        row['id']=hashlib.sha256(f'{"v20" if row.get("trigger_tf")=="5m" else "v17"}:{sym}:{row["direction"]}:{row["strategy"]}:{row.get("entry_trigger_time") if row.get("trigger_tf")=="5m" else a[-1]["time"]}'.encode()).hexdigest()[:20]
        old=next((x for x in self.store.data['signals'] if x['id']==row['id']),None)
        if old:
            row['created']=old['created'];row['expires']=old['expires']
            if old['status']!='Qualified' or time.time()>old['expires']:
                row.update(status='Expired' if time.time()>old['expires'] else old['status'],reason='Previous signal no longer active');return
            # Keep original alert levels fixed. Revalidation must not silently rewrite them.
            if self.signal_quote_reason(old,self.tickers.get(sym,{})):
                old['status']='Invalidated';row.update(status='Invalidated',reason='Original entry no longer valid');return
            if old.get('risk',0)>left+1e-9 or old.get('margin',0)>budget+1e-9:
                old['status']='Invalidated';row.update(status='Invalidated',reason='Original risk budget no longer available');return
            row.update({k:v for k,v in old.items() if k not in ('watch_checked_at','revalidated_at')});row['revalidated_at']=time.time();old['revalidated_at']=row['revalidated_at'];return
        self.store.data['signals'].append(row.copy());self.store.data['signals']=self.store.data['signals'][-1000:];self.store.save()
        await self.notify('signal:'+row['id'],f"MARKET INTELLIGENCE TERMINAL\n{sym} {row['direction']} | {row['strategy']}\nEntry {row['entry']} | Stop {row['stop']} | Target {row['target']}\nCore score {row['core_score']}/100 | Evidence {row['score']}/100 (not probability) | Net R/R 1:{row['rr']:.2f} (flexible)\nTarget method: {row['target_method']}\nQualification: {row.get('qualification_path','Strict')} | Entry: {row.get('entry_path','15m confirmed')}\nStop distance {row['stop_distance_pct']:.3f}% | Target distance {row['target_distance_pct']:.3f}%\nSized margin INR {row['margin']:.2f} | Planned risk INR {row['risk']:.2f} / effective budget {row['effective_risk_budget']:.2f} at {row['leverage']:g}x | Net reward INR {row['reward']:.2f}\nReference full allocation net loss at 1x INR {row['reference_loss_1x']:.2f}\nUnvalidated research signal. Manual decision only. {os.getenv('APP_BASE_URL','')}")
    async def scan(self):
        if self.lock.locked():return
        async with self.lock:
            c=dict(self.cfg);self.stats.update(state='Discovering',analysed=0,attempted=0,data_failed=0,no_setup=0,watchlist=0,excluded=0,waiting=0,rejected=0,long=0,short=0,eligible=0,liquid=0);self.rows=[]
            try:
                await self.api.refresh_context();self.products=await self.api.products();self.tickers=await self.api.tickers();self.last_quotes=time.time();self.stats['discovered']=len(self.products);queue=[]
                for sym,p in self.products.items():
                    t=self.tickers.get(sym,{});reason=self.eligible(p);q=t.get('quotes') or {};a=num(q.get('best_ask'));b=num(q.get('best_bid'));turn=num(t.get('turnover_usd'),0)
                    if not reason:
                        self.stats['eligible']+=1
                        if not self.fresh(t):reason='Stale or missing ticker timestamp'
                        elif turn<c['min_turnover']:reason='Low turnover'
                        elif not a or not b or a<b or (a-b)/((a+b)/2)*10000>c['max_spread_bps']:reason='Missing or wide bid/ask'
                    if reason:
                        excluded=reason.startswith(('Excluded:','Inactive or not futures'))
                        self.stats['excluded']+=int(excluded)
                        self.rows.append({'symbol':sym,'status':'Excluded' if excluded else 'Rejected','reason':reason,'price':num(t.get('close')),'analysis_state':'Not attempted'})
                    else:queue.append((sym,p,t,turn))
                queue.sort(key=lambda x:-x[3]);self.stats.update(state='Analysing',liquid=len(queue));budget,riskleft,block=self.limits();
                if c['news_blackout'] and any(n['severity']=='High' and n['source']=='Federal Reserve' and time.time()-n['time']<c['news_blackout_minutes']*60 for n in self.api.news):block='Recent high-impact Fed release'
                async def analyse(sym,p,t,_):
                    completed=False
                    self.stats['attempted']+=1
                    try:
                        # Native 15m/1h core; all eight intervals available in coin view.
                        a,b=await asyncio.gather(self.api.history(sym,'15m'),self.api.history(sym,'1h'))
                        if not contiguous(a,900) or not contiguous(b,3600):raise ValueError('Insufficient contiguous candle history')
                        if not latest_closed(a,'15m',time.time()) or not latest_closed(b,'1h',time.time()):raise ValueError('Stale closed candle history')
                        i,h=indicators(a),indicators(b);completed=True;self.stats['analysed']+=1;asset=p['underlying_asset']['symbol'].upper()
                        row=await self.evaluate_candidates(sym,p,t,a,i,h,c,budget,riskleft,asset)
                        if row.get('analysis_state')=='Data failure':self.stats['analysed']-=1;self.stats['data_failed']+=1
                        row['derivatives']={k:t.get(k) for k in ('oi','funding_rate','mark_price','spot_price','quotes')}
                        if row['status']=='Qualified':
                            row['revalidated_at']=time.time()
                            await self.publish(row,a,c)
                        return row
                    except (ValueError,RuntimeError,KeyError,ZeroDivisionError,TypeError,IndexError) as e:
                        if not completed:self.stats['data_failed']+=1;self.stats['waiting']+=1
                        return {'symbol':sym,'status':'Rejected' if completed else 'Data failure','analysis_state':'Analysed' if completed else 'Data failure','reason':str(e),'price':num(t.get('close'))}
                for pos in range(0,len(queue),8):
                    if time.time()-self.last_quotes>40:
                        self.tickers=await self.api.tickers();self.last_quotes=time.time()
                    self.rows.extend(await asyncio.gather(*(analyse(sym,p,self.tickers.get(sym,t),turn) for sym,p,t,turn in queue[pos:pos+8])))
                self.rows.sort(key=lambda r:(r['status']=='Qualified',r.get('core_score',0)),reverse=True);self.stats.update(state='Complete',last=time.time(),watch_tracked=sum(self.is_watch_candidate(r) for r in self.rows),no_setup=sum(r['status']=='No setup' for r in self.rows),watchlist=sum(r['status']=='Watchlist' for r in self.rows),rejected=sum(r['status']=='Rejected' for r in self.rows),long=sum(r['status']=='Qualified' and r['direction']=='LONG' for r in self.rows),short=sum(r['status']=='Qualified' and r['direction']=='SHORT' for r in self.rows))
                active_ids={r.get('id') for r in self.rows if r['status']=='Qualified'}
                for signal in self.store.data['signals']:
                    if signal['status']=='Qualified' and signal['id'] not in active_ids:signal['status']='Invalidated'
            except Exception as e:self.stats.update(state='Unavailable',error=type(e).__name__)
            finally:
                now=time.time();interval=self.cfg['interval']
                # Default 5m scan starts just after the next closed execution candle.
                self.stats['next']=(int((now-10)//300)+1)*300+10 if self.streamlined and interval==300 else now+interval
                self.store.save()
    def is_watch_candidate(self,r):
        return watch_candidate(r) or (self.streamlined and r.get('analysis_state')=='Analysed' and (r.get('paper_core_score',0)>=PAPER_SCORE_MIN or r.get('blocking_reason','').startswith(('Price moved away','No room','Net reward below','Structural stop exceeds'))))
    async def revalidate(self):
        if self.lock.locked() or not self.cfg['auto'] or self.stats['state']!='Complete':return
        async with self.lock:
            c=dict(self.cfg);started=time.time();self.last_watch=started
            pool=[r for r in self.rows if self.is_watch_candidate(r)]
            self.stats.update(watch_last=started,watch_next=started+WATCH_INTERVAL,watch_tracked=len(pool),watch_checked=0,watch_error=None,watch_promoted=0)
            if not pool:return
            active=sorted([r for r in pool if r['status']=='Qualified'],key=lambda r:r.get('revalidated_at',0))
            waiting=sorted([r for r in pool if r['status']!='Qualified'],key=lambda r:(self.watch_times.get(r['symbol'],0),-r.get('core_score',r.get('diagnostic_core_score',0))))
            active_slots=min(len(active),WATCH_LIMIT//2) if waiting else min(len(active),WATCH_LIMIT)
            selected=active[:active_slots]+waiting[:WATCH_LIMIT-active_slots]
            if len(selected)<WATCH_LIMIT:selected+=active[active_slots:active_slots+WATCH_LIMIT-len(selected)]
            try:
                await self.api.refresh_context();quotes=await self.api.tickers();self.tickers.update(quotes);self.last_quotes=time.time()
            except RuntimeError as e:
                self.stats['watch_error']=str(e);return
            async def check(old):
                sym=old['symbol'];p=self.products.get(sym,{});t=quotes.get(sym,{})
                self.watch_times[sym]=time.time();self.stats['watch_checked']+=1
                reason=self.quote_reason(p,t,c) or ('' if self.streamlined else self.block_reason(sym,c))
                if reason:return {**old,'status':'Rejected','reason':reason,'watch_checked_at':time.time()}
                try:
                    a,b=await asyncio.gather(self.api.history(sym,'15m'),self.api.history(sym,'1h'))
                    if not latest_closed(a,'15m',time.time()) or not latest_closed(b,'1h',time.time()):raise ValueError('Latest parent candle pending')
                    i,h=indicators(a),indicators(b);asset=p['underlying_asset']['symbol'].upper();budget,left,_=self.limits()
                    r=await self.evaluate_candidates(sym,p,t,a,i,h,c,budget,left,asset)
                    r['watch_checked_at']=time.time()
                    if time.time()-started>WATCH_INTERVAL:raise ValueError('Recheck expired')
                    return r
                except (RuntimeError,ValueError,KeyError,TypeError,IndexError,ZeroDivisionError) as e:
                    return {**old,'status':'Watchlist','reason':'Recheck: '+str(e),'watch_checked_at':time.time()}
            # Bounded, serial per group to protect the exchange quota.
            for start in range(0,len(selected),2):
                if not self.cfg['auto'] or time.time()-started>WATCH_INTERVAL:break
                group=selected[start:start+2];results=await asyncio.gather(*(check(r) for r in group))
                for old,r in zip(group,results):
                    if r['status']=='Qualified':
                        # Re-fetch current parent history from cache (no look-ahead), and recheck risk before publishing.
                        try:
                            a=await self.api.history(r['symbol'],'15m')
                            if not latest_closed(a,'15m',time.time()) or time.time()-started>WATCH_INTERVAL or not self.fresh(quotes.get(r['symbol'],{})):raise ValueError('Recheck expired')
                            await self.publish(r,a,c)
                        except (RuntimeError,ValueError):r.update(status='Watchlist',reason='Recheck expired before publication')
                    if old.get('id') and (r['status']!='Qualified' or r.get('id')!=old['id']):
                        for x in self.store.data['signals']:
                            if x['id']==old['id'] and x['status']=='Qualified':x['status']='Invalidated'
                    self.stats['watch_promoted']+=int(old['status']!='Qualified' and r['status']=='Qualified')
                    self.rows=[r if x['symbol']==r['symbol'] else x for x in self.rows]
            self.stats.update(no_setup=sum(r['status']=='No setup' for r in self.rows),watchlist=sum(r['status']=='Watchlist' for r in self.rows),rejected=sum(r['status']=='Rejected' for r in self.rows),long=sum(r['status']=='Qualified' and r['direction']=='LONG' for r in self.rows),short=sum(r['status']=='Qualified' and r['direction']=='SHORT' for r in self.rows))
            self.store.save()
    def paper_block_reason(self,sym,c):
        _,_,reason=self.limits('paper')
        if c['kill'] or self.cfg['kill']:return 'Kill switch'
        if self.api.market_status=='maintenance':return 'Exchange maintenance'
        if reason:return reason
        if any(t['state']=='Open' and t['mode']=='paper' and t['symbol']==sym for t in self.store.data['trades']):return 'Existing paper exposure'
        if c['news_blackout'] and any(n['severity']=='High' and n['source']=='Federal Reserve' and time.time()-n['time']<c['news_blackout_minutes']*60 for n in self.api.news):return 'Recent high-impact Fed release'
        return ''
    async def fast_candidate(self,sym,p,t,c):
        reason=self.quote_reason(p,t,c) or self.paper_block_reason(sym,c)
        if reason:raise ValueError(reason)
        keys=('5m','15m','1h','4h') if self.streamlined else ('1m','5m','15m','1h','4h')
        values=await asyncio.gather(*(self.api.history(sym,k) for k in keys))
        budget,left,_=self.limits('paper');asset=p['underlying_asset']['symbol'].upper()
        cfg={**c,'capital':c['paper_capital']+sum(x.get('realized',0) for x in self.store.data['trades'] if x['mode']=='paper')}
        now=time.time();fn=streamlined_setup if self.streamlined else research_setup;r=fn(p,t,dict(zip(keys,values)),cfg,lambda d:self.api.context(asset,d),now,budget,left)
        if self.streamlined:r.update(status='Paper candidate',paper_only=True,reason='V2.0 research signal; paper execution only')
        if not self.fresh(t):raise ValueError('Quote expired during experimental check')
        if self.paper_block_reason(sym,c):raise ValueError('Paper risk changed during check')
        if any(self.cfg[k]!=v for k,v in c.items() if k not in ('auto','interval','research_auto_paper')):raise ValueError('Settings changed during research')
        r.update(symbol=sym,id=hashlib.sha256(f"{'paper20' if self.streamlined else 'paper19'}:{sym}:{r['direction']}:{r['entry_trigger_time']}".encode()).hexdigest()[:20],created=now,expires=r['entry_trigger_time']+TF[r.get('trigger_tf','1m')])
        return r
    async def manual_score_paper(self,sym,direction):
        if not self.streamlined or direction not in ('LONG','SHORT'):raise ValueError('Invalid paper selection')
        if self.lock.locked():raise ValueError('Scanner busy; retry after this scan completes')
        async with self.lock:
            c=dict(self.cfg);p=self.products.get(sym)
            if not p or self.stats['state']!='Complete':raise ValueError('Complete a market scan first')
            row=next((r for r in self.rows if r['symbol']==sym),None)
            if not row or row.get('analysis_state')!='Analysed' or row.get('classic_scores',{}).get(direction,0)<PAPER_SCORE_MIN:raise ValueError('Current analysed core score is below 80 or unavailable')
            reason=self.paper_block_reason(sym,c)
            if reason:raise ValueError(reason)
            keys=('5m','15m','1h','4h');values=await asyncio.gather(*(self.api.history(sym,k) for k in keys))
            quotes=await self.api.tickers();self.tickers.update(quotes);self.last_quotes=time.time();q=quotes.get(sym,{})
            reason=self.quote_reason(p,q,c) or self.paper_block_reason(sym,c)
            if reason:raise ValueError(reason)
            if any(self.cfg[k]!=v for k,v in c.items() if k not in ('auto','interval','research_auto_paper')):raise ValueError('Settings changed; retry')
            ts=num(q.get('timestamp'));now=time.time()
            if ts is not None and ts>1e15:ts/=1e6
            elif ts is not None and ts>1e12:ts/=1000
            if ts is None or not -10<=now-ts<=20:raise ValueError('Paper fill quote too old')
            budget,left,reason=self.limits('paper')
            if reason:raise ValueError(reason)
            cfg={**c,'capital':c['paper_capital']+sum(t.get('realized',0) for t in self.store.data['trades'] if t['mode']=='paper')}
            asset=p['underlying_asset']['symbol'].upper()
            r=score_paper_setup(p,q,dict(zip(keys,values)),cfg,lambda d:self.api.context(asset,d),now,budget,left,direction)
            r.update(symbol=sym,expires=r['entry_trigger_time']+300)
            reason=self.signal_quote_reason(r,q)
            if reason or time.time()>=r['expires']:raise ValueError(reason or 'Paper candle changed; retry')
            sid=hashlib.sha256(f"score21:{sym}:{direction}:{r['entry_trigger_time']}".encode()).hexdigest()[:20]
            if any(t.get('signal_id')==sid for t in self.store.data['trades']):raise ValueError('Paper signal already sampled for this candle')
            t={**r,'id':uuid.uuid4().hex,'signal_id':sid,'mode':'paper','paper_only':True,'automatic_paper':False,'remaining':r['qty'],'step':spec(p)['step'],'initial_stop':r['stop'],'created':time.time(),'state':'Open','realized':0,'unrealized':None,'recommendation':'WAIT FOR CONFIRMATION','note':'Manual 80+ core-score paper test; quote proxy; not a qualified real signal'}
            t['paper_cursor']=int(math.ceil(t['created']/60))*60
            self.store.data['trades'].append(t)
            try:self.store.save()
            except Exception:
                self.store.data['trades'].remove(t);raise RuntimeError('Paper record not saved')
            return t

    def fast_visible(self,r):
        if r.get('status')!='Paper candidate' or not r.get('paper_only'):return False
        if self.stats['state']!='Complete' or self.cfg['kill'] or not self.cfg['auto'] or time.time()>=r['expires']:return False
        q=self.tickers.get(r['symbol'],{})
        return not (self.paper_block_reason(r['symbol'],self.cfg) or self.quote_reason(self.products.get(r['symbol'],{}),q,self.cfg) or self.signal_quote_reason(r,q) or any(x.get('signal_id')==r['id'] for x in self.store.data['trades']))
    def record_fast_paper(self,r,q,c,automatic=False):
        """Single paper-only execution proxy. No network or await during reservation/save."""
        if not self.cfg['auto'] or (automatic and not self.cfg.get('research_auto_paper')):raise ValueError('Paper sampling disabled')
        if any(self.cfg[k]!=v for k,v in c.items() if k not in ('auto','interval','research_auto_paper')):raise ValueError('Settings changed')
        sym=r['symbol'];p=self.products[sym]
        if not self.fast_visible(r) or self.quote_reason(p,q,c) or self.signal_quote_reason(r,q):raise ValueError('Paper signal expired or quote changed')
        # Tight quote freshness for the experimental fill, unlike display-only quotes.
        ts=num(q.get('timestamp'))
        if ts is not None and ts>1e15:ts/=1e6
        elif ts is not None and ts>1e12:ts/=1000
        if ts is None or not -10<=time.time()-ts<=20:raise ValueError('Paper fill quote too old')
        budget,left,reason=self.limits('paper')
        if reason:raise ValueError(reason)
        book=q['quotes'];ask=float(book['best_ask']);bid=float(book['best_bid']);entry=ask if r['direction']=='LONG' else bid
        cfg={**c,'capital':c['paper_capital']+sum(t.get('realized',0) for t in self.store.data['trades'] if t['mode']=='paper')}
        sized=size_trade(p,entry,r['stop'],r['target'],r['direction'],cfg,(ask-bid)/((ask+bid)/2)*10000,budget,left)
        t={**sized,'id':uuid.uuid4().hex,'signal_id':r['id'],'symbol':sym,'direction':r['direction'],'strategy':r['strategy'],'entry_path':r['entry_path'],'paper_only':True,'mode':'paper','remaining':sized['qty'],'step':spec(p)['step'],'initial_stop':sized['stop'],'created':time.time(),'state':'Open','realized':0,'unrealized':None,'recommendation':'WAIT FOR CONFIRMATION','note':'Research paper entry; quote proxy, not exchange execution','automatic_paper':automatic}
        t['paper_cursor']=int(math.ceil(t['created']/60))*60
        self.store.data['trades'].append(t)
        try:self.store.save()
        except Exception:
            self.store.data['trades'].remove(t);raise RuntimeError('Paper record not saved')
        return t
    async def research_cycle(self):
        # Separate rotating universe, not limited to successful 15m strategies.
        if self.lock.locked() or not self.cfg['auto'] or self.stats['state']!='Complete':return
        async with self.lock:
            c=dict(self.cfg);started=time.time();self.stats.update(fast_last=started,fast_checked=0,fast_attempted=0,fast_error=None)
            pool=[r for r in self.rows if r.get('analysis_state')=='Analysed' and r['symbol'] in self.products]
            self.stats['fast_pending']=len(pool)
            if c['kill'] or not pool:return
            pool.sort(key=lambda r:(0 if r.get('status')=='Qualified' and self.fast_times.get(r['symbol'],0)<r.get('entry_trigger_time',0) else 1,self.fast_times.get(r['symbol'],0),-r.get('core_score',r.get('diagnostic_core_score',0))))
            try:
                quotes=await asyncio.wait_for(self.api.tickers(),timeout=12);self.tickers.update(quotes);self.last_quotes=time.time()
                async def check(old):
                    sym=old['symbol'];self.stats['fast_attempted']+=1
                    try:
                        r=await self.fast_candidate(sym,self.products[sym],quotes.get(sym,{}),c)
                        # Freeze published levels for a given fresh minute trigger.
                        prior=self.fast_rows.get(sym)
                        if prior and prior.get('id')==r['id']:
                            if prior.get('strategy')!=r.get('strategy'):raise ValueError('Paper model changed within trigger minute; wait for next closed candle')
                            r=prior
                        self.fast_rows[sym]=r
                        events=self.store.data.setdefault('research_events',[])
                        if not any(x['id']==r['id'] for x in events):
                            events.append(r.copy());self.store.data['research_events']=events[-500:];self.store.save()
                        if c.get('research_auto_paper') and self.cfg.get('research_auto_paper'):
                            try:
                                # Re-fetch executable quote; never silently change the published stop or target.
                                fresh_quotes=await self.api.tickers();self.tickers.update(fresh_quotes);self.last_quotes=time.time()
                                self.record_fast_paper(r,fresh_quotes.get(sym,{}),c,automatic=True)
                                r['sample_result']='Simulated paper entry recorded'
                            except (RuntimeError,ValueError,KeyError,TypeError,ZeroDivisionError) as e:r['sample_result']='Paper entry not recorded: '+str(e)

                    except (RuntimeError,ValueError,KeyError,TypeError,IndexError,ZeroDivisionError) as e:
                        self.fast_rows[sym]={'symbol':sym,'status':'Research pending','reason':str(e),'created':time.time()}
                    # Count only completed evaluations; cancelled checks stay at the front of the queue.
                    self.fast_times[sym]=time.time();self.stats['fast_checked']+=1
                # Budget caps extra workload; never postpone the next full scan intentionally.
                for j in range(0,min(FAST_BATCH,len(pool)),2):
                    remaining=min(25-(time.time()-started),(self.stats.get('next') or started+60)-time.time())
                    if remaining<=1 or not self.cfg['auto']:break
                    await asyncio.wait_for(asyncio.gather(*(check(r) for r in pool[j:j+2])),timeout=remaining)
            except (RuntimeError,TimeoutError,ValueError) as e:self.stats['fast_error']='Research cycle deferred: '+type(e).__name__
    async def watch_cycle(self):
        await self.revalidate()
        await self.research_cycle()
    async def recover_paper(self,t,now):
        """Replay only fully closed minutes with unchanged, known stop/target levels.
        Do not invent fills where history is missing or old levels are unknown.
        """
        if 'paper_cursor' not in t:
            t['monitor_gap']=True
            if t.get('created') and now-t['created']>60:
                t['paper_review_required']='Legacy position: earlier protective levels cannot be reconstructed'
                return False
            t['paper_cursor']=int(math.ceil(now/60))*60
        if t.get('paper_history_unrecoverable'):return False
        end=int(now//60)*60;start=t['paper_cursor']
        if start>=end:return not t.get('paper_review_required')
        if end-start>300*60:
            t['paper_history_unrecoverable']=True;t['monitor_gap']=True
            t['paper_review_required']='Monitoring gap exceeds bounded 300-minute recovery; review manually'
            return False
        if t.get('paper_attempt_end')==end:return False
        t['paper_attempt_end']=end
        try:
            levels=(t['stop'],t['target'],t['remaining'],t['paper_cursor'])
            rows=await self.api.history(t['symbol'],'1m')
            if t['state']!='Open' or levels!=(t['stop'],t['target'],t['remaining'],t['paper_cursor']):return False
            rows=[b for b in rows if start<=b['time']<end]
            if [b['time'] for b in rows]!=list(range(start,end,60)):
                raise ValueError('Missing closed 1m candles')
            event=paper_bar_event(t,rows)
            if event:
                price,at,reason=event
                self.exit(t,price,t['remaining'],at=at,source=reason)
                return False
            t['paper_cursor']=end;t.pop('paper_review_required',None)
            return True
        except (RuntimeError,ValueError,KeyError,TypeError,IndexError,AttributeError):
            t['monitor_gap']=True;t['paper_review_required']='Incomplete 1m recovery; automatic paper fills paused until verified'
            return False

    async def technical_review(self,t,now):
        # Do not compete with a full scan; cache per closed 5m period and show age in UI.
        if self.lock.locked():return
        if t.get('technical_attempt_bucket')==int(now//300):return
        t['technical_attempt_bucket']=int(now//300)
        try:
            f,g=await asyncio.gather(self.api.history(t['symbol'],'5m'),self.api.history(t['symbol'],'15m'))
            at=time.time()
            if not latest_closed(f,'5m',at) or not latest_closed(g,'15m',at) or len(f)<211:
                raise ValueError('Closed-candle history unavailable')
            st,why=exit_advice(t['direction'],indicators(f),indicators(f[:-1]),indicators(g))
            old=t.get('technical_status');t.update(technical_status=st,technical_reason=why,technical_at=at)
            if old!=st and st in ('EXIT CONSIDERATION','MOMENTUM WEAKENING','CAUTION: VOLATILITY'):
                await self.notify(t['id']+':technical:'+st+':'+str(f[-1]['time']),f"{t['symbol']} | {st}\n{why}\nAdvisory only; no exchange order placed.")
        except (RuntimeError,ValueError,KeyError,TypeError,IndexError,AttributeError):
            t.update(technical_status='DATA UNAVAILABLE',technical_reason='Fresh closed-candle technical review unavailable',technical_at=time.time())

    async def monitor(self):
        active=[t for t in self.store.data['trades'] if t['state']=='Open'];signals=[x for x in self.store.data['signals'] if x['status']=='Qualified'];now=time.time()
        if not active and not signals and not self.products:return
        try:quotes=await self.api.tickers();self.tickers.update(quotes);self.last_quotes=now
        except RuntimeError:
            for t in active:t['recommendation']='DATA UNAVAILABLE';t['monitor_gap']=True
            for x in signals:x['status']='Invalidated'
            self.store.save();return
        for x in signals:
            q=quotes.get(x['symbol'],{});px=num(q.get('close'));s=1 if x['direction']=='LONG' else -1;status='Expired' if now>x['expires'] or now-x.get('revalidated_at',x['created'])>180 else 'Invalidated' if self.signal_quote_reason(x,q) or self.block_reason(x['symbol'],self.cfg) else 'Qualified'
            if status!='Qualified':x['status']=status;await self.notify(x['id']+status,f"{x['symbol']} signal {status}")
        for t in active:
            paper_ok=await self.recover_paper(t,now) if t['mode']=='paper' else True
            if t['state']!='Open':continue
            q=quotes.get(t['symbol'],{});book=q.get('quotes') or {};price=num(book.get('best_bid' if t['direction']=='LONG' else 'best_ask'))
            if not price or not self.fresh(q):
                t['recommendation']='DATA UNAVAILABLE';t['monitor_gap']=True;continue
            if now-t.get('last_seen',t.get('created',now))>60:t['monitor_gap']=True
            gross,net,_=pnl(t['entry'],price,t['remaining'],t['direction'],t['multiplier'],t['fx'],t['fee'],t['slip'],t['funding']);t.update(price=price,gross=gross,unrealized=net,last_seen=now);st=trade_status(t,price)
            if st!=t.get('recommendation'):
                t['recommendation']=st;await self.notify(t['id']+st,f"{t['symbol']} {t['mode']} | {st}\nPrice {price} | Estimated open P&L INR {net:.2f}\nNo exchange order placed.")
            if t['mode']=='paper' and paper_ok and st in ('STOP-LOSS REACHED','TARGET REACHED'):self.exit(t,price,t['remaining'])
            elif t['mode']=='paper' and paper_ok and st=='PARTIAL EXIT CONSIDERATION':
                step=t.get('step',1);part=math.floor(t['remaining']*self.cfg['partial_pct']/100/step)*step
                if 0<part<t['remaining']:self.exit(t,price,part)
            elif st=='MOVE STOP TO BREAKEVEN CONSIDERATION' and t['mode']=='paper' and paper_ok:
                side=1 if t['direction']=='LONG' else -1
                if side*(t['entry']-t['stop'])>0:
                    t['stop']=t['entry'];t['paper_cursor']=int(math.ceil(time.time()/60))*60;t['monitor_gap']=True
        self.store.save()
        for t in active:
            if t['state']=='Open':await self.technical_review(t,time.time())
        self.store.save()
    def exit(self,t,price,qty,at=None,source='Recorded / quote proxy'):
        if not (math.isfinite(price) and math.isfinite(qty) and 0<qty<=t['remaining'] and price>0 and qty%t.get('step',1)==0):raise ValueError('Invalid exit quantity or price')
        import copy
        before=copy.deepcopy(t)
        at=time.time() if at is None else at
        _,net,_=pnl(t['entry'],price,qty,t['direction'],t['multiplier'],t['fx'],t['fee'],t['slip'],t['funding']);t['realized']+=net;t['remaining']-=qty;t['exit_at']=at;t['partial_done']=True;t.setdefault('exits',[]).append({'price':price,'qty':qty,'net':net,'at':at,'source':source})
        if t['remaining']==0:t.update(state='Closed',unrealized=0)
        elif t['mode']=='paper':
            t['paper_cursor']=int(math.ceil(at/60))*60;t['monitor_gap']=True
        try:self.store.save()
        except Exception:
            t.clear();t.update(before);raise
    async def loop(self):
        while not self.stop:
            try:
                if time.time()-self.last_monitor>15:await self.monitor();self.last_monitor=time.time()
                if self.cfg['auto'] and not self.lock.locked() and not (self.task and not self.task.done()) and not (self.watch_task and not self.watch_task.done()):
                    if time.time()>=(self.stats['next'] or 0):self.task=asyncio.create_task(self.scan());self.stats['next']=time.time()+self.cfg['interval']
                    elif time.time()-self.last_watch>=WATCH_INTERVAL and self.stats['state']=='Complete':self.watch_task=asyncio.create_task(self.watch_cycle())
            except Exception:self.stats['monitor_error']='Monitoring failed; check provider/database'
            await asyncio.sleep(3)
