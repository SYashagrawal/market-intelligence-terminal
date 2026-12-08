import time,math
from .engine import *

def run_backtest(rows,product,cfg,tf='15m',strategy='All',direction='Both',warmup=210):
    if len(rows)<250:raise ValueError('At least 250 candles required')
    if not contiguous(rows,TF[tf],len(rows)):raise ValueError('Historical data has gaps')
    trades=[];equity=cfg['capital'];curve=[{'time':rows[warmup-1]['time'],'equity':equity,'drawdown':0}];peak=equity;pos=None;pending=None;fees=0
    for k in range(warmup,len(rows)):
        bar=rows[k];hist=rows[max(0,k-350):k];i=indicators(hist)
        if pending and not pos:
            d,name,stop,signal_i=pending;s=1 if d=='LONG' else -1;e=bar['open'];
            try:
                if abs(e-signal_i['price'])>signal_i['atr']*.6:raise ValueError('Entry drift')
                target,source=select_target(product,e,d,signal_i,name)
                pos={**size_trade(product,e,stop,target,d,{**cfg,'capital':equity},available=equity,risk_available=min(cfg['portfolio_risk'],cfg['daily_loss'])),'direction':d,'strategy':name,'at':bar['time'],'target_method':source}
            except ValueError:pass
            pending=None
        if pos:
            s=1 if pos['direction']=='LONG' else -1;stop=pos['stop'];target=pos['target'];hitstop=bar['low']<=stop if s==1 else bar['high']>=stop;hittarget=bar['high']>=target if s==1 else bar['low']<=target
            if hitstop or hittarget or k==len(rows)-1:
                x=min(stop,bar['open']) if s==1 and hitstop else max(stop,bar['open']) if s==-1 and hitstop else target if hittarget else bar['close'];g,n,c=pnl(pos['entry'],x,pos['qty'],pos['direction'],pos['multiplier'],pos['fx'],pos['fee'],pos['slip'],pos['funding']);equity+=n;fees+=c;peak=max(peak,equity);curve.append({'time':bar['time'],'equity':equity,'drawdown':(peak-equity)/peak if peak else 0});trades.append({**pos,'exit':x,'exit_at':bar['time'],'gross':g,'net':n,'reason':'Stop (conservative)' if hitstop else 'Target' if hittarget else 'End of test'});pos=None
        if not pos and k<len(rows)-1 and equity>0:
            # Single timeframe historical proxy; only data known at bar close. Next bar opens position.
            i=indicators(rows[max(0,k-349):k+1]);options=strategies(i,i)
            for d,name in options:
                if strategy not in ('All',name) or direction not in ('Both',d):continue
                if i['abnormal']:continue
                dist=max(i['atr']*1.5,i['price']-i['support'] if d=='LONG' else i['resistance']-i['price']);pending=(d,name,i['price']-(1 if d=='LONG' else -1)*dist,i);break
    wins=[t['net'] for t in trades if t['net']>0];losses=[t['net'] for t in trades if t['net']<0];n=len(trades); streak=worst=0
    for t in trades:streak=streak+1 if t['net']<0 else 0;worst=max(worst,streak)
    groups={}
    for t in trades:
        for key in (t['strategy'],t['direction']):
            g=groups.setdefault(key,{'trades':0,'net':0});g['trades']+=1;g['net']+=t['net']
    return {'trades':trades,'curve':curve,'metrics':{'trades':n,'win_rate':len(wins)/n*100 if n else None,'net_pnl':equity-cfg['capital'],'gross_pnl':sum(t['gross'] for t in trades),'costs':fees,'max_drawdown_pct':max(p['drawdown'] for p in curve)*100,'expectancy':(equity-cfg['capital'])/n if n else None,'profit_factor':sum(wins)/-sum(losses) if losses else None,'avg_win':sum(wins)/len(wins) if wins else None,'avg_loss':sum(losses)/len(losses) if losses else None,'consecutive_losses':worst},'groups':groups,'coverage':'Technical-only single-timeframe strategy replay; no historical news, order book, score qualification, walk-forward, intraday portfolio/daily loss simulation, or funding history. Current contract specifications and constant cost estimates used. Not a live strategy validation.'}
