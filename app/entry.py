"""Conservative entry refinement. Only confirmed parent strategies may use this path."""
from .engine import *

WATCH_LIMIT=8
WATCH_INTERVAL=60

def latest_closed(rows,tf,at):
    step=TF[tf]
    return contiguous(rows,step) and rows[-1]['time']+step<=at<rows[-1]['time']+2*step

def watch_candidate(row):
    if row.get('analysis_state')!='Analysed':return False
    if row.get('status')=='Qualified':return True
    if row.get('status')=='No setup':
        t=row.get('closest_strategy') or {}
        return row.get('diagnostic_core_score',0)>=70 and t.get('total',0)>0 and t.get('passed',0)/t['total']>=.75
    return row.get('status') in ('Watchlist','Rejected') and row.get('core_score',row.get('diagnostic_core_score',0))>=70 and (row.get('status')=='Watchlist' or row.get('reason','').startswith(('Structural stop exceeds','Stale or missing ticker','Missing or wide bid/ask','Net reward below economic floor')))

def refine_entry(product,ticker,parent,i,h,five,one,five_rows,one_rows,cfg,context=None,available=None,risk_available=None):
    """A distinct 5m structural entry, not a mechanical tightening of a 15m stop.
    Caller must supply fresh independently closed candles. Original strategy and
    core score are rechecked; all other scanner safeguards still apply.
    """
    if not parent.get('reason','').startswith('Structural stop exceeds'):
        raise ValueError('Refinement requires a confirmed parent with a wide structural stop')
    d=parent['direction'];name=parent['strategy'];s=1 if d=='LONG' else -1
    test=next((x for x in strategy_checks(i,h) if x['direction']==d and x['strategy']==name and x['eligible']),None)
    if not test or name not in ('Trend continuation','Momentum expansion','Breakout & retest','Compression breakout'):
        raise ValueError('Parent strategy is not eligible for refinement')
    if score(i,h,d,ticker,context)['core_score']<cfg['min_score'] or cfg['kill'] or (context or {}).get('news') is False:
        raise ValueError('Parent score, news or kill switch blocks refinement')
    if any(x['abnormal'] for x in (i,h,five,one)) or i['atr_pct']>4:
        raise ValueError('Abnormal volatility')
    if five['trend']!=s or not(s*five['macd_hist']>0 and s*five['roc']>0):
        raise ValueError('5m directional trend and momentum pending')
    if one['trend']==-s or not(s*one['macd_hist']>0 and s*one['roc']>0) or not one['bull_candle' if s==1 else 'bear_candle']:
        raise ValueError('1m momentum / directional close pending')
    if len(five_rows)<6 or len(one_rows)<5:raise ValueError('Insufficient entry history')
    barrier=max(r['high'] for r in one_rows[-4:-1]) if s==1 else min(r['low'] for r in one_rows[-4:-1])
    if s*(one['price']-barrier)<=0:raise ValueError('1m closed micro-breakout pending')
    if one['relative_volume']<1.0:raise ValueError('1m volume confirmation pending')
    q=ticker.get('quotes') or {};a=num(q.get('best_ask'));b=num(q.get('best_bid'));live=num(ticker.get('close'))
    if not a or not b or not live or a<b:raise ValueError('Missing executable quote')
    spread=(a-b)/((a+b)/2)*10000
    if spread>cfg['max_spread_bps']:raise ValueError('Wide spread')
    e=a if s==1 else b
    if abs(e-i['price'])>i['atr']*.6 or abs(live-i['price'])>i['atr']*.6 or abs(e-one['price'])>one['atr']*.6:
        raise ValueError('Entry outside confirmed price range; do not chase')
    tick=spec(product)['tick'];boundary=min(r['low'] for r in five_rows[-6:]) if s==1 else max(r['high'] for r in five_rows[-6:]);buffer=max(tick,five['atr']*.25)
    stop=boundary-s*buffer
    if s*(e-boundary)<=0:raise ValueError('5m structure is not on the protective side of entry')
    # Never tighten the structural stop to force 1%; require enough room for 5m noise.
    stop=e-s*max(s*(e-stop),1.5*five['atr'])
    target,source=select_target(product,e,d,i,name)
    result=size_trade(product,e,stop,target,d,cfg,spread,available,risk_available)
    return {**parent,**result,**score(i,h,d,ticker,context),'status':'Pending confirmation','reason':'Refined 5m structure / 1m closed trigger; extra confirmations required','entry_path':'5m structure / 1m trigger','entry_trigger_time':one_rows[-1]['time']+60,'target_method':source,'qualification_path':test['qualification_path']}
