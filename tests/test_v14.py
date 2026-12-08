import pytest
from app.engine import DEFAULT, net_rr_target, size_trade, RiskRejection
from test_core import product

@pytest.mark.parametrize('side,stop',[('LONG',990),('SHORT',1010),('LONG',993),('SHORT',1007)])
def test_cost_aware_target(side,stop):
    p=product(); e=1000; cfg=dict(DEFAULT); t=net_rr_target(p,e,stop,side,cfg,spread_bps=10)
    r=size_trade(p,e,stop,t,side,cfg,spread_bps=10)
    assert r['rr']>=2-1e-9
    assert r['stop_distance_pct']<=1
    assert r['risk']<=10*r['leverage']
    assert r['target_distance_pct']>2*r['stop_distance_pct']
    closer=t-(.5 if side=='LONG' else -.5)
    assert size_trade(p,e,stop,closer,side,cfg,spread_bps=10)['rr']>0

@pytest.mark.parametrize('side,stop',[('LONG',989.5),('SHORT',1010.5)])
def test_one_percent_hard_cap(side,stop):
    p=product();t=net_rr_target(p,1000,stop,side,DEFAULT)
    with pytest.raises(RiskRejection,match='Structural stop'):
        size_trade(p,1000,stop,t,side,DEFAULT)

def test_new_default():
    assert DEFAULT['max_stop_pct']==1 and DEFAULT['rr']==2
