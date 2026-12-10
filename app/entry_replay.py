"""Bounded research replay for V1.7 entry policy. No historical executable quotes/news."""
from bisect import bisect_right
from .entry import *
from .timing import fast_setup, research_setup, FAST_NAME, RESTART_NAME, short_context, exhaustion_reason


def replay_entry(minutes, histories, product, cfg, refine=True, strategy='All', direction='Both', start=None, policy=None):
    """Compare baseline and refined policy on same minute bars and same parent logic.
    Decisions use closed candles; fill proxy is next minute open plus adverse spread.
    No automatic tuning; chronological subperiod reporting is descriptive, not OOS fit.
    """
    if len(minutes)<250 or not contiguous(minutes,60,len(minutes)):raise ValueError('Contiguous 1m history required')
    if any(not histories.get(k) for k in ('15m','1h','4h','5m')):raise ValueError('Independent parent histories required')
    if any(not contiguous(histories[k],TF[k],len(histories[k])) for k in ('15m','1h','4h','5m')):raise ValueError('Parent history has gaps')
    indices={k:[r['time']+TF[k] for r in histories[k]] for k in histories};cache={};skipped=0;equity=cfg['capital'];peak=equity;curve=[];trades=[];pos=None;pending=None;used=set();day=None;daily=0;losses=0;cooldown=0
    # Explicit synthetic quote spread: never award a historical spread score.
    spread=cfg['max_spread_bps'];half=max(0.,spread-1e-8)/20000
    def at(tf,ts):
        end=bisect_right(indices[tf],ts);key=(tf,end);rows=histories[tf][max(0,end-350):end]
        if not latest_closed(rows,tf,ts):return None,None
        if key not in cache:
            cache[key]=indicators(rows)
            if len(cache)>128:cache.pop(next(iter(cache)))
        return cache[key],rows
    for k in range(210,len(minutes)):
        bar=minutes[k];ts=bar['time'];close_at=ts+60
        if start is not None and ts<start:continue
        if not curve:curve.append({'time':ts,'equity':equity,'drawdown':0})
        today=(ts+19800)//86400
        if day!=today:daily=0;day=today
        if pending and not pos:
            r,atr,key=pending;pending=None;s=1 if r['direction']=='LONG' else -1;e=bar['open']*(1+s*half)
            try:
                if abs(e-r['entry'])>.6*atr:raise ValueError('Entry drift')
                # Preserve the stop and target estimated at the decision, recheck at actual proxy fill.
                sizing=size_trade(product,e,r['stop'],r['target'],r['direction'],{**cfg,'capital':equity},spread,available=equity,risk_available=max(0,min(cfg['portfolio_risk'],cfg['daily_loss']+min(0,daily))))
                pos={**sizing,'direction':r['direction'],'strategy':r['strategy'],'qualification_path':r['qualification_path'],'entry_path':r['entry_path'],'at':ts};used.add(key)
            except ValueError:pass
        if pos:
            s=1 if pos['direction']=='LONG' else -1;stop=pos['stop'];target=pos['target'];hs=bar['low']<=stop if s==1 else bar['high']>=stop;ht=bar['high']>=target if s==1 else bar['low']<=target
            if hs or ht or k==len(minutes)-1:
                x=min(stop,bar['open']) if hs and s==1 else max(stop,bar['open']) if hs else target if ht else bar['close']
                g,n,cost=pnl(pos['entry'],x,pos['qty'],pos['direction'],pos['multiplier'],pos['fx'],pos['fee'],pos['slip'],pos['funding']);equity+=n;daily+=n;peak=max(peak,equity);curve.append({'time':ts,'equity':equity,'drawdown':(peak-equity)/peak if peak else 0});trades.append({**pos,'exit':x,'exit_at':ts,'gross':g,'net':n,'costs':cost,'reason':'Stop (conservative)' if hs else 'Target' if ht else 'End of test'});pos=None;losses=losses+1 if n<0 else 0
                if losses>=cfg['cooldown_losses']:cooldown=ts+3600
        if pos or k==len(minutes)-1 or equity<=0 or daily<=-cfg['daily_loss'] or ts<cooldown or cfg['kill']:continue
        # Baseline evaluates on 15m boundaries; new policy checks every closed minute.
        if not refine and close_at%900:continue
        i,a=at('15m',close_at);h,_=at('1h',close_at)
        if i is None or h is None:skipped+=1;continue
        if i['abnormal'] or h['abnormal'] or i['atr_pct']>4:continue
        px=bar['close'];ticker={'close':px,'quotes':{'best_bid':px*(1-half),'best_ask':px*(1+half)}}
        cfg0={**cfg,'capital':equity};riskleft=max(0,min(cfg['portfolio_risk'],cfg['daily_loss']+min(0,daily)))
        if policy=='fast':
            fi,f=at('5m',close_at);gi,g=at('4h',close_at);_,hr=at('1h',close_at)
            if fi is None or gi is None:skipped+=1;continue
            m=minutes[max(0,k-349):k+1]
            if strategy not in ('All',FAST_NAME,RESTART_NAME):continue
            try:r=research_setup(product,ticker,{'1m':m,'5m':f,'15m':a,'1h':hr,'4h':g},cfg0,lambda d:{},close_at,equity,riskleft,prepared=(fi,i,h,gi),model=strategy)
            except ValueError:continue
            d=r['direction'];key=(r['entry_trigger_time'],d,r['strategy'])
            if direction not in ('Both',d) or key in used:continue
            pending=(r,r['entry_atr'],key);continue
        try:r=setup(product,ticker,i,h,cfg0,available=equity,risk_available=riskleft)
        except ValueError:continue
        d=r.get('direction');name=r.get('strategy');key=(a[-1]['time'],d,name)
        if not d or key in used or strategy not in ('All',name) or direction not in ('Both',d):continue
        # The historical synthetic spread must not grant extra score points.
        if score(i,h,d,{})['core_score']<cfg['min_score']:continue
        wide=r.get('reason','').startswith('Structural stop exceeds')
        if r['status'] not in ('Qualified','Pending confirmation') and not (refine and wide):continue
        fi,f=at('5m',close_at);gi,_=at('4h',close_at)
        if fi is None or gi is None:skipped+=1;continue
        if any(extra_confirmation(x,d,tf,r.get('qualification_path','Strict')) for tf,x in (('5m',fi),('4h',gi))):continue
        if policy=='timing':
            m=minutes[max(0,k-349):k+1]
            try:
                mi,three=short_context(m,close_at)
                if exhaustion_reason(d,fi,mi,three,m):continue
            except ValueError:skipped+=1;continue
        atr=i['atr'];r['entry_path']='15m confirmed'
        if wide:
            m=minutes[max(0,k-349):k+1];mi=indicators(m)
            try:r=refine_entry(product,ticker,r,i,h,fi,mi,f,m,cfg0,available=equity,risk_available=riskleft)
            except ValueError:continue
            atr=mi['atr']
        pending=(r,atr,key)
    def metrics(items):
        wins=[t['net'] for t in items if t['net']>0];loss=[t['net'] for t in items if t['net']<0];n=len(items);net=sum(t['net'] for t in items);return {'trades':n,'win_rate':len(wins)/n*100 if n else None,'net_pnl':net,'expectancy':net/n if n else None,'profit_factor':sum(wins)/-sum(loss) if loss else None}
    groups={}
    for key in sorted({t['entry_path'] for t in trades}):groups[key]=metrics([t for t in trades if t['entry_path']==key]);groups[key]['net']=groups[key]['net_pnl']
    first=curve[0]['time'] if curve else minutes[210]['time'];split=first+.7*(minutes[-1]['time']-first)
    early=metrics([t for t in trades if t['at']<split]);late=metrics([t for t in trades if t['at']>=split]);streak=worst=0
    for t in trades:streak=streak+1 if t['net']<0 else 0;worst=max(worst,streak)
    return {'trades':trades,'curve':curve,'metrics':{**metrics(trades),'gross_pnl':sum(t['gross'] for t in trades),'costs':sum(t['costs'] for t in trades),'max_drawdown_pct':max((r['drawdown'] for r in curve),default=0)*100,'consecutive_losses':worst},'groups':groups,'validation_periods':{'first_70_pct':early,'last_30_pct':late},'qualification_mode':('V1.9 independent 5m (1m replay)' if policy=='fast' else 'V1.9 legacy timing guard (1m replay)' if policy=='timing' else 'Watchlist + refined entry (1m replay)' if refine else 'Baseline (1m execution replay)'),'skipped_history':skipped,'coverage':(('Independent paper routes: breakout and local swing reclaim; derived 3m / fresh 1m trigger; ' if policy=='fast' else 'Legacy timing veto enabled; ' if policy=='timing' else '')+'Technical research proxy: independently closed 15m/1h/4h/5m candles, next-minute execution, conservative same-bar stop precedence and fixed spread/cost estimates. Legacy modes use strict + conditional ADX; baseline checks 15m boundaries; refinement/timing modes check each minute. The experimental route uses its independent 5m timing rules. Historical news, funding history, order books, actual watch queue and multi-asset exposure unavailable. 70/30 chronological segments are descriptive, not fitted or independent validation. No profitability claim.')}
