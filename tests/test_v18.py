import asyncio, time, math, pytest
from app.engine import DEFAULT, MIN_NET_RR, size_trade, RiskRejection, exit_advice, paper_bar_event
from app.scanner import Scanner
from app.entry import watch_candidate
from test_core import product

@pytest.mark.parametrize('side,s',[('LONG',1),('SHORT',-1)])
def test_economic_guard(side,s):
    for target in (1000+s*3,1000+s*10):
        with pytest.raises(RiskRejection):size_trade(product(),1000,1000-s*10,target,side,DEFAULT)
    r=size_trade(product(),1000,1000-s*10,1000+s*15,side,DEFAULT)
    assert MIN_NET_RR<=r['rr']<2 and r['stop_distance_pct']<=1 and r['risk']<=30
    p={**product(),'taker_commission_rate':'0'}
    r=size_trade(p,1000,1000-s*10,1000+s*10,side,{**DEFAULT,'slippage_bps':0,'funding_reserve_bps':0})
    assert r['rr']==pytest.approx(1)

@pytest.mark.parametrize('side,s',[('LONG',1),('SHORT',-1)])
def test_exit_advice(side,s):
    a={'macd_hist':-s,'roc':-.01*s,'price':100-s,'ema20':100,'abnormal':False,'trend':-s,'supertrend_direction':-s}
    good={**a,'macd_hist':s,'roc':.01*s,'price':100+s,'trend':s,'supertrend_direction':s}
    assert exit_advice(side,a,a,a)[0]=='EXIT CONSIDERATION'
    assert exit_advice(side,a,a,good)[0]=='MOMENTUM WEAKENING'
    assert exit_advice(side,a,good,a)[0]=='NO TECHNICAL EXIT WARNING'
    assert exit_advice(side,{**a,'abnormal':True},a,a)[0]=='CAUTION: VOLATILITY'

@pytest.mark.parametrize('side,stop,target,open_,expected',[('LONG',99,102,98,98),('SHORT',101,98,103,103)])
def test_paper_stop_first(side,stop,target,open_,expected):
    bar={'time':120,'open':open_,'low':97,'high':104}
    price,at,reason=paper_bar_event({'direction':side,'stop':stop,'target':target},[bar]);assert price==expected and at==180 and 'stop-first' in reason

def test_recovery_missing_bars_pauses():
    class Dummy:
        data={'settings':DEFAULT}
    class API:
        async def history(self,*args):return []
    t={'state':'Open','symbol':'BTCUSD','mode':'paper','direction':'LONG','paper_cursor':120,'stop':99,'target':102,'remaining':1}
    sc=Scanner(Dummy(),API())
    assert not asyncio.run(sc.recover_paper(t,240));assert t['paper_cursor']==120 and t['paper_review_required'] and t['monitor_gap']

def test_recovery_clean_bars_advances():
    class Dummy:
        data={'settings':DEFAULT}
    class API:
        async def history(self,*args):return [{'time':120,'open':100,'low':99.5,'high':100.5}]
    t={'state':'Open','symbol':'BTCUSD','mode':'paper','direction':'LONG','paper_cursor':120,'stop':99,'target':102,'remaining':1}
    sc=Scanner(Dummy(),API());assert asyncio.run(sc.recover_paper(t,180));assert t['paper_cursor']==180

def test_alternative_fallback(monkeypatch):
    import app.scanner as mod
    class Dummy:
        data={'settings':DEFAULT}
    class API:
        def context(self,*a):return {}
    sc=Scanner(Dummy(),API());monkeypatch.setattr(sc,'block_reason',lambda *a:'');monkeypatch.setattr(sc,'fresh',lambda *a:True)
    monkeypatch.setattr(mod,'setup',lambda *a,**kw:[{'strategy':'A','direction':'LONG','status':'Qualified'},{'strategy':'B','direction':'LONG','status':'Qualified'}])
    async def confirm(row,*args):return {**row,'status':'Watchlist' if row['strategy']=='A' else 'Qualified','reason':'Test'}
    monkeypatch.setattr(sc,'confirm_entry',confirm)
    r=asyncio.run(sc.evaluate_candidates('BTCUSD',{}, {},[{'time':0}],{'trend':1,'atr':1},{'trend':1},DEFAULT,1000,30,'BTC'))
    assert r['strategy']=='B' and r['status']=='Qualified' and len(r['alternatives_checked'])==2

def test_economic_recheck_and_invalid_exit():
    assert watch_candidate({'analysis_state':'Analysed','status':'Rejected','core_score':90,'reason':'Net reward below economic floor (0.75R)'})
    sc=Scanner(None,None)
    with pytest.raises(ValueError):sc.exit({'remaining':1},float('inf'),1)
    with pytest.raises(ValueError):sc.exit({'remaining':1},100,float('nan'))

def test_current_quote_rechecks_reward():
    class Dummy:
        data={'settings':DEFAULT}
    sc=Scanner(Dummy(),None)
    r={**size_trade(product(),1000,994,1009.5,'LONG',DEFAULT),'direction':'LONG','entry_atr':10}
    q=lambda px:{'timestamp':time.time(),'quotes':{'best_bid':px,'best_ask':px}}
    assert not sc.signal_quote_reason(r,q(1000))
    assert 'economic floor' in sc.signal_quote_reason(r,q(1003))
