import time,math
from bisect import bisect_right
from .engine import *

def run_backtest(rows,product,cfg,tf='15m',strategy='All',direction='Both',warmup=210,extra_rows=None,allow_conditional=True):
    if len(rows)<250:raise ValueError('At least 250 candles required')
    if not contiguous(rows,TF[tf],len(rows)):raise ValueError('Historical data has gaps')
    mtf=tf=='15m' and extra_rows is not None
    if mtf and any(not extra_rows.get(k) for k in ('1h','4h','5m')):raise ValueError('Multi-timeframe replay needs 1h, 4h and 5m history')
    indexes={k:[r['time']+TF[k] for r in extra_rows[k]] for k in ('1h','4h','5m')} if mtf else {}
    cache={}
    def confirmed(tf0,at):
        end=bisect_right(indexes[tf0],at); key=(tf0,end)
        if key in cache:return cache[key]
        hist=extra_rows[tf0][max(0,end-350):end]
        if not contiguous(hist,TF[tf0]) or at-indexes[tf0][end-1]>=TF[tf0]:return None
        value=indicators(hist);cache[key]=value
        if len(cache)>64:cache.pop(next(iter(cache)))
        return value
    skipped_history=0
    trades=[];equity=cfg['capital'];curve=[{'time':rows[warmup-1]['time'],'equity':equity,'drawdown':0}];peak=equity;pos=None;pending=None;fees=0
    for k in range(warmup,len(rows)):
        bar=rows[k];hist=rows[max(0,k-350):k];i=indicators(hist)
        if pending and not pos:
            d,name,stop,signal_i,path=pending;s=1 if d=='LONG' else -1;e=bar['open'];
            try:
                if abs(e-signal_i['price'])>signal_i['atr']*.6:raise ValueError('Entry drift')
                target,source=select_target(product,e,d,signal_i,name)
                pos={**size_trade(product,e,stop,target,d,{**cfg,'capital':equity},available=equity,risk_available=min(cfg['portfolio_risk'],cfg['daily_loss'])),'direction':d,'strategy':name,'at':bar['time'],'target_method':source,'qualification_path':path}
            except ValueError:pass
            pending=None
        if pos:
            s=1 if pos['direction']=='LONG' else -1;stop=pos['stop'];target=pos['target'];hitstop=bar['low']<=stop if s==1 else bar['high']>=stop;hittarget=bar['high']>=target if s==1 else bar['low']<=target
            if hitstop or hittarget or k==len(rows)-1:
                x=min(stop,bar['open']) if s==1 and hitstop else max(stop,bar['open']) if s==-1 and hitstop else target if hittarget else bar['close'];g,n,c=pnl(pos['entry'],x,pos['qty'],pos['direction'],pos['multiplier'],pos['fx'],pos['fee'],pos['slip'],pos['funding']);equity+=n;fees+=c;peak=max(peak,equity);curve.append({'time':bar['time'],'equity':equity,'drawdown':(peak-equity)/peak if peak else 0});trades.append({**pos,'exit':x,'exit_at':bar['time'],'gross':g,'net':n,'reason':'Stop (conservative)' if hitstop else 'Target' if hittarget else 'End of test'});pos=None
        if not pos and k<len(rows)-1 and equity>0:
            # Only candles closed by the signal timestamp can enter the decision.
            i=indicators(rows[max(0,k-349):k+1]);at=bar['time']+TF[tf]
            h=confirmed('1h',at) if mtf else i
            if h is None:skipped_history+=1;continue
            if i['abnormal'] or h['abnormal'] or i['atr_pct']>4:continue
            tests=strategy_checks(i,h)
            options=[t for t in tests if t['eligible'] and (t['qualification_path']=='Strict' or (mtf and allow_conditional))]
            # Historical quote spread is unavailable. No positive points awarded for it.
            options.sort(key=lambda t:(t['qualification_path']=='Strict',score(i,h,t['direction'],{})['core_score']),reverse=True)
            for test in options:
                d,name,path=test['direction'],test['strategy'],test['qualification_path']
                if strategy not in ('All',name) or direction not in ('Both',d):continue
                if mtf:
                    if score(i,h,d,{})['core_score']<cfg['min_score']:continue
                    extra=[(tf0,confirmed(tf0,at)) for tf0 in ('4h','5m')]
                    if any(x is None for _,x in extra):skipped_history+=1;continue
                    if any(extra_confirmation(x,d,tf0,path) for tf0,x in extra):continue
                dist=max(i['atr']*1.5,i['price']-i['support'] if d=='LONG' else i['resistance']-i['price']);pending=(d,name,i['price']-(1 if d=='LONG' else -1)*dist,i,path);break
    wins=[t['net'] for t in trades if t['net']>0];losses=[t['net'] for t in trades if t['net']<0];n=len(trades); streak=worst=0
    for t in trades:streak=streak+1 if t['net']<0 else 0;worst=max(worst,streak)
    groups={}
    for t in trades:
        for key in (t['strategy'],t['direction'],t['qualification_path']):
            g=groups.setdefault(key,{'trades':0,'net':0});g['trades']+=1;g['net']+=t['net']
    return {'trades':trades,'curve':curve,'metrics':{'trades':n,'win_rate':len(wins)/n*100 if n else None,'net_pnl':equity-cfg['capital'],'gross_pnl':sum(t['gross'] for t in trades),'costs':fees,'max_drawdown_pct':max(p['drawdown'] for p in curve)*100,'expectancy':(equity-cfg['capital'])/n if n else None,'profit_factor':sum(wins)/-sum(losses) if losses else None,'avg_win':sum(wins)/len(wins) if wins else None,'avg_loss':sum(losses)/len(losses) if losses else None,'consecutive_losses':worst},'groups':groups,'qualification_mode':'Strict + conditional' if mtf and allow_conditional else 'Strict only','skipped_history':skipped_history,'coverage':('Technical-only 15m/1h/4h/5m replay with closed-candle alignment, conservative core score (no historical spread points), and shared strategy/confirmation rules. ' if mtf else 'Technical-only single-timeframe strict proxy; no score qualification or extra timeframe confirmation. Conditional ADX disabled. ')+'No historical news, executable order book, walk-forward, intraday portfolio/daily loss simulation, or funding history. Current contract specifications and constant cost estimates used. Not a live strategy validation.'}
