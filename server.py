from decimal import Decimal, ROUND_HALF_UP
from datetime import date
import math, threading, os, sqlite3, json, secrets, hashlib, hmac, time, re
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
LIMITS={}; LOCK=threading.Lock()
ROOT=Path(__file__).parent; DB=os.environ.get('DB_PATH',str(ROOT/'app.db'))
def db():
 c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row; c.execute("pragma busy_timeout=15000"); return c
def hashpw(p,s): return hashlib.scrypt(p.encode(),salt=bytes.fromhex(s),n=16384,r=8,p=1).hex()
def create(c,email,p,role='user'):
 s=secrets.token_hex(16); c.execute('insert into users(email,salt,password,role) values(?,?,?,?)',(email,s,hashpw(p,s),role))
with db() as c:
 c.executescript('''create table if not exists users(id integer primary key,email text unique,salt text,password text,role text default 'user',active integer default 1); create table if not exists sessions(token text primary key,uid integer,expires integer); create table if not exists states(uid integer primary key,data text);''')
 if not any(x[1]=='revision' for x in c.execute('pragma table_info(states)')): c.execute('alter table states add column revision integer not null default 0')
 if not c.execute("select 1 from users where role='admin'").fetchone():
  e=os.environ.get('ADMIN_EMAIL'); p=os.environ.get('ADMIN_PASSWORD');
  if not e or not p or len(p)<12: raise SystemExit('Set ADMIN_EMAIL and ADMIN_PASSWORD (12+ characters) before first start')
  create(c,e.lower(),p,'admin')
def valid(d):
 try:
  def ident(x):return isinstance(x,str) and bool(re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',x))
  def num(x):return type(x) in (int,float) and math.isfinite(x) and 0<=x<=1e12
  def day(x):return isinstance(x,str) and date.fromisoformat(x).isoformat()==x
  vs={v['id'] for v in d['vendors']}; ids={i['id'] for i in d['items']}
  if len(vs)!=len(d['vendors']) or len(ids)!=len(d['items']):return False
  if not all(ident(x) for x in vs|ids):return False
  if not all(isinstance(v['name'],str) and len(v['name'])<=200 for v in d['vendors']):return False
  if not all(i['vendor'] in vs and num(i['rate']) and num(i['qty']) and day(i['start']) and i['billing'] in ('monthly','quantity') for i in d['items']):return False
  if not all(isinstance(p.get('month'),str) and re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',p['month']) for p in d['payments']):return False
  if not all(e['item'] in ids and e['vendor'] in vs and day(e['date']) and all(num(e[k]) for k in ('qty','rate','amount')) for e in d['entries']):return False
  im={i['id']:i for i in d['items']}
  if any(i.get('end') and (not day(i['end']) or i['end']<i['start']) for i in d['items']):return False
  if any(e['vendor']!=im[e['item']]['vendor'] or e['date']<im[e['item']]['start'] or (im[e['item']].get('end') and e['date']>im[e['item']]['end']) for e in d['entries']):return False
  return all(ident(p['id']) and p['vendor'] in vs and day(p['date']) and num(p['amount']) for p in d['payments'])
 except (KeyError,TypeError,ValueError):return False
class H(BaseHTTPRequestHandler):
 def end_headers(self):
  self.send_header('X-Frame-Options','DENY'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Content-Type-Options','nosniff'); super().end_headers()
 def reply(self,status,data,cookie=None):
  b=json.dumps(data,ensure_ascii=False).encode(); self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff');
  if cookie:self.send_header('Set-Cookie',cookie)
  self.end_headers(); self.wfile.write(b)
 def user(self,c):
  token=next((x.strip()[4:] for x in self.headers.get('Cookie','').split(';') if x.strip().startswith('sid=')), '')
  return c.execute('select users.* from users join sessions on users.id=sessions.uid where token=? and expires>? and active=1',(hashlib.sha256(token.encode()).hexdigest(),time.time())).fetchone(),token
 def do_GET(self):
  self.path=self.path.split('?')[0]
  if self.path in ['/manifest.json','/sw.js','/icon.svg','/icon-192.png','/icon-512.png','/icon-maskable-512.png','/apple-touch-icon.png','/logo.png']:
   f=ROOT/self.path[1:]; self.send_response(200); self.send_header('Content-Type',{'/manifest.json':'application/manifest+json','/sw.js':'application/javascript','/icon.svg':'image/svg+xml','/icon-192.png':'image/png','/icon-512.png':'image/png','/icon-maskable-512.png':'image/png','/apple-touch-icon.png':'image/png','/logo.png':'image/png'}[self.path]); self.end_headers(); self.wfile.write(f.read_bytes()); return
  if self.path=='/':
   self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write((ROOT/'index.html').read_bytes()); return
  self.api({})
 def do_POST(self):
  try:
   if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply(415,{'error':'JSON required'})
   n=int(self.headers.get('Content-Length',0));
   if n<1 or n>2000000:return self.reply(413,{'error':'Too large'})
   d=json.loads(self.rfile.read(n));
   if not isinstance(d,dict):return self.reply(400,{'error':'Object required'})
   origin=self.headers.get('Origin'); expected=os.environ.get('PUBLIC_ORIGIN');
   if self.headers.get('Sec-Fetch-Site')=='cross-site' or (origin and expected and origin!=expected):return self.reply(403,{'error':'Origin rejected'})
   self.api(d)
  except (ValueError,TypeError,KeyError):self.reply(400,{'error':'Invalid request'})
 def api(self,d):
  with db() as c:
   u,t=self.user(c); path=self.path; post=self.command=='POST'; secure='; Secure' if os.environ.get('SECURE_COOKIE')=='1' else ''
   if post and path in ['/api/login','/api/register']:
    with LOCK:
     now=time.time(); key=(self.headers.get('X-Forwarded-For','').split(',')[0].strip() or self.client_address[0]) if os.environ.get('TRUST_PROXY')=='1' else self.client_address[0]; recent=[x for x in LIMITS.get(key,[]) if now-x<60]; LIMITS[key]=recent
     if len(recent)>=10:return self.reply(429,{'error':'Too many attempts; retry in one minute'})
     recent.append(now)
    e=str(d.get('email','')).strip().lower(); p=str(d.get('password',''))
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',e) or not 12<=len(p)<=256:return self.reply(400,{'error':'Valid email and password of 12–256 characters required'})
    if path.endswith('register'):
     try:create(c,e,p)
     except sqlite3.IntegrityError:return self.reply(409,{'error':'Account exists'})
    u=c.execute('select * from users where email=?',(e,)).fetchone()
    if not u or not u['active'] or not hmac.compare_digest(hashpw(p,u['salt']),u['password']):return self.reply(401,{'error':'Invalid credentials'})
    t=secrets.token_urlsafe(32); c.execute('insert into sessions values(?,?,?)',(hashlib.sha256(t.encode()).hexdigest(),u['id'],int(time.time()+604800))); c.commit(); return self.reply(200,{'email':e,'role':u['role']},'sid='+t+'; Path=/; HttpOnly; SameSite=Strict; Max-Age=604800'+secure)
   if not u:return self.reply(401,{'error':'Login required'})
   if post and path=='/api/logout':
    c.execute('delete from sessions where token=?',(hashlib.sha256(t.encode()).hexdigest(),));return self.reply(200,{},'sid=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict'+secure)
   if path=='/api/me':return self.reply(200,{'email':u['email'],'role':u['role']})
   if path=='/api/state':
    if post:
     if not isinstance(d,dict) or not all(isinstance(d.get(k),list) for k in ['items','vendors','entries','payments']):return self.reply(400,{'error':'Invalid data'})
     if not valid(d) or len({(e['item'],e['date']) for e in d['entries']})!=len(d['entries']) or len({p['id'] for p in d['payments']})!=len(d['payments']):return self.reply(400,{'error':'Invalid records'})
     c.execute('begin immediate'); r=c.execute('select revision from states where uid=?',(u['id'],)).fetchone(); rev=r[0] if r else 0
     if d.get('revision')!=rev:return self.reply(409,{'error':'Another device changed records. Export backup before reloading.'})
     d.pop('revision',None);
     previous=c.execute('select data from states where uid=?',(u['id'],)).fetchone()
     if previous:
      old={i['id']:i for i in json.loads(previous[0])['items']}
      for i in d['items']:
       o=old.get(i['id'])
       if o and (any(i[k]!=o[k] for k in ('billing','vendor','start')) or (o['billing']=='monthly' and i['rate']!=o['rate'])):return self.reply(400,{'error':'Archive and create a new product to preserve billing history'})

     for e in d['entries']:
      item=next(i for i in d['items'] if i['id']==e['item'])
      e['amount']=0 if item['billing']=='monthly' else float((Decimal(str(e['qty']))*Decimal(str(e['rate']))).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))
     c.execute('create table if not exists audit(uid integer, revision integer, changed integer, data text)');c.execute('insert into audit values(?,?,?,?)',(u['id'],rev+1,int(time.time()),json.dumps(d)));c.execute('delete from audit where uid=? and revision<=?',(u['id'],rev+1-50))
     c.execute('insert into states(uid,data,revision) values(?,?,?) on conflict(uid) do update set data=excluded.data,revision=excluded.revision',(u['id'],json.dumps(d),rev+1));c.commit();return self.reply(200,{'revision':rev+1})
    r=c.execute('select data,revision from states where uid=?',(u['id'],)).fetchone();return self.reply(200,{**json.loads(r[0]),'revision':r[1]} if r else None)
   if path=='/api/admin' and u['role']=='admin':
    if post:c.execute("update users set active=? where id=? and role!='admin'",(int(bool(d['active'])),int(d['id'])))
    return self.reply(200,[dict(x) for x in c.execute('select id,email,role,active from users')])
   self.reply(404,{'error':'Not found'})
if __name__=='__main__':ThreadingHTTPServer((os.environ.get('BIND','127.0.0.1'),int(os.environ.get('PORT','8080'))),H).serve_forever()
