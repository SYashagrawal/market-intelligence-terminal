import asyncio,time,httpx,pytest
from app.providers import Providers
from app.scanner import Scanner
from app.store import Store
from test_core import product,history

def test_http_pagination_and_candle_cache():
    async def run():
        a=Providers();calls=[];now=int(time.time());base=now//900*900
        def handler(r):
            calls.append(str(r.url));q=r.url.params
            if r.url.path.endswith('/products'):
                return httpx.Response(200,json={'success':True,'result':[{'symbol':'ETHUSD' if q.get('after') else 'BTCUSD'}],'meta':{'after':None if q.get('after') else 'next'}})
            if r.url.path.endswith('/history/candles'):
                return httpx.Response(200,json={'success':True,'result':[{**x,'time':base-900*(300-i)} for i,x in enumerate(history())]})
            return httpx.Response(429,headers={'X-RATE-LIMIT-RESET':'3000'},json={})
        a.client=httpx.AsyncClient(transport=httpx.MockTransport(handler));assert len(await a.products())==2
        c=await a.history('BTCUSD','15m');assert len(c)==300;before=len(calls);assert await a.history('BTCUSD','15m')==c;assert len(calls)==before
        with pytest.raises(RuntimeError):await a.tickers()
        assert a.blocked>time.monotonic();await a.close()
    asyncio.run(run())

def test_scanner_rejections_and_monitor(tmp_path,monkeypatch):
    monkeypatch.setenv('SQLITE_PATH',str(tmp_path/'db'));monkeypatch.delenv('DATABASE_URL',raising=False);monkeypatch.setenv('TELEGRAM_ENABLED','false')
    class Fake:
        crypto_at=0;crypto_symbols=set();market_status=None;news=[];health={}
        async def refresh_context(self):pass
        async def products(self):return {'BTCUSD':{**product(),'state':'live','trading_status':'operational','contract_type':'perpetual_futures'},'OPT':{**product(),'contract_type':'call_options'}}
        async def tickers(self):return {'BTCUSD':{'symbol':'BTCUSD','timestamp':time.time(),'close':1000,'turnover_usd':1,'quotes':{'best_bid':999.9,'best_ask':1000.1}}}
    async def run():
        st=Store();sc=Scanner(st,Fake());await sc.scan();assert sc.stats['state']=='Complete';assert sc.stats['discovered']==2;assert sc.stats['eligible']==1;assert sc.stats['rejected']==1;assert sc.stats['excluded']==1
        st.data['trades'].append({'id':'test','symbol':'BTCUSD','mode':'paper','state':'Open','direction':'LONG','entry':1020,'stop':1010,'initial_stop':1010,'target':1050,'target1':1030,'qty':1,'remaining':1,'multiplier':.001,'fx':85,'fee':.00059,'slip':.0005,'funding':.0005,'realized':0,'margin':30,'risk':2});await sc.monitor();assert st.data['trades'][0]['state']=='Closed';assert st.data['trades'][0]['realized']<0;st.close()
    asyncio.run(run())
