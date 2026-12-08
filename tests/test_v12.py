import pytest
from app.engine import *
from test_core import product,history

def test_flexible_rr_exposes_ratio():
    r=size_trade(product(),1000,990,1015,'LONG',DEFAULT)
    assert 0<r['rr']<2 and r['gross_rr']==pytest.approx(1.5)
    assert r['effective_risk_budget']==30

def test_no_setup_exposes_closest_without_entry(monkeypatch):
    import app.engine as eng
    monkeypatch.setattr(eng,'strategies',lambda i,h:[])
    i=indicators(history());p=i['price'];r=setup(product(),{'close':p,'quotes':{'best_bid':p-.01,'best_ask':p+.01}},i,i,DEFAULT)
    assert r['status']=='No setup'
    assert r['closest_strategy']['total']>0 and 0<=r['diagnostic_core_score']<=100
    assert 'entry' not in r and 'qty' not in r
