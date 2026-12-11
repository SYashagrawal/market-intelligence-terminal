import os,time,asyncio,secrets,hmac,hashlib,json,uuid,csv,io,math,base64
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI,Request,HTTPException
from fastapi.responses import HTMLResponse,JSONResponse,Response
from fastapi.staticfiles import StaticFiles
from .store import Store
from .providers import Providers
from .scanner import Scanner
from .engine import *
from .backtest import run_backtest
from .entry_replay import replay_entry
from .streamlined import MODELS

ROOT=Path(__file__).parent; sessions={};attempts={};appsecret=os.getenv('APP_SECRET_KEY','');username=os.getenv('ADMIN_USERNAME','admin');passwordhash=os.getenv('ADMIN_PASSWORD_HASH','');password=os.getenv('ADMIN_PASSWORD','')
# No default password. Raw environment password is hashed in memory at startup.
def make_hash(p,salt=None):
    salt=salt or secrets.token_hex(16);return salt+':'+hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(salt),300000).hex()
def verify(p,hashed):
    try:return hmac.compare_digest(make_hash(p,hashed.split(':')[0]),hashed)
    except Exception:return False
@asynccontextmanager
async def lifespan(app):
    global passwordhash
    if not passwordhash and password:passwordhash=make_hash(password)
    if len(appsecret)<32 or not passwordhash:raise RuntimeError('Set APP_SECRET_KEY (32+ characters) and ADMIN_PASSWORD (12+ characters) or ADMIN_PASSWORD_HASH in environment')
    if password and len(password)<12:raise RuntimeError('ADMIN_PASSWORD must contain at least 12 characters')
    app.state.store=Store();app.state.api=Providers(store=app.state.store);await app.state.api.start();app.state.scanner=Scanner(app.state.store,app.state.api,streamlined=True)
    if os.getenv('DELTA_WEBSOCKET','true').lower()=='true':app.state.api.ws_task=asyncio.create_task(app.state.api.websocket())
    # Historical persisted signals never restored as new live opportunities.
    for x in app.state.store.data['signals']:
        if x['status']=='Qualified':x['status']='Expired'
    for t in app.state.store.data['trades']:
        if t['state']=='Open':t['recommendation']='DATA UNAVAILABLE';t['monitor_gap']=True
    app.state.store.save();task=asyncio.create_task(app.state.scanner.loop())
    yield
    app.state.scanner.stop=True;task.cancel()
    jobs=[j for j in (app.state.scanner.task,app.state.scanner.watch_task) if j]
    for j in jobs:j.cancel()
    await asyncio.gather(task,*jobs,return_exceptions=True);await app.state.api.close();app.state.store.close()
app=FastAPI(title='Market Intelligence Terminal',lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None);app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
@app.middleware('http')
async def guard(req,call_next):
    if req.url.path.startswith('/api/') and req.url.path!='/api/login':
        tok=req.cookies.get('mit_session','');session=sessions.get(tok)
        if not session or session['until']<time.time():return JSONResponse({'detail':'Login required'},401)
        if req.method not in ('GET','HEAD') and not hmac.compare_digest(req.headers.get('X-CSRF-Token',''),session['csrf']):return JSONResponse({'detail':'Invalid CSRF token'},403)
    res=await call_next(req);res.headers['X-Content-Type-Options']='nosniff';res.headers['X-Frame-Options']='DENY';res.headers['Referrer-Policy']='no-referrer';res.headers['Cache-Control']='no-store';res.headers['Content-Security-Policy']="default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'";return res
@app.get('/health')
def health():return {'status':'ok'}
@app.get('/',response_class=HTMLResponse)
def home():return (ROOT/'static/index.html').read_text()
@app.post('/api/login')
async def login(req:Request):
    data=await req.json();ip=req.client.host if req.client else 'unknown';now=time.time();recent=[t for t in attempts.get(ip,[]) if now-t<300]
    if len(recent)>=5:raise HTTPException(429,'Too many login attempts; retry later')
    attempts[ip]=recent+[now]
    if not isinstance(data,dict) or not isinstance(data.get('password'),str) or len(data['password'])>256 or data.get('username')!=username or not verify(data['password'],passwordhash):raise HTTPException(401,'Invalid credentials')
    attempts.pop(ip,None);tok=secrets.token_urlsafe(40);csrf=secrets.token_urlsafe(32);sessions[tok]={'csrf':csrf,'until':now+43200};r=JSONResponse({'csrf':csrf});r.set_cookie('mit_session',tok,httponly=True,secure=os.getenv('LOCAL_DEV','false')!='true',samesite='strict',max_age=43200);return r
@app.get('/api/session')
def session(req:Request):return {'csrf':sessions[req.cookies['mit_session']]['csrf']}
@app.post('/api/logout')
def logout(req:Request):
    sessions.pop(req.cookies.get('mit_session'),None);r=JSONResponse({'ok':True});r.delete_cookie('mit_session');return r

def s():return app.state.scanner
def db():return app.state.store
def api():return app.state.api
@app.get('/api/state')
def state():
    sc=s();now=time.time();rows=[];saved={r['id']:r for r in db().data['signals']}
    for r in sc.rows:
        r=dict(r);stored=saved.get(r.get('id'))
        if stored and stored['status']!='Qualified':r['status']=stored['status']
        if r.get('status')=='Qualified' and (now>r.get('expires',0) or now-r.get('revalidated_at',r.get('created',0))>180 or now-sc.last_quotes>120 or sc.cfg['kill'] or sc.stats['state']!='Complete' or bool(sc.signal_quote_reason(r,sc.tickers.get(r['symbol'],{})))):r.update(status='Expired',reason='Expired, stale or kill switch')
        rows.append(r)
    return {'strategy_policy':'V2.1 5m structured execution' if sc.streamlined else 'Legacy','stats':sc.stats,'rows':rows,'research_rows':[{**r,'active':sc.fast_visible(r)} for r in sc.fast_rows.values() if r.get('status')=='Paper candidate']+[r for r in sc.fast_rows.values() if r.get('status')!='Paper candidate'],'research_events':db().data.get('research_events',[])[-30:],'settings':sc.cfg,'trades':db().data['trades'],'signals':db().data['signals'][-100:],'backtests':[{k:v for k,v in b.items() if k!='trades'} for b in db().data['backtests'][-5:]],'market':{k:sc.tickers.get(k,{}) for k in ('BTCUSD','ETHUSD')},'breadth':{'up':sum(num(t.get('ltp_change_24h'),0)>0 for t in sc.tickers.values()),'down':sum(num(t.get('ltp_change_24h'),0)<0 for t in sc.tickers.values())},'news':api().news,'macro':api().macro,'health':{**api().health,'Database':{'state':'Persistent PostgreSQL' if db().pg else 'SQLite — ephemeral on Render'},'WebSocket':api().health.get('WebSocket',{'state':'Initializing / REST fallback'}),'Account':{'state':'Manual capital / optional balance check'}},'alerts':list(db().data['alerts'].values())[-30:],'limits':sc.limits(),'exchange_status':api().market_status,'mark_stream':api().marks,'server_time':now,'started':sc.started,'last_quotes':sc.last_quotes}
@app.post('/api/scan')
async def scan():
    sc=s()
    if sc.lock.locked() or sc.task and not sc.task.done() or sc.watch_task and not sc.watch_task.done():return {'message':'Scan already running'}
    sc.task=asyncio.create_task(sc.scan());return {'message':'Scan started'}
@app.post('/api/settings')
async def settings(req:Request):
    d=await req.json();cfg=dict(s().cfg)
    ranges={'capital':(1,1e8),'risk':(.01,1e6),'max_stop_pct':(.05,1),'leverage':(1,3),'allocation':(1,1e8),'rr':(1,10),'min_score':(70,100),'min_turnover':(0,1e10),'max_spread_bps':(1,100),'slippage_bps':(0,200),'funding_reserve_bps':(0,500),'fx':(1,1000),'daily_loss':(.01,1e6),'portfolio_risk':(.01,1e6),'max_positions':(1,10),'paper_capital':(1,1e8),'partial_pct':(1,99),'cooldown_losses':(1,20),'news_blackout_minutes':(1,1440)}
    for k,v in d.items():
        if k in ('auto','kill','news_blackout','research_auto_paper'):
            if type(v)!=bool:raise HTTPException(400,'Invalid boolean')
        elif k=='interval':
            if v not in (60,180,300,600,900):raise HTTPException(400,'Invalid interval')
        elif k in ranges:
            v=num(v);lo,hi=ranges[k]
            if v is None or not lo<=v<=hi:raise HTTPException(400,'Invalid '+k)
            if k in ('max_positions','cooldown_losses','min_score') and v!=int(v):raise HTTPException(400,'Integer required')
        else:raise HTTPException(400,'Unknown setting')
        cfg[k]=v
    if cfg['risk']>cfg['capital'] or cfg['portfolio_risk']>cfg['capital']:raise HTTPException(400,'Risk cannot exceed capital')
    if any(cfg[k]!=s().cfg[k] for k in cfg if k not in ('auto','interval','research_auto_paper')):
        for x in db().data['signals']:
            if x['status']=='Qualified':x['status']='Invalidated'
        s().rows=[];s().fast_rows={}
    db().data['settings']=cfg;db().save();return {'message':'Settings saved'}
@app.get('/api/coin/{symbol}')
async def coin(symbol:str,tf:str='15m'):
    if tf not in TF or symbol not in s().products:raise HTTPException(400,'Select a discovered contract and timeframe')
    try:r=await api().history(symbol,tf);p=s().products[symbol];asset=p.get('underlying_asset',{}).get('symbol','').upper();return {'candles':r,'indicators':indicators(r) if len(r)>=210 else {},'product':p,'ticker':s().tickers.get(symbol,{}),'fundamentals':api().fundamentals.get(asset),'news':[x for x in api().news if asset in x['assets']],'signal':next((x for x in s().rows if x['symbol']==symbol),None)}
    except Exception:raise HTTPException(503,'Candle data unavailable')
@app.post('/api/research/{id}/paper')
async def research_paper(id:str):
    # Dedicated endpoint cannot accept real mode or user-overridden fills/levels.
    sc=s();r=next((r for r in sc.fast_rows.values() if r.get('id')==id),None)
    if not r or not sc.fast_visible(r):raise HTTPException(400,'Experimental signal expired or blocked')
    if sc.lock.locked():raise HTTPException(409,'Scanner busy; retry only while signal remains active')
    async with sc.lock:
        try:
            sym=r['symbol'];p=sc.products[sym];quotes=await sc.api.tickers();sc.tickers.update(quotes);sc.last_quotes=time.time();q=quotes.get(sym,{})
            c=dict(sc.cfg);reason=sc.paper_block_reason(sym,c) or sc.quote_reason(p,q,c) or sc.signal_quote_reason(r,q)
            if reason or not sc.fast_visible(r):raise ValueError(reason or 'Experimental signal expired')
            # Re-evaluate closed candles; a different minute trigger requires a new signal.
            fresh=await sc.fast_candidate(sym,p,q,c)
            if fresh['id']!=id or fresh.get('strategy')!=r.get('strategy') or not sc.fast_visible(r):raise ValueError('Trigger changed or expired')
            sc.record_fast_paper(r,q,c)
            return {'message':'Experimental paper position recorded. No exchange order placed.'}
        except (ValueError,RuntimeError,KeyError,TypeError,ZeroDivisionError) as e:raise HTTPException(400,str(e))
@app.post('/api/paper-score/{symbol}')
async def paper_score(symbol:str,req:Request):
    d=await req.json()
    if not isinstance(d,dict) or set(d)!={'direction'} or d.get('direction') not in ('LONG','SHORT'):raise HTTPException(400,'Only a paper direction is accepted')
    try:
        t=await s().manual_score_paper(symbol,d['direction'])
        return {'message':f"Paper position opened: {t['symbol']} {t['direction']}; simulated only",'trade_id':t['id']}
    except (ValueError,RuntimeError,KeyError,TypeError,IndexError,ZeroDivisionError) as e:raise HTTPException(400,str(e))
@app.post('/api/trade')
async def trade(req:Request):
    d=await req.json();sc=s();x=next((x for x in db().data['signals'] if x['id']==d.get('id')),None);mode=d.get('mode');
    if mode not in ('real','paper') or not x or x['status']!='Qualified' or time.time()>x['expires'] or time.time()-x.get('revalidated_at',x.get('created',0))>180 or sc.cfg['kill']:raise HTTPException(400,'Signal no longer eligible')
    p=sc.products.get(x['symbol']);q=sc.tickers.get(x['symbol'],{});entry=num(d.get('entry'));qty=num(d.get('qty'));stop=num(d.get('stop'));target=num(d.get('target'));lev=num(d.get('leverage'))
    if not p or sc.eligible(p) or sc.stats['state']!='Complete' or not any(r.get('id')==x['id'] and r['status']=='Qualified' for r in sc.rows) or not sc.fresh(q) or sc.api.market_status=='maintenance' or not all(v is not None and v>0 for v in (entry,qty,stop,target,lev)):raise HTTPException(400,'Fresh quote and valid values required')
    budget,left,reason=sc.limits(mode);cfg={**sc.cfg,'capital':sc.cfg['paper_capital'] if mode=='paper' else sc.cfg['capital'],'leverage':min(lev,sc.cfg['leverage'])};
    if reason or sc.signal_quote_reason(x,q) or (mode=='real' and sc.block_reason(x['symbol'],sc.cfg)) or any(t['symbol']==x['symbol'] and t['mode']==mode and t['state']=='Open' for t in db().data['trades']):raise HTTPException(400,reason or sc.signal_quote_reason(x,q) or sc.block_reason(x['symbol'],sc.cfg) or 'Existing exposure')
    try:
        book=q.get('quotes') or {};ask=float(book['best_ask']);bid=float(book['best_bid']);
        if x.get('entry_atr') and abs(entry-x['entry'])>.6*x['entry_atr']:raise ValueError('Actual fill outside confirmed entry range')
        r=size_trade(p,entry,stop,target,x['direction'],cfg,(ask-bid)/((ask+bid)/2)*10000,budget,left);step=spec(p)['step']
        if qty>r['qty'] or qty<spec(p)['minimum'] or qty%step or lev>r['leverage']+1e-8:raise ValueError('Quantity or leverage exceeds risk constraints')
        for k in ('risk','reward','margin','fee_estimate','slippage_estimate','funding_estimate'):r[k]*=qty/r['qty']
    except (ValueError,KeyError,ZeroDivisionError) as e:raise HTTPException(400,str(e))
    t={**r,'id':uuid.uuid4().hex,'signal_id':x['id'],'symbol':x['symbol'],'direction':x['direction'],'strategy':x['strategy'],'mode':mode,'qty':qty,'remaining':qty,'step':step,'initial_stop':r['stop'],'created':time.time(),'state':'Open','realized':0,'unrealized':None,'recommendation':'WAIT FOR CONFIRMATION','note':str(d.get('note',''))[:1000]}
    if mode=='paper':t['paper_cursor']=int(math.ceil(t['created']/60))*60
    db().data['trades'].append(t)
    try:db().save()
    except Exception:
        db().data['trades'].remove(t);raise HTTPException(503,'Trade record not saved; verify database')
    return {'message':'Trade recorded; no order placed'}
@app.post('/api/trade/{id}/exit')
async def exit_trade(id:str,req:Request):
    d=await req.json();t=next((t for t in db().data['trades'] if t['id']==id and t['state']=='Open'),None)
    if not t:raise HTTPException(404,'Open trade not found')
    try:s().exit(t,float(d['price']),float(d['qty']))
    except (ValueError,KeyError,TypeError,OverflowError):raise HTTPException(400,'Invalid exit price or quantity')
    except Exception:raise HTTPException(503,'Exit record not saved; verify database')
    return {'message':'Exit recorded; no exchange order placed'}
@app.post('/api/trade/{id}/stop')
async def update_stop(id:str,req:Request):
    d=await req.json();t=next((t for t in db().data['trades'] if t['id']==id and t['state']=='Open'),None);p=num(d.get('stop'))
    if not t or not p or not t.get('price') or time.time()-t.get('last_seen',0)>120:raise HTTPException(400,'Fresh trade price required')
    direction=1 if t['direction']=='LONG' else -1
    if direction*(p-t['stop'])<0 or direction*(t['price']-p)<=0:raise HTTPException(400,'Only tighter stops on valid side of price')
    import copy
    before=copy.deepcopy(t)
    t['stop']=p
    if t['mode']=='paper':
        t['paper_cursor']=int(math.ceil(time.time()/60))*60;t['monitor_gap']=True
        if t.get('paper_review_required'):t['paper_history_unrecoverable']=True
    try:db().save()
    except Exception:
        t.clear();t.update(before);raise HTTPException(503,'Stop record not saved; verify database')
    return {'message':'Monitoring stop updated; adjust actual exchange order manually'}
@app.post('/api/backtest')
async def backtest(req:Request):
    d=await req.json();sym=d.get('symbol');tf=d.get('tf','15m');days=num(d.get('days',7));sc=s()
    if sym not in sc.products or tf not in TF or days is None or not 1<=days<=90 or days*86400/TF[tf]>5000:raise HTTPException(400,'Select discovered contract, valid timeframe, 1–90 days and at most 5,000 bars')
    if getattr(sc,'backtesting',False):raise HTTPException(409,'Backtest running')
    sc.backtesting=True
    try:
        mode=d.get('qualification','Strict + conditional')
        strategy=d.get('strategy','All'); new_mode=mode=='V2.0 structured 5m (1m fills)'; paper_models=('5m pullback restart (paper research)','1m reclaim / 5m pullback (paper research)')
        if (new_mode and strategy not in ('All',*MODELS)) or (not new_mode and strategy in MODELS):raise ValueError('V2.0 replay requires All or a V2.0 strategy')
        if (strategy in paper_models and not mode.startswith('V1.9 independent')) or (mode.startswith('V1.9 independent') and strategy not in ('All',*paper_models)):raise ValueError('Select a strategy compatible with the replay mode: independent 5m requires All or paper research')
        if mode not in ('Strict only','Strict + conditional','Baseline (1m execution replay)','Watchlist + refined entry (1m replay)','V1.9 independent 5m (1m replay)','V1.9 legacy timing guard (1m replay)','V2.0 structured 5m (1m fills)'):raise ValueError('Invalid qualification mode')
        if mode in ('Baseline (1m execution replay)','Watchlist + refined entry (1m replay)','V1.9 independent 5m (1m replay)','V1.9 legacy timing guard (1m replay)','V2.0 structured 5m (1m fills)'):
            if tf!='15m' or days>3:raise ValueError('Entry replay: choose 15m parent and 1–3 days (bounded Render workload)')
            # Completed UTC hour makes sequential comparisons share a stable window.
            end=int(time.time())//3600*3600;start=end-int(days*86400);keys=('15m','1h','4h','5m')
            series=await asyncio.gather(api().history(sym,'1m',start=start-350*60,end=end),*(api().history(sym,k,start=(start//TF[k]-350)*TF[k],end=end) for k in keys))
            result=await asyncio.to_thread(replay_entry,series[0],dict(zip(keys,series[1:])),sc.products[sym],dict(sc.cfg),not mode.startswith('Baseline'),d.get('strategy','All'),d.get('direction','Both'),start, 'structured' if new_mode else 'fast' if mode.startswith('V1.9 independent') else 'timing' if mode.startswith('V1.9 legacy') else None)
            result.update(id=uuid.uuid4().hex,symbol=sym,tf=tf,days=days,at=time.time(),window_start=start,window_end=end);db().data['backtests']=(db().data['backtests']+[result])[-5:];db().save();return result
        end=int(time.time());start=end-int(days*86400)-TF[tf]*220
        r=await api().history(sym,tf,start=start,end=end);extra=None
        if tf=='15m':
            # Fetch enough pre-window history to warm each independent timeframe.
            keys=('1h','4h','5m');series=await asyncio.gather(*(api().history(sym,k,start=start-350*TF[k],end=end) for k in keys));extra=dict(zip(keys,series))
        result=await asyncio.to_thread(run_backtest,r,sc.products[sym],dict(sc.cfg),tf,d.get('strategy','All'),d.get('direction','Both'),220,extra,mode=='Strict + conditional');result.update(id=uuid.uuid4().hex,symbol=sym,tf=tf,days=days,at=time.time());db().data['backtests']=(db().data['backtests']+[result])[-5:];db().save();return result
    except (ValueError,RuntimeError) as e:raise HTTPException(400,str(e))
    finally:sc.backtesting=False
@app.post('/api/telegram/test')
async def tg():
    try:await api().telegram('Market Intelligence Terminal — connection test. No order placed.');return {'message':'Telegram confirmed delivery'}
    except RuntimeError as e:raise HTTPException(503,str(e))
@app.get('/api/account')
async def account():
    try:return {'balances':await api().account(),'note':'Read-only, not used for automated sizing'}
    except RuntimeError as e:raise HTTPException(503,str(e))
@app.get('/api/export/{kind}')
def export(kind:str):
    if kind=='backup':return Response(json.dumps(db().data,indent=2),media_type='application/json',headers={'Content-Disposition':'attachment; filename=terminal-backup.json'})
    if kind not in ('signals','trades','backtests'):raise HTTPException(404,'Invalid export')
    rows=db().data[kind] if kind!='backtests' else [dict(t,backtest_id=b['id'],symbol=b['symbol']) for b in db().data['backtests'] for t in b['trades']];out=io.StringIO();keys=sorted({k for r in rows for k in r});w=csv.DictWriter(out,keys);w.writeheader()
    for r in rows:w.writerow({k:("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')) else v) for k,v in r.items()})
    return Response(out.getvalue(),media_type='text/csv',headers={'Content-Disposition':f'attachment; filename={kind}.csv'})
