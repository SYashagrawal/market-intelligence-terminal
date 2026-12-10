"""Deterministic research rules, not calibrated trading probabilities."""
import math,time,hashlib
from decimal import Decimal, ROUND_FLOOR, ROUND_CEILING
import numpy as np

MIN_NET_RR=0.75  # Research assumption; not a validated edge.

TF={'1m':60,'3m':180,'5m':300,'15m':900,'30m':1800,'1h':3600,'4h':14400,'1d':86400}
DEFAULT={'capital':1000.,'risk':10.,'max_stop_pct':1.0,'leverage':3.,'allocation':1000.,'rr':2.,'min_score':80,'min_turnover':100000.,'max_spread_bps':20.,'slippage_bps':5.,'funding_reserve_bps':5.,'fx':85.,'daily_loss':30.,'portfolio_risk':30.,'max_positions':2,'interval':300,'auto':False,'research_auto_paper':False,'kill':False,'news_blackout':True,'paper_capital':1000.,'partial_pct':50.,'cooldown_losses':3,'news_blackout_minutes':60}

def num(x,default=None):
    try:
        v=float(x); return v if math.isfinite(v) else default
    except (TypeError,ValueError,OverflowError): return default

def candles(rows,seconds,now=None):
    now=time.time() if now is None else now; out={}
    for r in rows:
        try:
            t=int(r['time']); o,h,l,c,v=[float(r[k]) for k in ('open','high','low','close','volume')]
            if t%seconds or t+seconds>now or not all(map(math.isfinite,[o,h,l,c,v])) or min(o,h,l,c)<=0 or v<0 or h<max(o,c,l) or l>min(o,c): continue
            out[t]={'time':t,'open':o,'high':h,'low':l,'close':c,'volume':v}
        except (KeyError,TypeError,ValueError,OverflowError): continue
    return [out[t] for t in sorted(out)]

def contiguous(rows,step,n=210):
    tail=rows[-n:]
    return len(tail)>=n and all(b['time']-a['time']==step for a,b in zip(tail,tail[1:]))

def ema(a,n):
    a=np.asarray(a,float); out=np.empty(len(a)); out[0]=a[0]; k=2/(n+1)
    for i in range(1,len(a)): out[i]=k*a[i]+(1-k)*out[i-1]
    return out

def wilder(a,n):
    out=np.empty(len(a)); out[0]=a[0]
    for i in range(1,len(a)):out[i]=(out[i-1]*(n-1)+a[i])/n
    return out

def indicators(rows):
    o,h,l,c,v=[np.array([r[k] for r in rows],float) for k in ('open','high','low','close','volume')]; p=c[-1]
    es={n:ema(c,n) for n in (9,20,50,100,200)}; prev=np.r_[c[0],c[:-1]]; tr=np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev))); atr=wilder(tr,14)
    d=np.diff(c,prepend=c[0]); up=wilder(np.maximum(d,0),14); dn=wilder(np.maximum(-d,0),14); rsi=100*up/np.maximum(up+dn,1e-15); rsi=np.where(up+dn==0,50,rsi)
    plus=np.diff(h,prepend=h[0]); minus=-np.diff(l,prepend=l[0]); pd=100*wilder(np.where((plus>minus)&(plus>0),plus,0),14)/np.maximum(atr,1e-15); md=100*wilder(np.where((minus>plus)&(minus>0),minus,0),14)/np.maximum(atr,1e-15); adx=wilder(100*abs(pd-md)/np.maximum(pd+md,1e-15),14)
    mac=ema(c,12)-ema(c,26); hist=mac-ema(mac,9); mid=np.mean(c[-20:]); sd=np.std(c[-20:]); width=4*sd/mid; oldwidth=4*np.std(c[-40:-20])/np.mean(c[-40:-20]); sr=rsi[-14:]; obv=np.cumsum(np.sign(d)*v); rv=v[-1]/max(np.mean(v[-21:-1]),1e-15); vw=float(np.sum(((h+l+c)/3)[-24:]*v[-24:])/max(np.sum(v[-24:]),1e-15)); swing_hi=float(max(h[-21:-1])); swing_lo=float(min(l[-21:-1])); prev_hi=float(max(h[-22:-2])); prev_lo=float(min(l[-22:-2]));
    # Supertrend trailing bands
    upper=(h+l)/2+3*atr; lower=(h+l)/2-3*atr; st=upper[0]; direction=-1
    for i in range(1,len(c)):
        if upper[i]>=upper[i-1] and c[i-1]<=upper[i-1]:upper[i]=upper[i-1]
        if lower[i]<=lower[i-1] and c[i-1]>=lower[i-1]:lower[i]=lower[i-1]
        if direction==-1 and c[i]>upper[i]:direction=1
        elif direction==1 and c[i]<lower[i]:direction=-1
        st=lower[i] if direction==1 else upper[i]
    trend=1 if es[20][-1]>es[50][-1]>es[200][-1] else -1 if es[20][-1]<es[50][-1]<es[200][-1] else 0
    ret=np.diff(np.log(c[-21:]));
    return {**{f'ema{n}':float(a[-1]) for n,a in es.items()},'price':float(p),'atr':float(atr[-1]),'atr_pct':float(atr[-1]/p*100),'rsi':float(rsi[-1]),'adx':float(adx[-1]),'plus_di':float(pd[-1]),'minus_di':float(md[-1]),'macd':float(mac[-1]),'macd_hist':float(hist[-1]),'macd_prev':float(hist[-2]),'stoch_rsi':float((sr[-1]-min(sr))/max(max(sr)-min(sr),1e-15)),'roc':float(p/c[-11]-1),'obv_change':float(obv[-1]-obv[-6]),'relative_volume':float(rv),'vwap24':vw,'bb_mid':float(mid),'bb_upper':float(mid+2*sd),'bb_lower':float(mid-2*sd),'bb_width':float(width),'compression':bool(width<oldwidth*.8),'prior_compression':bool(oldwidth<4*np.std(c[-60:-40])/np.mean(c[-60:-40])*.8),'volatility':float(np.std(ret)),'support':swing_lo,'resistance':swing_hi,'trend':trend,'supertrend':float(st),'supertrend_direction':direction,'ema_slope':float(es[20][-1]-es[20][-6]),'break_up':bool(p>swing_hi),'break_down':bool(p<swing_lo),'sweep_up':bool(h[-1]>swing_hi and p<swing_hi),'sweep_down':bool(l[-1]<swing_lo and p>swing_lo),'retest_up':bool(c[-2]>prev_hi and l[-1]<=prev_hi+atr[-1]*.3 and p>prev_hi),'retest_down':bool(c[-2]<prev_lo and h[-1]>=prev_lo-atr[-1]*.3 and p<prev_lo),'bull_candle':bool(p>o[-1]),'bear_candle':bool(p<o[-1]),'abnormal':bool(tr[-1]>atr[-1]*4),'higher_structure':bool(max(h[-10:])>max(h[-20:-10]) and min(l[-10:])>min(l[-20:-10])),'lower_structure':bool(max(h[-10:])<max(h[-20:-10]) and min(l[-10:])<min(l[-20:-10])),'fvg_up':bool(l[-1]>h[-3]),'fvg_down':bool(h[-1]<l[-3])}

def regime(i):
    if i['abnormal']:return 'Abnormal volatility'
    if i['compression']:return 'Compression'
    if i['adx']>=25 and i['trend']:return 'Bullish trend' if i['trend']==1 else 'Bearish trend'
    if i['adx']<20:return 'Range'
    return 'Weak / mixed'

def strategy_checks(i,h):
    out=[];rg=regime(h)
    for s in (1,-1):
        bull=s==1; trend=h['trend']==s and h['adx']>=20; momentum=s*i['macd_hist']>0 and s*i['roc']>0; candle=i['bull_candle'] if bull else i['bear_candle']; br=i['break_up'] if bull else i['break_down']; rt=i['retest_up'] if bull else i['retest_down']; sweep=i['sweep_down'] if bull else i['sweep_up']; vol=i['relative_volume']>=1.25; pull=abs(i['price']-i['ema20'])<=i['atr']*1.2; r=i['rsi']; direction='LONG' if bull else 'SHORT'
        rules=[('Trend continuation',{'HTF trend / ADX':trend,'Controlled pullback':pull,'Momentum':momentum,'Directional candle':candle}),('Breakout & retest',{'HTF trend / ADX':trend,'Retest':rt,'Directional candle':candle,'Volume >= 1x':i['relative_volume']>=1}),('Momentum expansion',{'HTF trend / ADX':trend,'Momentum':momentum,'Volume >= 1.25x':vol,'RSI direction':r>55 if bull else r<45}),('Mean reversion',{'Range regime':rg=='Range','RSI extreme':r<35 if bull else r>65,'Directional candle':candle}),('Liquidity sweep reversal',{'Liquidity sweep':sweep,'Directional candle':candle,'Range / mixed regime':rg in ('Range','Weak / mixed')}),('Compression breakout',{'Prior compression':i['prior_compression'],'Breakout':br,'Volume >= 1.25x':vol,'HTF compatible':h['trend'] in (0,s)})]
        for name,checks in rules:
            failed=[k for k,v in checks.items() if not v]
            # Narrow exception: only a weak ADX on an already aligned HTF may be
            # deferred. Never waive entry triggers, momentum, volume or regime.
            weak_adx=(h['trend']==s and 15<=h['adx']<20 and
                      s*(h['plus_di']-h['minus_di'])>0)
            conflict=h['trend']==-s and h['adx']>=20
            conditional=(name in ('Trend continuation','Breakout & retest','Momentum expansion')
                         and len(checks)==4 and failed==['HTF trend / ADX']
                         and weak_adx and not conflict)
            strict=not failed and not conflict
            details=[]
            if 'HTF trend / ADX' in checks:
                details=[{'name':'1h trend alignment','passed':h['trend']==s,'value':{1:'Bullish',0:'Mixed',-1:'Bearish'}.get(h['trend'],'Unknown')},
                         {'name':'1h ADX >= 20','passed':h['adx']>=20,'value':round(h['adx'],2)},
                         {'name':'1h directional DI','passed':s*(h['plus_di']-h['minus_di'])>0,'value':f"+DI {h['plus_di']:.1f} / -DI {h['minus_di']:.1f}"}]
            if conflict:details.append({'name':'No strong opposing HTF trend','passed':False,'value':round(h['adx'],2)})
            out.append({'direction':direction,'strategy':name,'passed':sum(bool(v) for v in checks.values()),'total':len(checks),'failed':failed,'htf_checks':details,'qualification_path':'Strict' if strict else 'Conditional ADX' if conditional else 'Blocked','eligible':strict or conditional})
    return out

def strategies(i,h,allow_conditional=True):
    return [(r['direction'],r['strategy']) for r in strategy_checks(i,h)
            if r['eligible'] and (allow_conditional or r['qualification_path']=='Strict')]

def extra_confirmation(i,direction,tf,path):
    """Existing opposition guard plus compensating lower-TF evidence for ADX exception."""
    s=1 if direction=='LONG' else -1
    if i['trend']==-s:return f'{tf} trend conflicts with setup'
    if path=='Conditional ADX':
        if i['abnormal']:return f'{tf} abnormal volatility'
        if tf=='5m' and not (s*i['macd_hist']>0 and s*i['roc']>0 and (i['bull_candle'] if s==1 else i['bear_candle'])):
            return 'Conditional ADX: 5m momentum / closed candle confirmation pending'
    return ''

def score(i,h,direction,ticker,context=None):
    s=1 if direction=='LONG' else -1; context=context or {}; q=ticker.get('quotes') or {}; b=num(q.get('best_bid')); a=num(q.get('best_ask')); f=num(ticker.get('funding_rate')); oi=num(ticker.get('oi')); checks=[('Higher timeframe trend',h['trend']==s,15,'technical'),('Directional momentum',s*i['macd_hist']>0 and s*i['roc']>0,10,'technical'),('Directional trend strength',i['supertrend_direction']==s and i['adx']>=20,10,'technical'),('Price structure',i['higher_structure'] if s==1 else i['lower_structure'],12,'structure'),('Price vs rolling VWAP',s*(i['price']-i['vwap24'])>0,8,'structure'),('Relative volume',i['relative_volume']>=1.15,10,'volume'),('Tight quote spread',bool(a and b and a>=b and (a-b)/((a+b)/2)<.001),5,'volume'),('Funding not crowded',abs(f)<.001 if f is not None and oi is not None else None,5,'volume'),('Relevant news direction',context.get('news'),15,'news'),('Market context alignment',context.get('macro'),10,'macro')]; total=sum(w for _,x,w,_ in checks if x is not None and bool(x)); coverage=sum(w for _,x,w,_ in checks if x is not None); return {'score':total,'coverage':coverage,'evidence':[{'name':n,'state':'Unavailable' if x is None else 'Pass' if x else 'Fail','weight':w,'group':g} for n,x,w,g in checks],'core_score':round(100*sum(w for n,x,w,g in checks if g in ('technical','structure','volume') and n!='Funding not crowded' and bool(x))/70), 'probability':'Not validated'}

def tickround(p,tick,up):
    a,b=Decimal(str(p)),Decimal(str(tick));return float((a/b).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*b)

def spec(p):
    asset=(p.get('underlying_asset') or {}).get('symbol'); quote=(p.get('quoting_asset') or {}).get('symbol'); multiplier=num(p.get('contract_value')); tick=num(p.get('tick_size')); fee=num(p.get('taker_commission_rate')); im=num(p.get('initial_margin')); mm=num(p.get('maintenance_margin'))
    if p.get('notional_type')!='vanilla' or p.get('is_quanto') is not False or quote!='USD' or p.get('contract_unit_currency')!=asset or not all(x is not None and x>0 for x in (multiplier,tick,im,mm)) or fee is None or fee<0:raise ValueError('Unsupported or incomplete linear USD contract specification')
    return {'multiplier':multiplier,'tick':tick,'fee':fee*1.18,'im':im/100,'mm':mm/100,'limit':num(p.get('position_size_limit'),1),'minimum':num(p.get('minimum_order_size'),1),'step':num(p.get('size_increment'),1)}

def pnl(entry,exit,qty,side,m,fx,fee,slip,funding):
    gross=(exit-entry)*(1 if side=='LONG' else -1)*qty*m*fx; costs=(entry+exit)*qty*m*fx*(fee+slip)+entry*qty*m*fx*funding; return gross,gross-costs,costs

class RiskRejection(ValueError):
    def __init__(self,message,diagnostics):
        super().__init__(message);self.diagnostics=diagnostics

def net_rr_target(product, entry, stop, direction, cfg, spread_bps=0):
    """Minimum tick-aligned target for configured estimated net R/R.

    This is an R-multiple projection, not a forecast or resistance/support level.
    Use the same rounded entry/stop and estimated costs as size_trade.
    """
    x=spec(product); tick=x['tick']; s=1 if direction=='LONG' else -1
    entry=tickround(entry,tick,s==1); stop=tickround(stop,tick,s==-1)
    if min(entry,stop)<=0 or s*(entry-stop)<=0:raise ValueError('Invalid stop geometry')
    c=x['fee']+(cfg['slippage_bps']+spread_bps/2)/10000
    f=cfg['funding_reserve_bps']/10000
    if not 0<=c<1 or not 0<=f<1:raise ValueError('Invalid cost assumptions')
    loss=s*(entry-stop)+(entry+stop)*c+entry*f
    rr=cfg['rr']
    raw=((1+c+f)*entry+rr*loss)/(1-c) if s==1 else ((1-c-f)*entry-rr*loss)/(1+c)
    target=tickround(raw,tick,s==1)
    if target<=0 or s*(target-entry)<=0:raise ValueError('No positive target can meet estimated net risk/reward')
    return target

def base_risk_budget(cfg):
    """Unleveraged budget, capped at 1% of intended margin."""
    return max(0., min(cfg['risk'], min(cfg['capital'],cfg['allocation'])*.01))

def select_target(product,entry,direction,i,strategy):
    """Nearest opposing confirmed range boundary; ATR projection if price has broken it.
    No fixed R multiple. Projection is not a forecast. Do not jump a nearby barrier.
    """
    s=1 if direction=='LONG' else -1; tick=spec(product)['tick']
    boundary=i['resistance'] if s==1 else i['support']
    if s*(boundary-entry)>0:
        raw=boundary-s*tick; source='Opposing range boundary (one tick buffer)'
    else:
        multiple={'Momentum expansion':2.,'Compression breakout':2.,'Breakout & retest':1.75}.get(strategy,1.5)
        raw=entry+s*i['atr']*multiple; source=f'ATR projection ({multiple:g}x)'
    return tickround(raw,tick,s==-1),source

def size_trade(product,entry,stop,target,direction,cfg,spread_bps=0,available=None,risk_available=None):
    x=spec(product); m,tick,fee=x['multiplier'],x['tick'],x['fee']; fx=cfg['fx']; s=1 if direction=='LONG' else -1; lev=min(cfg['leverage'],1/x['im']); entry=tickround(entry,tick,s==1); stop=tickround(stop,tick,s==-1); target=tickround(target,tick,s==-1)
    if min(entry,stop,target)<=0 or s*(entry-stop)<=0 or s*(target-entry)<=0:raise ValueError('Invalid stop/target geometry')
    slip=(cfg['slippage_bps']+spread_bps/2)/10000; funding=cfg['funding_reserve_bps']/10000; _,loss,_=pnl(entry,stop,1,direction,m,fx,fee,slip,funding); _,reward,_=pnl(entry,target,1,direction,m,fx,fee,slip,funding); risk=-loss; rr=reward/risk; margin=entry*m*fx/lev+entry*m*fx*(fee+slip+funding)
    stop_pct=abs(entry-stop)/entry*100; target_pct=abs(target-entry)/entry*100
    cap=min(1.,cfg.get('max_stop_pct',DEFAULT['max_stop_pct'])); allocation=min(cfg['capital'],cfg['allocation']); base=base_risk_budget(cfg); effective=base*lev; permitted=min(effective,max(0.,risk_available)) if risk_available is not None else effective
    # Continuous hypothetical notional, not a contract-rounded order or available balance.
    reference_notional=allocation*lev; unit_notional=entry*m*fx
    diagnostic={'diagnostic_rr':rr,'gross_rr':abs(target-entry)/abs(entry-stop),'base_risk_budget':base,'leveraged_risk_budget':effective,'effective_risk_budget':permitted,'diagnostic_stop_distance_pct':stop_pct,'stop_distance_pct':stop_pct,'target_distance_pct':target_pct,'max_stop_pct':cap,'reference_margin':allocation,'reference_leverage':lev,'reference_net_loss':risk/unit_notional*reference_notional,'reference_net_reward':reward/unit_notional*reference_notional,'reference_loss_1x':risk/unit_notional*allocation}
    if stop_pct>cap+1e-9:raise RiskRejection(f'Structural stop exceeds maximum distance ({cap:g}%)',diagnostic)
    if reward<=0:raise RiskRejection('Target does not cover estimated costs',diagnostic)
    if rr+1e-9<MIN_NET_RR:raise RiskRejection(f'Net reward below economic floor ({MIN_NET_RR:g}R)',diagnostic)
    if abs(entry-stop)/entry >= .7*(1/lev-x['mm']):raise ValueError('Stop too close to estimated liquidation boundary')
    budget=min(cfg['capital'],cfg['allocation'],available if available is not None else cfg['capital']); q=math.floor(min(permitted/risk,budget/margin,x['limit'])/x['step'])*x['step']
    if q<x['minimum'] or q<1:raise RiskRejection('Minimum contract exceeds risk or margin budget',diagnostic)
    return {**diagnostic,'entry':entry,'stop':stop,'target':target,'target1':min(target,tickround(entry+abs(entry-stop),tick,False)) if s==1 else max(target,tickround(entry-abs(entry-stop),tick,True)),'target2':target,'qty':q,'risk':risk*q,'reward':reward*q,'rr':rr,'margin':margin*q,'leverage':lev,'multiplier':m,'fx':fx,'fee':fee,'slip':slip,'funding':funding,'fee_estimate':(entry+target)*q*m*fx*fee,'slippage_estimate':(entry+target)*q*m*fx*slip,'funding_estimate':entry*q*m*fx*funding}

def setup(product,ticker,i,h,cfg,context=None,available=None,risk_available=None,return_all=False):
    p=i['price']; q=ticker.get('quotes') or {}; bid=num(q.get('best_bid')); ask=num(q.get('best_ask')); live=num(ticker.get('close')); 
    if not bid or not ask or not live or ask<bid:raise ValueError('Missing executable quotes')
    spread=(ask-bid)/((ask+bid)/2)*10000
    if spread>cfg['max_spread_bps']:raise ValueError('Wide spread')
    if i['abnormal'] or h['abnormal'] or i['atr_pct']>4:raise ValueError('Abnormal volatility')
    candidates=strategies(i,h)
    tests=strategy_checks(i,h)
    if not candidates:
        scored={d:score(i,h,d,ticker,context(d) if callable(context) else context) for d in ('LONG','SHORT')}
        closest=max(tests,key=lambda x:(x['passed']/x['total'],scored[x['direction']]['core_score']))
        diagnostic=scored[closest['direction']]
        row={'price':live,'status':'No setup','reason':'No strategy confirmation; indicators evaluated','diagnostic_evidence':diagnostic['evidence'],'diagnostic_core_score':diagnostic['core_score'],'closest_strategy':closest,'strategy_tests':tests}
        return [row] if return_all else row
    drift=abs(live-p)>i['atr']*.6
    result=[]
    for direction,name in candidates:
        s=1 if direction=='LONG' else -1; entry=ask if s==1 else bid; dist=max(i['atr']*1.5,entry-i['support'] if s==1 else i['resistance']-entry); stop=entry-s*dist; ctx=context(direction) if callable(context) else context; sc=score(i,h,direction,ticker,ctx); row={'direction':direction,'strategy':name,'price':live,'regime':regime(h),'strategy_tests':tests,'qualification_path':next((t['qualification_path'] for t in tests if t['direction']==direction and t['strategy']==name),'Strict'),**sc,'status':'Watchlist','reason':'Research score below qualification threshold'}
        try:
            target,source=select_target(product,entry,direction,i,name); row['target_method']=source; risk=size_trade(product,entry,stop,target,direction,cfg,spread,available,risk_available);row.update(risk)
            if drift or abs(entry-p)>i['atr']*.6:row.update(status='Watchlist',reason='Entry outside confirmed price range; wait for a fresh setup')
            elif ctx and ctx.get('news') is False:row.update(status='Watchlist',reason='Relevant news conflicts with direction')
            elif sc['core_score']>=cfg['min_score'] and not cfg['kill']:
                if row['qualification_path']=='Conditional ADX':row.update(status='Pending confirmation',reason='Aligned HTF with weak ADX; extra timeframe confirmation required')
                else:row.update(status='Qualified',reason='Core research rules and estimated risk passed; context coverage shown separately')
            else:row.update(reason='Core research score below qualification threshold')
        except ValueError as e:
            row['reason']=str(e);row['status']='Rejected'
            if isinstance(e,RiskRejection):row.update(e.diagnostics)
        result.append(row)
    ranked=sorted(result,key=lambda r:(r['status']=='Qualified',r['status']=='Pending confirmation',r['status']=='Watchlist',r.get('qualification_path')=='Strict',r['core_score'],r['score']),reverse=True)
    return ranked if return_all else ranked[0]

def trade_status(t,price):
    s=1 if t['direction']=='LONG' else -1
    if s*(price-t['stop'])<=0:return 'STOP-LOSS REACHED'
    if s*(price-t['target'])>=0:return 'TARGET REACHED'
    if s*(price-t['target1'])>=0 and not t.get('partial_done'):return 'PARTIAL EXIT CONSIDERATION'
    if s*(price-t['entry'])>=abs(t['entry']-t['initial_stop'])*.75:return 'MOVE STOP TO BREAKEVEN CONSIDERATION'
    return 'HOLD'


def exit_advice(direction, five, prior_five, fifteen):
    """Closed-candle, two-bar confirmation. Advisory only; not validated for profitability."""
    side=1 if direction=='LONG' else -1
    def opposite(x):
        return side*x['macd_hist']<0 and side*x['roc']<0 and side*(x['price']-x['ema20'])<0
    if any(x['abnormal'] for x in (five,fifteen)):
        return 'CAUTION: VOLATILITY','Abnormal 5m/15m closed candle; review protective orders'
    if opposite(five) and opposite(prior_five):
        if fifteen['trend']==-side or (opposite(fifteen) and fifteen['supertrend_direction']==-side):
            return 'EXIT CONSIDERATION','Two closed 5m momentum reversals plus opposing 15m confirmation'
        return 'MOMENTUM WEAKENING','Two closed 5m candles show adverse momentum and EMA20 position'
    return 'NO TECHNICAL EXIT WARNING','No confirmed adverse two-candle pattern; not a guarantee to hold'


def paper_bar_event(t, bars):
    """Conservative trade-price proxy, not an executable quote/fill record."""
    side=1 if t['direction']=='LONG' else -1
    for b in bars:
        stop=t['stop'];target=t['target']
        hs=b['low']<=stop if side==1 else b['high']>=stop
        ht=b['high']>=target if side==1 else b['low']<=target
        if hs or ht:
            price=(min(stop,b['open']) if side==1 else max(stop,b['open'])) if hs else target
            return price,b['time']+60,'Recovered 1m stop proxy (stop-first)' if hs else 'Recovered 1m target proxy'
    return None
