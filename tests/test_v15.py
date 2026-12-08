import pytest, time, json, sqlite3
from app.engine import DEFAULT, size_trade, select_target, RiskRejection, setup, indicators
from app.store import Store
from app.scanner import Scanner
from test_core import product, history

@pytest.mark.parametrize('side,sgn',[('LONG',1),('SHORT',-1)])
@pytest.mark.parametrize('lev',[1,2,3])
@pytest.mark.parametrize('gross_rr',[1,1.5,2,3])
def test_leverage_and_variable_rr(side,sgn,lev,gross_rr):
    cfg={**DEFAULT,'leverage':lev}
    if gross_rr==1:
        with pytest.raises(RiskRejection,match='economic floor'):
            size_trade(product(),1000,1000-sgn*10,1000+sgn*10*gross_rr,side,cfg)
        return
    r=size_trade(product(),1000,1000-sgn*10,1000+sgn*10*gross_rr,side,cfg)
    assert r['gross_rr']==pytest.approx(gross_rr)
    assert r['leveraged_risk_budget']==10*lev
    assert r['effective_risk_budget']==10*lev
    assert 0<r['risk']<=10*lev and r['margin']<=1000
    assert r['qty']*r['multiplier']*r['fx']*abs(r['entry']-r['stop']) <=10*lev
    assert 0<r['rr']<gross_rr

@pytest.mark.parametrize('side,stop,target',[('LONG',989.5,1020),('SHORT',1010.5,980)])
def test_cap_cannot_be_bypassed(side,stop,target):
    with pytest.raises(RiskRejection,match='Structural stop'):
        size_trade(product(),1000,stop,target,side,{**DEFAULT,'max_stop_pct':20})

def test_remaining_absolute_cap_not_scaled():
    r=size_trade(product(),1000,990,1015,'LONG',DEFAULT,risk_available=7)
    assert r['effective_risk_budget']==7 and r['risk']<=7

def test_costs_must_be_covered():
    with pytest.raises(RiskRejection,match='estimated costs'):
        size_trade(product(),1000,990,1000.5,'LONG',DEFAULT)

def test_contract_leverage_cap():
    r=size_trade({**product(),'initial_margin':'50'},1000,990,1020,'LONG',DEFAULT)
    assert r['leverage']==2 and r['leveraged_risk_budget']==20

def test_structure_targets_and_projection():
    p=product();i={'resistance':1010.,'support':970.,'atr':4.}
    assert select_target(p,1000,'LONG',i,'Trend continuation')[0]==1009.5
    assert select_target(p,1000,'SHORT',i,'Trend continuation')[0]==970.5
    assert select_target(p,1011,'LONG',i,'Momentum expansion')[0]==1019

def test_qualified_below_two_rr(monkeypatch):
    import app.engine as eng
    monkeypatch.setattr(eng,'strategies',lambda i,h:[('LONG','Trend continuation')])
    i=indicators(history());i.update(price=1000,atr=4,support=994,resistance=1012,abnormal=False,atr_pct=.4)
    monkeypatch.setattr(eng,'score',lambda *a,**kw:{'score':80,'core_score':90,'coverage':90,'evidence':[]})
    r=setup(product(),{'close':1000,'quotes':{'best_bid':999.9,'best_ask':1000}},i,i,DEFAULT)
    assert r['status']=='Qualified' and 0<r['rr']<2

def test_old_settings_migrate_without_changing_open_trade(tmp_path,monkeypatch):
    monkeypatch.setenv('SQLITE_PATH',str(tmp_path/'db'));monkeypatch.delenv('DATABASE_URL',raising=False)
    s=Store();s.data['risk_policy_version']=14;s.data['settings'].update(max_stop_pct=.5,portfolio_risk=20,auto=True);s.data['signals']=[{'status':'Qualified'}];s.data['trades']=[{'stop':90,'state':'Open'}];s.save();s.close()
    s=Store();assert s.data['settings']['max_stop_pct']==1;assert s.data['settings']['portfolio_risk']==30;assert s.data['settings']['auto'];assert s.data['trades'][0]['stop']==90;assert s.data['signals'][0]['status']=='Invalidated';s.close()

def test_portfolio_and_daily_remaining(tmp_path,monkeypatch):
    monkeypatch.setenv('SQLITE_PATH',str(tmp_path/'db'));monkeypatch.delenv('DATABASE_URL',raising=False)
    s=Store();sc=Scanner(s,None);assert sc.limits()[1]==30
    s.data['trades']=[{'mode':'real','state':'Open','risk':12,'qty':1,'remaining':1,'margin':400,'exits':[]},{'mode':'real','state':'Closed','realized':-5,'exits':[{'net':-5,'at':time.time()}]}]
    assert sc.limits()[1]==13;s.close()
