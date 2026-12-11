"""V2.0 role-based 5m execution. Research rules, not a calibrated edge.

15m supplies context; 1h/4h supply levels and trend context, not duplicate
ADX/EMA direction gates. No look-ahead: only completed bars are accepted.
"""
from .engine import indicators, candles, num, spec, size_trade, RiskRejection, TF, score
from .entry import latest_closed

MODEL='5m structured execution'
PULLBACK='5m pullback continuation'
BREAKOUT='5m range breakout'
REVERSAL='5m level reaction'
MODELS=(MODEL,PULLBACK,BREAKOUT,REVERSAL)
PAPER_SCORE_MODEL='V2.1 core-score paper test'
PAPER_SCORE_MIN=80

def classic_scores(i,h,ticker):
    return {d:score(i,h,d,ticker)['core_score'] for d in ('LONG','SHORT')}


class StructuredRejection(ValueError):
    def __init__(self, reasons, candidate=None):
        super().__init__(' | '.join(reasons));self.candidate=candidate or {}


def levels(rows, n=32):
    """Confirmed 2-sided swing levels; no pivot requiring future bars."""
    r=rows[-n:]; highs=[]; lows=[]
    for k in range(2,len(r)-2):
        neighbors=r[k-2:k]+r[k+1:k+3]
        if all(r[k]['high']>x['high'] for x in neighbors):highs.append(r[k]['high'])
        if all(r[k]['low']<x['low'] for x in neighbors):lows.append(r[k]['low'])
    return highs,lows


def streamlined_setup(product,ticker,series,cfg,context,at,available,risk_available,*,prepared=None,model='All',direction='Both',paper_score_only=False):
    if model not in ('All',*MODELS):raise ValueError('Unknown streamlined strategy')
    if direction not in ('Both','LONG','SHORT'):raise ValueError('Unknown direction')
    for tf in ('5m','15m','1h','4h'):
        rows=series.get(tf,[])
        # Validate the actual OHLC values too, not just time spacing.
        if not latest_closed(rows,tf,at) or len(candles(rows,TF[tf],at))!=len(rows):raise ValueError('Fresh valid '+tf+' history required')
    f,p,h,g=(series[k] for k in ('5m','15m','1h','4h'))
    fi,i,hi,gi=prepared if prepared is not None else tuple(indicators(x) for x in (f,p,h,g))
    if cfg['kill']:raise ValueError('Kill switch')
    if fi['abnormal'] or i['abnormal'] or i['atr_pct']>4:raise ValueError('Abnormal execution/context volatility')
    if fi['atr']<=0:raise ValueError('Invalid execution ATR')
    q=ticker.get('quotes') or {};a=num(q.get('best_ask'));b=num(q.get('best_bid'));live=num(ticker.get('close'))
    if not a or not b or not live or min(a,b,live)<=0 or a<b:raise ValueError('Executable quote unavailable')
    spread=(a-b)/((a+b)/2)*10000
    if spread>cfg['max_spread_bps']:raise ValueError('Wide spread')
    tick=spec(product)['tick'];atr=fi['atr'];last=f[-1];prev=f[-2];close=last['close'];trigger=last['time']+300
    # Use 15m/1h/4h confirmed levels for room to target and major level reactions.
    # Include 15m prior range extremes; do not use the 5h range as the stop.
    high_levels=[];low_levels=[];major_highs=[];major_lows=[]
    for rows in (p,h,g):
        hh,ll=levels(rows);high_levels.extend(hh);low_levels.extend(ll)
        if rows is not p:major_highs.extend(hh);major_lows.extend(ll)
    high_levels.append(i['resistance']);low_levels.append(i['support'])
    reasons=[];results=[];blocked=[]
    prior_highs,prior_lows=levels(p[:-3]);prior_highs+=major_highs+[max(r['high'] for r in p[-23:-3])];prior_lows+=major_lows+[min(r['low'] for r in p[-23:-3])]
    for s,d in ((1,'LONG'),(-1,'SHORT')):
        if direction not in ('Both',d):continue
        candidate={}
        try:
            if (context(d) or {}).get('news') is False:raise ValueError('Directional news conflict')
            # 15m directional context OR a genuine reaction at a major level.
            aligned=s*(i['price']-i['ema20'])>0 or s*i['ema_slope']>0
            own=prior_lows if s==1 else prior_highs
            recent=p[-3:];extreme=min(x['low'] for x in recent) if s==1 else max(x['high'] for x in recent)
            # Level must have been touched and reclaimed by latest 15m close.
            reaction=any(abs(extreme-lvl)<=.35*i['atr'] and s*(i['price']-lvl)>=.15*i['atr'] for lvl in own)
            strong_opposed=all(x['trend']==-s and x['adx']>=25 for x in (hi,gi))
            if not paper_score_only and not (aligned or reaction):raise ValueError('15m context: neither directional bias nor confirmed level reaction')
            major=major_lows if s==1 else major_highs
            major_reaction=any(abs(extreme-lvl)<=.35*i['atr'] and s*(i['price']-lvl)>=.15*i['atr'] for lvl in major) and s*(p[-1]['close']-p[-1]['open'])>0
            if strong_opposed and not major_reaction:raise ValueError('Strong opposing 1h AND 4h; no 15m level reaction')
            # One 5m price-action trigger, not MACD+ROC+ADX+1m+3m agreement.
            rng=last['high']-last['low'];body=s*(close-last['open'])
            location=(close-last['low'])/rng if s==1 and rng>0 else (last['high']-close)/rng if rng>0 else 0
            if last['volume']<=0:raise ValueError('5m volume unavailable')
            if not paper_score_only and (body<.10*atr or location<.55):raise ValueError('5m directional close pending')
            if paper_score_only:
                if classic_scores(i,hi,ticker)[d]<PAPER_SCORE_MIN:raise ValueError('Core score below 80')
                # No forced entry merely because an older timeframe scores highly.
                if s*(close-fi['ema9'])<0 and (s*fi['macd_hist']<0 or s*(close-prev['close'])<0):raise ValueError('5m momentum is adverse; paper entry blocked')
            barrier=max(x['high'] for x in f[-4:-1]) if s==1 else min(x['low'] for x in f[-4:-1])
            breakout=s*(close-barrier)>0
            ema9=fi['ema9'];touch=min(x['low'] for x in f[-4:-1]) if s==1 else max(x['high'] for x in f[-4:-1])
            reclaim=s*(touch-ema9)<=.25*atr and s*(close-ema9)>0 and s*(close-(prev['high'] if s==1 else prev['low']))>0
            if not paper_score_only and not (breakout or reclaim):raise ValueError('5m breakout or pullback restart pending')
            if abs(close-fi['ema20'])>2.5*atr:raise ValueError('5m price extended; do not chase')
            # Single adverse directional momentum veto, not a simultaneous positive stack.
            if s*(fi['ema9']-fi['ema20'])<0 and s*fi['macd_hist']<0 and s*fi['roc']<0:raise ValueError('5m momentum still adverse')
            name=PAPER_SCORE_MODEL if paper_score_only else REVERSAL if reaction and (not aligned or strong_opposed) else PULLBACK if reclaim else BREAKOUT
            if model not in ('All',MODEL,name):raise ValueError('Selected setup type not present')
            evidence=[('15m context',True,25),('5m structural trigger',True,35),('15m direction aligned',aligned,10),('1h/4h not both opposing',not strong_opposed,10),('5m volume >= 1x',fi['relative_volume']>=1,10),('5m momentum supportive',s*fi['macd_hist']>0,10)]
            legacy=score(i,hi,d,ticker,context(d)) if paper_score_only else None
            points=legacy['core_score'] if legacy else sum(w for _,ok,w in evidence if ok)
            candidate={'direction':d,'strategy':name,'core_score':points,'score':points,'qualification_path':'V2.1 manual score paper' if paper_score_only else 'V2.0 role-based','entry_path':'15m core score / 5m paper risk' if paper_score_only else '15m context / 5m execution','entry_trigger_time':trigger,'trigger_tf':'5m','probability':'Not validated'}
            e=a if s==1 else b
            if max(abs(e-close),abs(live-close))>.6*atr:raise ValueError('Price moved away from 5m trigger; do not chase')
            # Actual local 5m invalidation level, including trigger bar; never clip to 1%.
            swing=f[-3:] if paper_score_only else f[-4:];boundary=min(x['low'] for x in swing) if s==1 else max(x['high'] for x in swing)
            if s*(e-boundary)<=0:raise ValueError('Local protective swing invalid')
            stop=e-s*max(s*(e-boundary)+max(tick,.15*atr),.65*atr)
            # Dynamic target, capped at nearest known obstacle and 3 ATR projection.
            obstacles=[x for x in (high_levels if s==1 else low_levels) if s*(x-e)>0]
            distance=3*atr;method='5m ATR projection (3x, research assumption)'
            if obstacles:
                nearest=min(obstacles,key=lambda x:s*(x-e));room=s*(nearest-e)-tick
                if room<distance:distance=room;method='Nearest confirmed 15m/1h/4h level'
            if distance<=0:raise ValueError('No room before opposing level')
            target=e+s*distance
            sized=size_trade(product,e,stop,target,d,cfg,spread,available,risk_available)
            # Advisory evidence score. No duplicated score cutoff after the hard gates.
            results.append({**sized,'direction':d,'strategy':name,'core_score':points,'score':legacy['score'] if legacy else points,'coverage':legacy['coverage'] if legacy else None,'probability':'Not validated','evidence':legacy['evidence'] if legacy else [{'name':n,'state':'Pass' if ok else 'Fail','weight':w} for n,ok,w in evidence],'entry_path':'15m core score / 5m paper risk' if paper_score_only else '15m context / 5m execution','qualification_path':'V2.1 manual score paper' if paper_score_only else 'V2.0 role-based','target_method':method,'entry_atr':atr,'entry_trigger_time':trigger,'trigger_tf':'5m','confirmation_times':{k:series[k][-1]['time']+TF[k] for k in ('5m','15m','1h','4h')},'status':'Paper candidate' if paper_score_only else 'Qualified','paper_only':paper_score_only,'reason':'Score-based simulation; standard trigger not required; risk checks passed' if paper_score_only else '5m price-action trigger, context and estimated risk passed','alignment':{'15m':i['trend'],'1h':hi['trend'],'4h':gi['trend'],'5m':fi['trend']}})
        except ValueError as ex:
            reasons.append(f'{d}: {ex}')
            if candidate:
                if isinstance(ex,RiskRejection):candidate.update(ex.diagnostics)
                candidate.update(blocking_reason=str(ex),status='Watchlist' if str(ex).startswith('Price moved away') else 'Rejected');blocked.append(candidate)
    if not results:raise StructuredRejection(reasons,max(blocked,key=lambda r:r['core_score']) if blocked else None)
    return max(results,key=lambda r:(r['core_score'],r['rr']))


def score_paper_setup(product,ticker,series,cfg,context,at,available,risk_available,direction,*,prepared=None):
    if direction not in ('LONG','SHORT'):raise ValueError('Select a single paper direction')
    return streamlined_setup(product,ticker,series,cfg,context,at,available,risk_available,prepared=prepared,direction=direction,paper_score_only=True)
