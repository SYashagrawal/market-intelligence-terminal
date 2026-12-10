import asyncio,time,httpx,pytest
from app.providers import Providers
from app.scanner import Scanner
from app.store import Store
from test_v11 import live_product

@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('DATABASE_URL',raising=False)
    monkeypatch.setenv('SQLITE_PATH',str(tmp_path/'db'))
    monkeypatch.delenv('TWELVE_DATA_API_KEY',raising=False)
    s=Store();yield s;s.close()

def test_priority_and_shared_rate_limit(store,monkeypatch):
    monkeypatch.setenv('COINGECKO_API_KEY','fake-key')
    async def run():
        a=Providers(store);calls=[]
        def handler(r):
            if r.url.host=='api.coingecko.com':
                calls.append(r.url.path);assert r.headers['x-cg-demo-api-key']=='fake-key'
                return httpx.Response(429,headers={'Retry-After':'1800'},json={})
            return httpx.Response(503)
        a.client=httpx.AsyncClient(transport=httpx.MockTransport(handler));await a.refresh_context()
        assert calls==['/api/v3/coins/list'];assert a.cg_blocked-time.monotonic()>1790
        assert a.health['Coin directory']['state']=='Unavailable';assert a.health['CoinGecko']['state']=='Unavailable'
        a.context_at=0;await a.refresh_context();assert len(calls)==1
        assert not a.blocked;await a.close()
    asyncio.run(run())

def test_success_restore_and_existing_classification(store):
    async def run():
        a=Providers(store);calls=[]
        def handler(r):
            if r.url.host!='api.coingecko.com':return httpx.Response(503)
            calls.append(r.url.path)
            return httpx.Response(200,json=[{'id':'newcoin','symbol':'newcoin','name':'New Coin Protocol'}])
        a.client=httpx.AsyncClient(transport=httpx.MockTransport(handler));await a.refresh_context();await a.close()
        assert calls==['/api/v3/coins/list','/api/v3/coins/markets']
        b=Providers(store);sc=Scanner(None,b)
        assert b.health['Coin directory']['state']=='Cached';assert sc.eligible(live_product('NEWCOIN',name='New Coin Protocol'))==''
        assert 'unverified' in sc.eligible(live_product('NEWCOIN',name='Other Name'))
        assert sc.eligible(live_product('NVDAB','NVDABUSD','NVIDIA')).startswith('Excluded')
        assert 'Inactive' in sc.eligible({**live_product('NEWCOIN',name='New Coin Protocol'),'state':'expired'})
    asyncio.run(run())

@pytest.mark.parametrize('age,allowed',[(36,True),(49,False)])
def test_cache_age_keeps_existing_limit(store,age,allowed):
    store.save_coin_directory({'at':time.time()-3600*age,'names':{'NEWCOIN':['newcoinprotocol']}})
    a=Providers(store);sc=Scanner(None,a)
    assert (sc.eligible(live_product('NEWCOIN',name='New Coin Protocol'))=='')==allowed

def test_failed_refresh_keeps_original_timestamp(store):
    at=time.time()-36*3600;store.save_coin_directory({'at':at,'names':{'NEWCOIN':['newcoinprotocol']}})
    async def run():
        a=Providers(store)
        def handler(r):return httpx.Response(200,json=[]) if r.url.host=='api.coingecko.com' else httpx.Response(503)
        a.client=httpx.AsyncClient(transport=httpx.MockTransport(handler));await a.refresh_context();await a.close()
        assert a.crypto_names_at==at;assert a.health['Coin directory']['state']=='Cached';assert a.crypto_names['NEWCOIN']=={'newcoinprotocol'}
        assert store.load_coin_directory()['at']==at
    asyncio.run(run())

def test_bad_cache_fails_closed(store):
    store.save_coin_directory({'at':time.time(),'names':{'NEWCOIN':'notalist'}})
    a=Providers(store);assert not a.crypto_names
    assert 'unverified' in Scanner(None,a).eligible(live_product('NEWCOIN',name='New Coin Protocol'))
