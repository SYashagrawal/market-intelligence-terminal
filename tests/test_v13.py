import pytest
from app.engine import DEFAULT, size_trade, RiskRejection
from test_core import product

@pytest.mark.parametrize('entry,stop,target',[(0.03174,0.02826,0.04096),(0.11645,0.10982,0.13401)])
def test_reported_wide_stops_rejected(entry,stop,target):
    p={**product(),'tick_size':'0.00001','contract_value':'1'}
    with pytest.raises(RiskRejection,match='Structural stop') as err:
        size_trade(p,entry,stop,target,'LONG',DEFAULT)
    assert err.value.diagnostics['stop_distance_pct']>5
    assert err.value.diagnostics['reference_loss_1x']>50

@pytest.mark.parametrize('side,stop,target',[('LONG',995,1025),('SHORT',1005,975)])
def test_narrow_stop_and_reference_risk(side,stop,target):
    r=size_trade(product(),1000,stop,target,side,DEFAULT)
    assert r['stop_distance_pct']==pytest.approx(.5)
    assert r['target_distance_pct']==pytest.approx(2.5)
    assert r['reference_net_loss']==pytest.approx(r['reference_loss_1x']*r['leverage'])
    assert r['risk']<=DEFAULT['risk']*r['leverage'] and r['margin']<=DEFAULT['allocation']
    assert r['reference_loss_1x']>5

def test_cap_after_tick_rounding():
    with pytest.raises(RiskRejection,match='Structural stop'):
        size_trade(product(),1000.01,995.03,1025,'LONG',{**DEFAULT,'max_stop_pct':.5})
