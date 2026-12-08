import math,time,os,pytest
from app.engine import *
from app.backtest import run_backtest
from app.store import Store
from app.main import make_hash,verify

def product():return {'symbol':'BTCUSD','underlying_asset':{'symbol':'BTC'},'quoting_asset':{'symbol':'USD'},'contract_unit_currency':'BTC','notional_type':'vanilla','is_quanto':False,'contract_value':'0.001','tick_size':'0.5','taker_commission_rate':'0.0005','initial_margin':'0.5','maintenance_margin':'0.25','position_size_limit':10000}
def history(n=300,step=900):
    return [{'time':i*step,'open':1000+i*.5,'close':1000+i*.5+.2,'high':1001+i*.5,'low':999+i*.5,'volume':100+i%10} for i in range(n)]
def test_candles_closed_dedup():
    x=history(10);assert len(candles(x+[x[-1]],900,9000))==10;assert len(candles(x,900,8999))==9
    assert not contiguous(x[:4]+x[5:],900,9)
def test_indicators():
    x=indicators(history());assert x['trend']==1;assert x['ema20']>x['ema50'];assert x['atr']>0;assert 0<=x['rsi']<=100
@pytest.mark.parametrize('side,stop,target',[('LONG',990,1040),('SHORT',1010,960)])
def test_risk_rounding(side,stop,target):
    x=size_trade(product(),1000,stop,target,side,{**DEFAULT,'max_stop_pct':5});assert x['risk']<=10*x['leverage'];assert x['margin']<=1000;assert x['qty']==math.floor(x['qty']);assert x['rr']>=2;assert x['fee_estimate']>0

def test_unaffordable():
    with pytest.raises(ValueError):size_trade(product(),100000,99000,103000,'LONG',DEFAULT)
def test_missing_spec():
    p=product();p.pop('contract_value');
    with pytest.raises(ValueError):spec(p)
def test_cost():
    g,n,c=pnl(100,110,2,'LONG',1,85,.001,0,0);assert g==1700;assert n==pytest.approx(g-c)
def test_score_no_inflation():
    i=indicators(history());x=score(i,i,'LONG',{});assert x['coverage']<100;assert x['score']<=75;assert x['probability']=='Not validated'
def test_backtest_reproducible():
    r=history(260);a=run_backtest(r,product(),DEFAULT);b=run_backtest(r,product(),DEFAULT);assert a==b;assert 'Technical-only' in a['coverage']
def test_backtest_gaps():
    r=history(260);r.pop(240)
    with pytest.raises(ValueError):run_backtest(r,product(),DEFAULT)
def test_store(tmp_path,monkeypatch):
    monkeypatch.setenv('SQLITE_PATH',str(tmp_path/'db'));monkeypatch.delenv('DATABASE_URL',raising=False);s=Store();s.data['settings']['risk']=4;s.save();s.close();s=Store();assert s.data['settings']['risk']==4;s.close()
def test_password():
    h=make_hash('a strong secret');assert verify('a strong secret',h);assert not verify('wrong',h)
def test_status():
    t={'direction':'LONG','entry':100,'stop':90,'initial_stop':90,'target':130,'target1':110};assert trade_status(t,89)=='STOP-LOSS REACHED';assert trade_status(t,130)=='TARGET REACHED';assert trade_status(t,111)=='PARTIAL EXIT CONSIDERATION'
