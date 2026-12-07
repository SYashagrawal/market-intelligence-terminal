from fastapi.testclient import TestClient
import app.main as main

def test_routes(tmp_path,monkeypatch):
    monkeypatch.setenv('SQLITE_PATH',str(tmp_path/'db'));monkeypatch.delenv('DATABASE_URL',raising=False);monkeypatch.setenv('LOCAL_DEV','true');monkeypatch.setattr(main,'appsecret','x'*40);monkeypatch.setattr(main,'password','a-strong-password');monkeypatch.setattr(main,'passwordhash','');main.sessions.clear();main.attempts.clear()
    with TestClient(main.app) as c:
        assert c.get('/health').json()=={'status':'ok'};assert c.get('/').status_code==200;assert c.get('/api/state').status_code==401
        assert c.post('/api/login',json={'username':main.username,'password':'wrong'}).status_code==401
        r=c.post('/api/login',json={'username':main.username,'password':'a-strong-password'});assert r.status_code==200;h={'X-CSRF-Token':r.json()['csrf']};assert c.get('/api/state').status_code==200
        assert c.post('/api/settings',json={'risk':5}).status_code==403;assert c.post('/api/settings',json={'risk':5},headers=h).status_code==200;assert c.get('/api/state').json()['settings']['risk']==5
        assert c.post('/api/settings',json={'leverage':5},headers=h).status_code==400;assert c.get('/api/export/backup').status_code==200
        assert c.post('/api/logout',headers=h).status_code==200;assert c.get('/api/state').status_code==401
