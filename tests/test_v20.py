import asyncio, time, math
import pytest
from app.engine import DEFAULT, TF, size_trade
from app.timing import aggregate_three, short_context, exhaustion_reason, fast_setup, FAST_NAME
from app.scanner import Scanner
from app.store import Store
from app.entry_replay import replay_entry
from test_core import product, history
from test_v11 import live_product
from test_v16 import fixture


def test_3m_alignment_and_no_partial_or_gap():
    rows=history(12,60)
    out=aggregate_three(rows,11*60+1)
    assert [r['time'] for r in out]==[0,180,360]
    assert out[0]['volume']==sum(r['volume'] for r in rows[:3])
    assert out[0]['close']==rows[2]['close']
    assert [r['time'] for r in aggregate_three(rows[:4]+rows[5:],720)]==[0,360,540]
    with pytest.raises(ValueError):short_context(history(210,60),211*60)


@pytest.mark.parametrize('side',[1,-1])
def test_adverse_momentum_veto_needs_multiple_confirmations(side):
    d='LONG' if side==1 else 'SHORT'
    five={'abnormal':False,'macd_hist':side,'macd_prev':side*2,'roc':-side*.001,'price':100-side,'ema9':100}
    one={'abnormal':False,'macd_hist':-side,'price':100-side,'ema9':100}
    three={'price':100-side,'ema9':100,'delta':-side}
    m=[{'close':100+side},{'close':100},{'close':100-side}]
    assert 'adverse' in exhaustion_reason(d,five,one,three,m)
    # A single weak 1m candle does not veto an otherwise aligned 3m move.
    assert not exhaustion_reason(d,five,one,{'price':100+side,'ema9':100,'delta':side},m)
    assert 'volatility' in exhaustion_reason(d,{**five,'abnormal':True},one,three,m)


def make_series(now):
    out={}
    for tf in ('1m','5m','15m','1h','4h'):
        step=TF[tf];end=int(now)//step*step
        out[tf]=[{**r,'time':end-(300-k)*step} for k,r in enumerate(history(300,step))]
    return out


@pytest.mark.parametrize('side',[1,-1])
@pytest.mark.parametrize('fault',[None,'opposing','volume','no_trigger','wide_stop','newest_swing','drift','news','stale','kill','weak_score'])
def test_fast_route_safety(monkeypatch,side,fault):
    import app.timing as timing
    now=200000*14400+30;series=make_series(now);i,h=fixture(side,25)
    five={**i,'ema9':1000-side*.5,'ema20':1000-side,'atr':3.,'macd_prev':side*.5,'relative_volume':1.4,'support':985.,'resistance':1015.}
    one={**i,'ema9':1000-side*.2,'atr':1.,'macd_prev':side*.5,'relative_volume':1.4}
    three={'price':1000.,'ema9':1000-side*.5,'delta':side}
    # Opposing barrier far enough to cover transaction costs; protective recent swing is small.
    for r in series['5m'][-5:]:r.update(low=997.,high=1003.)
    for r in series['1m'][-4:-1]:r.update(low=1000.5 if side==-1 else 998.,high=999.5 if side==1 else 1002.)
    if fault=='opposing':h.update(trend=-side,adx=30)
    if fault=='volume':one['relative_volume']=.5
    if fault=='no_trigger':one['macd_prev']=side*2
    if fault=='wide_stop':series['5m'][-3].update(low=980.,high=1020.)
    if fault=='newest_swing':series['5m'][-1].update(low=980.,high=1020.)
    if fault=='stale':series['5m']=series['5m'][:-1]
    if fault=='weak_score':i['trend']=0;h['trend']=0;five['relative_volume']=.9;one['relative_volume']=.9;five['macd_prev']=side*2
    def fake(rows):return {300:five,900:i,3600:h,14400:h}[rows[1]['time']-rows[0]['time']]
    monkeypatch.setattr(timing,'indicators',fake);monkeypatch.setattr(timing,'short_context',lambda *args:(one,three))
    px=1002. if fault=='drift' else 1000.
    ticker={'close':px,'quotes':{'best_bid':px,'best_ask':px}}
    cfg={**DEFAULT,'kill':fault=='kill'}
    def run():return fast_setup(product(),ticker,series,cfg,lambda d:{'news':False} if fault=='news' else {},now,1000,30)
    if fault:
        with pytest.raises(ValueError):run()
    else:
        r=run();assert r['paper_only'] and r['status']=='Paper candidate' and r['direction']==('LONG' if side==1 else 'SHORT')
        assert r['stop_distance_pct']<=1 and r['rr']>=.75 and r['risk']<=30 and r['core_score']>=80
        assert r['stop']<997 if side==1 else r['stop']>1003


def test_paper_sampler_is_opt_in_and_never_real(tmp_path,monkeypatch):
    monkeypatch.setenv('SQLITE_PATH',str(tmp_path/'db'));monkeypatch.delenv('DATABASE_URL',raising=False)
    st=Store();st.data['settings']['auto']=True
    class API:market_status=None;news=[];crypto_names={};crypto_names_at=0
    sc=Scanner(st,API());sc.products={'BTCUSD':live_product()};sc.stats['state']='Complete'
    q={'timestamp':time.time(),'close':1000,'turnover_usd':1000000,'quotes':{'best_bid':1000,'best_ask':1000}};sc.tickers={'BTCUSD':q}
    r={**size_trade(product(),1000,994,1015,'LONG',sc.cfg), 'symbol':'BTCUSD','id':'experimental-only','direction':'LONG','strategy':FAST_NAME,'entry_path':'Independent','entry_atr':2,'status':'Paper candidate','paper_only':True,'expires':time.time()+59}
    sc.fast_rows={'BTCUSD':r}
    with pytest.raises(ValueError):sc.record_fast_paper(r,q,dict(sc.cfg),automatic=True)
    st.data['settings']['research_auto_paper']=True
    with pytest.raises(ValueError):sc.record_fast_paper(r,{**q,'timestamp':time.time()-40},dict(sc.cfg),automatic=True)
    t=sc.record_fast_paper(r,q,dict(sc.cfg),automatic=True)
    assert t['mode']=='paper' and t['paper_only'] and t['automatic_paper'] and len(st.data['signals'])==0
    with pytest.raises(ValueError):sc.record_fast_paper(r,q,dict(sc.cfg),automatic=True)
    assert len(st.data['trades'])==1
    st.close()


def test_replay_new_policies_no_future_bars():
    base=200000*14400;rows=[{**r,'time':base+k*60} for k,r in enumerate(history(260,60))]
    extra={tf:[{**r,'time':base-350*TF[tf]+k*TF[tf]} for k,r in enumerate(history(350+int(260*60/TF[tf])+2,TF[tf]))] for tf in ('15m','1h','4h','5m')}
    for policy in ('fast','timing'):
        r=replay_entry(rows,extra,product(),DEFAULT,True,policy=policy)
        assert r==replay_entry(rows,extra,product(),DEFAULT,True,policy=policy)
        assert 'V1.9' in r['qualification_mode'] and 'next-minute execution' in r['coverage']
        assert all(t['at']>=rows[210]['time'] for t in r['trades'])

def test_research_api_rejects_real_and_invalid_ids(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main
    monkeypatch.setenv('SQLITE_PATH',str(tmp_path/'http.db'));monkeypatch.delenv('DATABASE_URL',raising=False)
    monkeypatch.setenv('LOCAL_DEV','true');monkeypatch.setenv('DELTA_WEBSOCKET','false')
    monkeypatch.setattr(main,'appsecret','x'*40);monkeypatch.setattr(main,'password','a-strong-password');monkeypatch.setattr(main,'passwordhash','')
    main.sessions.clear();main.attempts.clear()
    with TestClient(main.app) as client:
        assert client.post('/api/research/x/paper').status_code==401
        auth=client.post('/api/login',json={'username':main.username,'password':'a-strong-password'});assert auth.status_code==200
        headers={'X-CSRF-Token':auth.json()['csrf']}
        assert client.get('/api/state').json()['settings']['research_auto_paper'] is False
        assert client.post('/api/research/x/paper',headers=headers,json={'mode':'real'}).status_code==400
        assert client.post('/api/trade',headers=headers,json={'mode':'real','id':'x'}).status_code==400
        assert client.post('/api/settings',headers=headers,json={'research_auto_paper':True}).status_code==200
        assert client.get('/api/state').json()['settings']['research_auto_paper'] is True
