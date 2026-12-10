import pytest
from app.engine import DEFAULT
from app.timing import reclaim_setup, research_setup, RESTART_NAME
from test_core import product
from test_v16 import fixture
from test_v20 import make_series

@pytest.mark.parametrize('side',[1,-1])
@pytest.mark.parametrize('fault',[None,'opposite','abnormal','no_reclaim','broken_pivot','wide_pivot','volume','adverse_3m','news','bad_reward','stale','kill'])
def test_reclaim_paper_model(monkeypatch,side,fault):
    import app.timing as t
    now=200000*14400+30;series=make_series(now);i,h=fixture(side,25)
    five={**i,'ema9':1000-side*.5,'ema20':1000-side,'atr':3.,'macd_prev':side*2,'relative_volume':1.4,'support':985.,'resistance':1015.}
    one={**i,'ema9':1000-side*.2,'atr':1.,'macd_prev':side*2,'relative_volume':1.4}
    three={'price':1000.,'ema9':1000-side*.5,'delta':0}
    # Mirror synthetic closed bars about 1000 to test both directions.
    def set_bar(r,o,c,lo,hi):
        r.update(open=1000+side*o,close=1000+side*c,low=min(1000+side*lo,1000+side*hi),high=max(1000+side*lo,1000+side*hi))
    for r in series['1m']:set_bar(r,-.1,-.1,-.3,.1)
    m=series['1m'];set_bar(m[-5],-.2,-.5,-2.5,.1);set_bar(m[-4],-.5,-.3,-.8,.1);set_bar(m[-2],-.2,-.6,-.6,-.1);set_bar(m[-1],-.6,0,-.7,.2)
    if fault=='opposite':h.update(trend=-side,adx=30)
    if fault=='abnormal':five['abnormal']=True
    if fault=='no_reclaim':set_bar(m[-1],-.6,-.4,-.7,.2)
    if fault=='broken_pivot':set_bar(m[-1],-.6,0,-3,.2)
    if fault=='wide_pivot':set_bar(m[-5],-.2,-.5,-20,.1)
    if fault=='volume':one['relative_volume']=.5
    if fault=='adverse_3m':three.update(price=1000-side,ema9=1000.,delta=-side)
    if fault=='bad_reward':five['resistance' if side==1 else 'support']=1000+side*1.5
    if fault=='stale':series['5m']=series['5m'][:-1]
    monkeypatch.setattr(t,'short_context',lambda *args:(one,three))
    ticker={'close':1000,'quotes':{'best_bid':1000,'best_ask':1000}}
    cfg={**DEFAULT,'kill':fault=='kill'}
    args=(product(),ticker,series,cfg,lambda d:{'news':False} if fault=='news' else {},now,1000,30)
    if fault:
        with pytest.raises(ValueError):reclaim_setup(*args,prepared=(five,i,h,h))
    else:
        r=reclaim_setup(*args,prepared=(five,i,h,h));assert r['paper_only'] and r['strategy']==RESTART_NAME and r['direction']==('LONG' if side==1 else 'SHORT')
        assert r['stop_distance_pct']<=1 and r['rr']>=.75 and r['risk']<=30 and r['core_score']>=80
        assert side*(1000-r['stop'])>2.5
        def failed(*args,**kwargs):raise ValueError('original trigger pending')
        monkeypatch.setattr(t,'fast_setup',failed)
        assert research_setup(*args,prepared=(five,i,h,h))['strategy']==RESTART_NAME
