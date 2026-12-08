import asyncio,time,httpx
from app.engine import *
from app.providers import Providers
from app.scanner import Scanner
from app.store import Store
from test_core import history,product

def live_product(asset='BTC',symbol=None,name=None):
    return {**product(),'symbol':symbol or asset+'USD','underlying_asset':{'symbol':asset,'name':name or asset},'contract_unit_currency':asset,'state':'live','trading_status':'operational','contract_type':'perpetual_futures'}

def test_stock_and_new_crypto_classification():
    api=Providers();sc=Scanner(None,api)
    assert sc.eligible(live_product('NVDAB','NVDABUSD','NVIDIA')).startswith('Excluded')
    assert sc.eligible(live_product('NVDAB','NVDABUSD')).startswith('Excluded')
    assert sc.eligible(live_product('SOLV'))==''
    api.crypto_names={'NEWCOIN':{'newcoinprotocol'}};api.crypto_names_at=time.time()
    assert sc.eligible(live_product('NEWCOIN',name='New Coin Protocol'))==''
    assert 'unverified' in sc.eligible(live_product('NEWCOIN',name='Another Coin'))
    assert sc.eligible(live_product('BTC'))==''

def test_core_score_stable_when_news_missing():
    i=indicators(history());t={'quotes':{'best_bid':1000,'best_ask':1000.1}}
    a=score(i,i,'LONG',t,{'news':True,'macro':True});b=score(i,i,'LONG',t,{});c=score(i,i,'LONG',t,{'news':False,'macro':False})
    assert a['core_score']==b['core_score']==c['core_score'];assert a['score']-b['score']==25;assert a['coverage']-b['coverage']==25

def test_counting_and_real_data_failure(tmp_path,monkeypatch):
    monkeypatch.setenv('SQLITE_PATH',str(tmp_path/'test.db'));monkeypatch.delenv('DATABASE_URL',raising=False)
    import app.engine as eng
    monkeypatch.setattr(eng,'strategies',lambda i,h:[])
    class Fake:
        market_status=None;news=[]
        async def refresh_context(self):pass
        async def products(self):return {p['symbol']:p for p in (live_product(),live_product('ETH'),live_product('SOL'),live_product('NVDAB','NVDABUSD'))}
        async def tickers(self):return {a:{'timestamp':time.time(),'close':1150,'turnover_usd':1000000,'quotes':{'best_bid':1149.9,'best_ask':1150.1}} for a in ('BTCUSD','ETHUSD','SOLUSD','NVDABUSD')}
        async def history(self,s,tf):
            if s=='SOLUSD':raise RuntimeError('History unavailable')
            step=TF[tf];base=int(time.time())//step*step
            return [{**r,'time':base-step*(300-k)} for k,r in enumerate(history())]
        def context(self,*a):return {}
    async def run():
        st=Store();sc=Scanner(st,Fake());await sc.scan();assert sc.stats['state']=='Complete';assert sc.stats['liquid']==3;assert sc.stats['attempted']==3;assert sc.stats['analysed']==2;assert sc.stats['no_setup']==2;assert sc.stats['data_failed']==1;assert sc.stats['excluded']==1;st.close()
    asyncio.run(run())

def test_drift_never_qualified(monkeypatch):
    import app.engine as eng
    monkeypatch.setattr(eng,'strategies',lambda i,h:[('LONG','Trend continuation')])
    i=indicators(history());i.update(price=1000,atr=2,support=1005,resistance=1040,abnormal=False,atr_pct=.2)
    t={'close':1010,'quotes':{'best_bid':1009.9,'best_ask':1010.1}}
    r=setup(product(),t,i,i,{**DEFAULT,'max_stop_pct':5});assert r['status']!='Qualified';assert 'outside confirmed' in r['reason']

def test_bounded_history_gap_repair():
    async def run():
        a=Providers();base=int(time.time())//900*900;rows=[{**r,'time':base-900*(300-k)} for k,r in enumerate(history())];calls=[]
        def handler(req):
            calls.append(req);return httpx.Response(200,json={'success':True,'result':rows if len(calls)>1 else rows[:200]+rows[201:]})
        a.client=httpx.AsyncClient(transport=httpx.MockTransport(handler));r=await a.history('BTCUSD','15m');assert len(calls)==2;assert contiguous(r,900);assert await a.history('BTCUSD','15m')==r;assert len(calls)==2;await a.close()
    asyncio.run(run())
