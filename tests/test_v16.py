import asyncio,time
import pytest
from app.engine import DEFAULT,TF,indicators,strategies,strategy_checks,setup,extra_confirmation
from app.scanner import Scanner
from app.store import Store
from app.backtest import run_backtest
from test_core import product,history
from test_v11 import live_product


def fixture(side=1,adx=18):
    i=indicators(history())
    i.update(price=1000.,atr=4.,atr_pct=.4,ema20=1000.,support=994. if side==1 else 988.,resistance=1012. if side==1 else 1006.,
             trend=side,adx=26.,supertrend_direction=side,macd_hist=side,roc=side*.01,
             bull_candle=side==1,bear_candle=side==-1,higher_structure=side==1,lower_structure=side==-1,
             relative_volume=1.4,rsi=60 if side==1 else 40,vwap24=1000-side*2,abnormal=False,
             sweep_up=False,sweep_down=False,break_up=False,break_down=False,retest_up=False,retest_down=False,prior_compression=False,compression=False)
    h={**i,'adx':adx,'plus_di':25 if side==1 else 10,'minus_di':10 if side==1 else 25}
    return i,h


def check(i,h,d='LONG',name='Trend continuation'):
    return next(t for t in strategy_checks(i,h) if t['direction']==d and t['strategy']==name)

@pytest.mark.parametrize('side',[1,-1])
@pytest.mark.parametrize('adx,path',[(14.99,'Blocked'),(15,'Conditional ADX'),(19.99,'Conditional ADX'),(20,'Strict')])
def test_adx_boundary(side,adx,path):
    i,h=fixture(side,adx);d='LONG' if side==1 else 'SHORT';t=check(i,h,d)
    assert t['qualification_path']==path
    assert ((d,'Trend continuation') in strategies(i,h))==(path!='Blocked')
    assert ((d,'Trend continuation') in strategies(i,h,False))==(path=='Strict')

@pytest.mark.parametrize('change',[{'trend':0},{'trend':-1},{'plus_di':5},{'adx':10}])
def test_no_waiver_for_direction_or_very_weak_adx(change):
    i,h=fixture();h.update(change);assert check(i,h)['qualification_path']=='Blocked'

@pytest.mark.parametrize('change',[{'macd_hist':-1},{'bull_candle':False},{'ema20':980}])
def test_no_waiver_for_entry_trigger(change):
    i,h=fixture();i.update(change);assert check(i,h)['qualification_path']=='Blocked'


def test_no_waiver_for_volume_retest_or_breakout():
    i,h=fixture();i['relative_volume']=.5
    assert check(i,h,name='Momentum expansion')['qualification_path']=='Blocked'
    assert check(i,h,name='Breakout & retest')['qualification_path']=='Blocked'
    assert check(i,h,name='Compression breakout')['qualification_path']=='Blocked'

@pytest.mark.parametrize('side',[1,-1])
def test_provisional_requires_score_risk_and_fresh_entry(side):
    i,h=fixture(side);t={'close':1000,'quotes':{'best_bid':1000,'best_ask':1000}}
    r=setup(product(),t,i,h,DEFAULT);assert r['status']=='Pending confirmation' and r['stop_distance_pct']<=1 and r['core_score']>=80
    i['support']=980;i['resistance']=1020
    r=setup(product(),t,i,h,DEFAULT);assert r['status']=='Rejected' and 'Structural stop' in r['reason']


def test_extra_confirmation():
    i,h=fixture();assert not extra_confirmation(i,'LONG','5m','Conditional ADX')
    assert extra_confirmation({**i,'macd_hist':-1},'LONG','5m','Conditional ADX')
    assert extra_confirmation({**i,'trend':-1},'LONG','4h','Conditional ADX')
    assert not extra_confirmation({**i,'macd_hist':-1},'LONG','5m','Strict')

@pytest.mark.parametrize('scenario,expected',[('pass','Qualified'),('opposite','Watchlist'),('momentum','Watchlist'),('missing','Watchlist'),('kill','Rejected')])
def test_scanner_conditional_end_to_end(tmp_path,monkeypatch,scenario,expected):
    import app.scanner as mod
    monkeypatch.setenv('SQLITE_PATH',str(tmp_path/'v16.db'));monkeypatch.delenv('DATABASE_URL',raising=False);monkeypatch.setenv('TELEGRAM_ENABLED','false')
    i,h=fixture();
    def fake_indicators(rows):
        step=rows[1]['time']-rows[0]['time']
        if step==3600:return h.copy()
        if step==14400 and scenario=='opposite':return {**i,'trend':-1}
        if step==300 and scenario=='momentum':return {**i,'macd_hist':-1}
        return i.copy()
    monkeypatch.setattr(mod,'indicators',fake_indicators)
    class Fake:
        market_status=None;news=[]
        async def refresh_context(self):pass
        async def products(self):return {'BTCUSD':live_product()}
        async def tickers(self):return {'BTCUSD':{'timestamp':time.time(),'close':1000,'turnover_usd':1000000,'quotes':{'best_bid':1000,'best_ask':1000}}}
        async def history(self,s,tf):
            if tf=='5m' and scenario=='missing':raise RuntimeError('unavailable')
            step=TF[tf];base=int(time.time())//step*step
            return [{**r,'time':base-step*(300-k)} for k,r in enumerate(history())]
        def context(self,*a):return {}
    async def run():
        st=Store();st.data['settings']['kill']=scenario=='kill';sc=Scanner(st,Fake());await sc.scan();assert sc.stats['state']=='Complete';row=sc.rows[0];assert row['status']==expected,(row['status'],row['reason']);assert len(st.data['signals'])==int(expected=='Qualified');st.close()
    asyncio.run(run())


def test_historical_replay_modes_and_missing_inputs():
    base=200000*14400;rows=[{**r,'time':base+k*900} for k,r in enumerate(history(260))]
    extra={tf:[{**r,'time':base-350*TF[tf]+k*TF[tf]} for k,r in enumerate(history(350+int(260*900/TF[tf])+2))] for tf in ('1h','4h','5m')}
    for conditional in (False,True):
        a=run_backtest(rows,product(),DEFAULT,extra_rows=extra,allow_conditional=conditional);assert a==run_backtest(rows,product(),DEFAULT,extra_rows=extra,allow_conditional=conditional)
        assert a['qualification_mode']==('Strict + conditional' if conditional else 'Strict only');assert 'closed-candle alignment' in a['coverage']
    assert run_backtest(rows,product(),DEFAULT)['qualification_mode']=='Strict only'
    with pytest.raises(ValueError):run_backtest(rows,product(),DEFAULT,extra_rows={})
