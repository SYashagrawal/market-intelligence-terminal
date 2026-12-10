"""V1.9: closed-bar timing guard and independent experimental paper route.
Thresholds are research assumptions, not calibrated trading probabilities.
"""
from .engine import *
from .entry import latest_closed

FAST_NAME='5m pullback restart (paper research)'
FAST_INTERVAL=60
FAST_BATCH=8

def aggregate_three(minutes, at):
    """UTC-aligned 3m bars; never include incomplete or gapped groups."""
    groups={}
    for r in candles(minutes,60,at):groups.setdefault(r['time']//180*180,[]).append(r)
    out=[]
    for t,rs in sorted(groups.items()):
        if t+180>at or [r['time'] for r in rs]!=[t,t+60,t+120]:continue
        out.append({'time':t,'open':rs[0]['open'],'high':max(r['high'] for r in rs),'low':min(r['low'] for r in rs),'close':rs[-1]['close'],'volume':sum(r['volume'] for r in rs)})
    return out

def short_context(minutes,at):
    if not latest_closed(minutes,'1m',at):raise ValueError('Fresh contiguous 1m candles required')
    three=aggregate_three(minutes,at)
    if not contiguous(three,180,30) or not 0<=at-three[-1]['time']-180<180:raise ValueError('Fresh contiguous derived 3m candles required')
    closes=[r['close'] for r in three]
    return indicators(minutes),{'price':closes[-1],'ema9':float(ema(closes,9)[-1]),'delta':closes[-1]-closes[-3]}

def exhaustion_reason(direction,five,one,three,minutes):
    """Only veto a corroborated adverse lower-timeframe move, not RSI alone."""
    s=1 if direction=='LONG' else -1
    if five['abnormal'] or one['abnormal']:return 'Lower-timeframe abnormal volatility'
    adverse_three=s*(three['price']-three['ema9'])<0 and s*three['delta']<0
    adverse_one=s*one['macd_hist']<0 and s*(one['price']-one['ema9'])<0 and s*(minutes[-1]['close']-minutes[-3]['close'])<0
    fading_five=s*five['macd_hist']<s*five['macd_prev'] and (s*five['roc']<=0 or s*(five['price']-five['ema9'])<0)
    if adverse_three and (adverse_one or fading_five):return 'Timing: adverse 3m move confirmed by 1m/5m momentum'
    return ''

def fast_setup(product,ticker,series,cfg,context,at,available,risk_available,prepared=None):
    """Independent 5m parent, 3m alignment, new 1m micro-breakout; paper only.
    Inputs must be closed and contiguous. Uses a confirmed recent swing, not a clipped stop.
    """
    for tf in ('1m','5m','15m','1h','4h'):
        if not latest_closed(series[tf],tf,at):raise ValueError('Fresh '+tf+' history required')
    m,f=series['1m'],series['5m'];one,three=short_context(m,at)
    five,i,h,g=prepared if prepared is not None else tuple(indicators(series[k]) for k in ('5m','15m','1h','4h'))
    if cfg['kill']:raise ValueError('Kill switch')
    abnormal=[k for k,x in zip(('1m','5m','15m','1h','4h'),(one,five,i,h,g)) if x['abnormal']]
    if abnormal:raise ValueError('Abnormal volatility: '+', '.join(abnormal))
    if i['atr_pct']>4:raise ValueError('15m ATR exceeds 4%')
    q=ticker.get('quotes') or {};a=num(q.get('best_ask'));b=num(q.get('best_bid'));live=num(ticker.get('close'))
    if not a or not b or min(a,b)<=0 or a<b or not live or live<=0:raise ValueError('Executable quote unavailable')
    spread=(a-b)/((a+b)/2)*10000
    if spread>cfg['max_spread_bps']:raise ValueError('Wide spread')
    tick=spec(product)['tick'];reasons=[];results=[]
    for s,d in ((1,'LONG'),(-1,'SHORT')):
        try:
            if any(x['trend']==-s and x['adx']>=20 for x in (h,g)):raise ValueError('Strong opposing 1h/4h trend')
            if i['trend']==-s and s*i['macd_hist']<0 and s*i['roc']<0:raise ValueError('Opposing 15m momentum')
            if (context(d) or {}).get('news') is False:raise ValueError('News conflict')
            if not (s*(five['ema9']-five['ema20'])>0 and s*(five['price']-five['ema20'])>0 and s*five['macd_hist']>0 and s*five['roc']>0):raise ValueError('5m directional momentum pending')
            if s*(three['price']-three['ema9'])<=0 or s*three['delta']<=0:raise ValueError('3m directional momentum pending')
            reason=exhaustion_reason(d,five,one,three,m)
            if reason:raise ValueError(reason)
            # Prior 5m pullback within 0.3 ATR of current EMA9, excluding newest candle.
            # Directional EMA/price and fresh 1m trigger must confirm the restart.
            recent=f[-5:-1];pullback=min(r['low'] for r in recent) if s==1 else max(r['high'] for r in recent)
            if s*(pullback-five['ema9'])>five['atr']*.3:raise ValueError('Recent 5m pullback pending')
            if abs(five['price']-five['ema20'])>1.5*five['atr']:raise ValueError('5m move extended; do not chase')
            barrier=max(r['high'] for r in m[-4:-1]) if s==1 else min(r['low'] for r in m[-4:-1])
            if not(s*(one['price']-barrier)>0 and s*one['macd_hist']>0 and s*one['roc']>0 and s*(one['macd_hist']-one['macd_prev'])>=0 and one['bull_candle' if s==1 else 'bear_candle']):raise ValueError('Fresh 1m directional breakout / acceleration pending')
            if one['relative_volume']<.8 or five['relative_volume']<.8:raise ValueError('Lower timeframe volume below minimum')
            e=a if s==1 else b
            if abs(e-one['price'])>.6*one['atr'] or abs(live-one['price'])>.6*one['atr']:raise ValueError('Entry drift; do not chase')
            # Include the newest closed 5m candle and minutes since its close.
            # Do not put a stop inside a newly formed adverse swing.
            swing=f[-5:]+[r for r in m if r['time']>=f[-1]['time']+300]
            boundary=min(r['low'] for r in swing) if s==1 else max(r['high'] for r in swing)
            if s*(e-boundary)<=0:raise ValueError('Protective swing invalid')
            # No mechanical tightening: preserve recent swing plus buffer and ATR noise floor.
            structural=boundary-s*max(tick,.25*five['atr']);stop=e-s*max(s*(e-structural),1.0*five['atr'])
            target,method=select_target(product,e,d,five,'Trend continuation')
            # Independent fixed score; no missing optional-data credit or win probability.
            evidence=[('5m direction',True,25),('3m direction',True,20),('Fresh 1m trigger',True,20),('15m trend aligned',i['trend']==s,10),('1h trend aligned',h['trend']==s,5),('5m volume >=1.15x',five['relative_volume']>=1.15,10),('5m acceleration',s*(five['macd_hist']-five['macd_prev'])>=0,5),('1m volume >=1x',one['relative_volume']>=1,5)]
            score_value=sum(w for _,ok,w in evidence if ok)
            if score_value<cfg['min_score']:raise ValueError(f'Experimental timing score {score_value}/100 below threshold')
            sized=size_trade(product,e,stop,target,d,cfg,spread,available,risk_available)
            results.append({**sized,'direction':d,'strategy':FAST_NAME,'core_score':score_value,'evidence':[{'name':n,'state':'Pass' if ok else 'Fail','weight':w} for n,ok,w in evidence],'entry_path':'Independent 5m / derived 3m / fresh 1m','qualification_path':'Experimental paper only','target_method':method,'entry_atr':one['atr'],'entry_trigger_time':m[-1]['time']+60,'confirmation_times':{k:series[k][-1]['time']+TF[k] for k in series},'status':'Paper candidate','reason':'Experimental timing and estimated risk passed','paper_only':True})
        except ValueError as ex:reasons.append(f'{d}: {ex}')
    if not results:raise ValueError(' | '.join(reasons))
    return max(results,key=lambda r:(r['core_score'],r['rr']))

RESTART_NAME='1m reclaim / 5m pullback (paper research)'

def reclaim_setup(product,ticker,series,cfg,context,at,available,risk_available,prepared=None):
    """Independent experimental pullback-reclaim model. Never a standard signal.

    Different trigger and local invalidation structure, not a bypass of the
    original strategy's failed rules. Keep shared risk and liquidity guards.
    """
    for tf in ('1m','5m','15m','1h','4h'):
        if not latest_closed(series[tf],tf,at):raise ValueError('Fresh '+tf+' history required')
    m,f=series['1m'],series['5m'];one,three=short_context(m,at)
    five,i,h,g=prepared if prepared is not None else tuple(indicators(series[k]) for k in ('5m','15m','1h','4h'))
    if cfg['kill']:raise ValueError('Kill switch')
    abnormal=[k for k,x in zip(('1m','5m','15m','1h','4h'),(one,five,i,h,g)) if x['abnormal']]
    if abnormal:raise ValueError('Abnormal volatility: '+', '.join(abnormal))
    if i['atr_pct']>4:raise ValueError('15m ATR exceeds 4%')
    q=ticker.get('quotes') or {};a=num(q.get('best_ask'));b=num(q.get('best_bid'));live=num(ticker.get('close'))
    if not a or not b or min(a,b)<=0 or a<b or not live or live<=0:raise ValueError('Executable quote unavailable')
    spread=(a-b)/((a+b)/2)*10000
    if spread>cfg['max_spread_bps']:raise ValueError('Wide spread')
    tick=spec(product)['tick'];reasons=[];results=[]
    prev_ema=float(ema([r['close'] for r in m[:-1]],9)[-1])
    for s,d in ((1,'LONG'),(-1,'SHORT')):
        try:
            if any(x['trend']==-s and x['adx']>=20 for x in (h,g)):raise ValueError('Strong opposing 1h/4h trend')
            if i['trend']==-s and s*i['macd_hist']<0 and s*i['roc']<0:raise ValueError('Opposing 15m momentum')
            if (context(d) or {}).get('news') is False:raise ValueError('News conflict')
            if not(s*(five['ema9']-five['ema20'])>0 and s*(five['price']-five['ema20'])>0 and s*five['roc']>0):raise ValueError('5m trend / ROC pending')
            # Reject a confirmed adverse 3m move, rather than requiring both 3m momentum tests to be positive.
            if s*(three['price']-three['ema9'])<0 and s*three['delta']<0:raise ValueError('Adverse 3m context')
            reason=exhaustion_reason(d,five,one,three,m)
            if reason:raise ValueError(reason)
            if abs(five['price']-five['ema20'])>1.5*five['atr']:raise ValueError('5m move extended; do not chase')
            # A pullback crosses the prior EMA9 and the newest closed minute reclaims it
            # with a directional close through the prior minute's extreme. No acceleration requirement.
            prev=m[-2];latest=m[-1]
            if not(s*(prev['close']-prev_ema)<=0 and s*(latest['close']-one['ema9'])>0 and s*(latest['close']-prev['high' if s==1 else 'low'])>0 and s*one['macd_hist']>0 and s*(latest['close']-latest['open'])>0):raise ValueError('Fresh 1m EMA reclaim / directional close pending')
            if one['relative_volume']<.8 or five['relative_volume']<.8:raise ValueError('Lower timeframe volume below minimum')
            # Local invalidation: a confirmed 1m pivot from the last eight closed candles.
            # A subsequent candle must not have violated the pivot; include all later extrema.
            recent=m[-8:];k='low' if s==1 else 'high'
            pivots=[j for j in range(1,len(recent)-1) if s*(recent[j][k]-recent[j-1][k])<0 and s*(recent[j][k]-recent[j+1][k])<0 and all(s*(r[k]-recent[j][k])>=0 for r in recent[j+1:])]
            if not pivots:raise ValueError('Confirmed unbroken local swing pending')
            pivot=recent[pivots[-1]][k];e=a if s==1 else b
            if s*(e-pivot)<=0:raise ValueError('Protective swing invalid')
            if abs(e-one['price'])>.6*one['atr'] or abs(live-one['price'])>.6*one['atr']:raise ValueError('Entry drift; do not chase')
            # Do not clip the actual swing. Noise buffer is separate from the 1% hard cap.
            stop=e-s*max(s*(e-pivot)+max(tick,.25*one['atr']),one['atr'],.5*five['atr'])
            target,method=select_target(product,e,d,five,'Trend continuation')
            evidence=[('5m trend / ROC',True,25),('3m not adverse',True,10),('Fresh 1m reclaim',True,25),('Confirmed protective swing',True,10),('15m trend aligned',i['trend']==s,10),('1h trend aligned',h['trend']==s,5),('5m MACD aligned',s*five['macd_hist']>0,5),('5m volume >=1x',five['relative_volume']>=1,5),('1m volume >=1x',one['relative_volume']>=1,5)]
            score_value=sum(w for _,ok,w in evidence if ok)
            if score_value<cfg['min_score']:raise ValueError(f'Experimental reclaim score {score_value}/100 below threshold')
            sized=size_trade(product,e,stop,target,d,cfg,spread,available,risk_available)
            results.append({**sized,'direction':d,'strategy':RESTART_NAME,'core_score':score_value,'evidence':[{'name':n,'state':'Pass' if ok else 'Fail','weight':w} for n,ok,w in evidence],'entry_path':'5m bias / 1m reclaim / confirmed local swing','qualification_path':'Experimental paper only','target_method':method,'entry_atr':one['atr'],'entry_trigger_time':m[-1]['time']+60,'confirmation_times':{k:series[k][-1]['time']+TF[k] for k in series},'status':'Paper candidate','reason':'Experimental reclaim and estimated risk passed','paper_only':True})
        except ValueError as ex:reasons.append(f'{d}: {ex}')
    if not results:raise ValueError(' | '.join(reasons))
    return max(results,key=lambda r:(r['core_score'],r['rr']))


def research_setup(product,ticker,series,cfg,context,at,available,risk_available,prepared=None,model='All'):
    """Original breakout first; reclaim is a separately identified paper model."""
    reasons=[]
    for name,fn in ((FAST_NAME,fast_setup),(RESTART_NAME,reclaim_setup)):
        if model not in ('All',name):continue
        try:return fn(product,ticker,series,cfg,context,at,available,risk_available,prepared)
        except ValueError as ex:reasons.append(f'{name}: {ex}')
    raise ValueError(' || '.join(reasons) or 'Unknown paper model')
