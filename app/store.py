import sqlite3,os,json,copy
from .engine import DEFAULT
class Store:
    def __init__(self):
        url=os.getenv('DATABASE_URL');self.pg=bool(url)
        if url:
            import psycopg
            self.conn=psycopg.connect(url,autocommit=True)
        else:self.conn=sqlite3.connect(os.getenv('SQLITE_PATH','terminal.sqlite3'),check_same_thread=False)
        self.conn.execute('CREATE TABLE IF NOT EXISTS terminal_state (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)');self.conn.commit();r=self.conn.execute('SELECT payload FROM terminal_state WHERE id=1').fetchone();self.data=json.loads(r[0]) if r else {'settings':dict(DEFAULT),'signals':[],'trades':[],'alerts':{},'backtests':[]};self.data['settings']={**DEFAULT,**self.data.get('settings',{})}
        if self.data.get('risk_policy_version')!=15:
            cfg=self.data['settings'];cfg['max_stop_pct']=1.0
            if cfg['portfolio_risk']==20.:cfg['portfolio_risk']=30.
            for signal in self.data['signals']:
                if signal.get('status')=='Qualified':signal['status']='Invalidated'
            self.data['risk_policy_version']=15
        self.save()
    def save(self):
        p=json.dumps(self.data,allow_nan=False);mark='%s' if self.pg else '?';self.conn.execute(f'INSERT INTO terminal_state (id,payload) VALUES (1,{mark}) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(p,));self.conn.commit()
    def load_coin_directory(self):
        self.conn.execute('CREATE TABLE IF NOT EXISTS coin_directory_cache (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)')
        self.conn.commit()
        row=self.conn.execute('SELECT payload FROM coin_directory_cache WHERE id=1').fetchone()
        return json.loads(row[0]) if row else None
    def save_coin_directory(self,record):
        self.conn.execute('CREATE TABLE IF NOT EXISTS coin_directory_cache (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)')
        mark='%s' if self.pg else '?'
        self.conn.execute(f'INSERT INTO coin_directory_cache (id,payload) VALUES (1,{mark}) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(json.dumps(record,allow_nan=False),))
        self.conn.commit()
    def close(self):self.conn.close()
