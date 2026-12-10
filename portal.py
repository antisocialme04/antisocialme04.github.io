"""Client portal. No customer data is stored without a configured durable database."""
import os, time, secrets, hashlib, hmac, html, re, json, sqlite3, threading
from datetime import datetime, timezone, date
from urllib.parse import urlparse, parse_qs, quote
from http.cookies import SimpleCookie
from contextlib import contextmanager
DB_URL=os.getenv('DATABASE_URL','')
DB_PATH=os.getenv('CCH_DURABLE_DB_PATH','')
ADMIN_PASSWORD=os.getenv('CCH_ADMIN_PASSWORD','')
ADMIN_EMAIL='ashlymudeka3@gmail.com'
SERVICES=('Branding & visual identity','Graphic design','Web design & development','Software & digital solutions','Video & motion graphics','Creative strategy & content','Other / General enquiry')
READY=False
LOCK=threading.Lock()
ATTEMPTS={}
def now():return int(time.time())
def token():return secrets.token_urlsafe(32)
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def esc(v):return html.escape(str(v or ''),quote=True)
def stamp(v):return datetime.fromtimestamp(v,timezone.utc).strftime('%d %b %Y %H:%M UTC') if v else 'Never'
def password_hash(p):
    salt=secrets.token_hex(16)
    return salt+':'+hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(salt),600000).hex()
def password_ok(p,h):
    try:
        salt,expected=h.split(':')
        return hmac.compare_digest(expected,hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(salt),600000).hex())
    except (ValueError,AttributeError):return False
DUMMY='0'*32+':'+'0'*64
class DB:
    def __init__(self,c):self.c=c
    def run(self,s,args=()):return self.c.execute(s.replace('?','%s') if DB_URL else s,args)
    def one(self,s,args=()):return self.run(s,args).fetchone()
    def all(self,s,args=()):return self.run(s,args).fetchall()
@contextmanager
def db():
    if DB_URL:
        import psycopg
        from psycopg.rows import dict_row
        c=psycopg.connect(DB_URL,row_factory=dict_row,connect_timeout=5)
    elif DB_PATH:
        c=sqlite3.connect(DB_PATH,timeout=10);c.row_factory=sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
    else:raise RuntimeError('No durable storage')
    try:
        yield DB(c)
        c.commit()
    except Exception:
        c.rollback();raise
    finally:c.close()
SCHEMA=[
'CREATE TABLE IF NOT EXISTS cch_users (id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, password TEXT NOT NULL, created BIGINT NOT NULL, last_login BIGINT NOT NULL DEFAULT 0)',
'CREATE TABLE IF NOT EXISTS cch_sessions (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires BIGINT NOT NULL)',
'CREATE TABLE IF NOT EXISTS cch_messages (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES cch_users(id), sender TEXT NOT NULL, body TEXT NOT NULL, created BIGINT NOT NULL)',
'CREATE TABLE IF NOT EXISTS cch_reviews (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES cch_users(id), rating INTEGER NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL, created BIGINT NOT NULL)',
'CREATE TABLE IF NOT EXISTS cch_bookings (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES cch_users(id), service TEXT NOT NULL, preferred_date TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL, created BIGINT NOT NULL)',
'CREATE TABLE IF NOT EXISTS cch_visits (day TEXT NOT NULL, visitor TEXT NOT NULL, page TEXT NOT NULL, kind TEXT NOT NULL, created BIGINT NOT NULL, PRIMARY KEY(day,visitor,page,kind))',
'CREATE TABLE IF NOT EXISTS cch_logins (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES cch_users(id), created BIGINT NOT NULL)',
'CREATE INDEX IF NOT EXISTS cch_msg_user ON cch_messages(user_id,created)',
'CREATE INDEX IF NOT EXISTS cch_visit_time ON cch_visits(created)']
def initialize():
    global READY
    if not(DB_URL or DB_PATH):return False
    try:
        with db() as d:
            for s in SCHEMA:d.run(s)
        READY=True
    except Exception:
        print('CCH portal storage unavailable; public site remains active',flush=True)
    return READY
initialize()
def cookie(h,k):
    try:
        c=SimpleCookie();c.load(h.headers.get('Cookie',''));return c[k].value if k in c else ''
    except Exception:return ''
def setcookie(k,v,age):
    secure='' if os.getenv('CCH_LOCAL_DEV')=='1' else '; Secure'
    return k+'='+v+'; Path=/; Max-Age='+str(age)+'; SameSite=Lax; HttpOnly'+secure
def csrf(h):
    t=cookie(h,'cch_csrf')
    return t if re.fullmatch(r'[A-Za-z0-9_-]{43}',t) else token()
def current(h,d):
    t=cookie(h,'cch_session')
    if not t:return None
    s=d.one('SELECT user_id FROM cch_sessions WHERE id=? AND expires>?',(digest(t),now()))
    if not s:return None
    if s['user_id']=='admin':
        return {'id':'admin','name':'Administrator','role':'admin'} if len(ADMIN_PASSWORD)>=14 else None
    u=d.one('SELECT id,name,email FROM cch_users WHERE id=?',(s['user_id'],))
    return dict(u,role='client') if u else None
def limited(h,kind,identity=''):
    key=(kind,h.client_address[0],identity[:200]);t=now()
    with LOCK:
        if len(ATTEMPTS)>3000:
            for k in list(ATTEMPTS):
                if ATTEMPTS[k][0]+900<t:ATTEMPTS.pop(k,None)
            if len(ATTEMPTS)>3000:return True
        start,count=ATTEMPTS.get(key,(t,0))
        if t-start>=900:start,count=t,0
        if count>=({'auth':8,'register':5,'write':80,'track':100}.get(kind,20)):return True
        ATTEMPTS[key]=(start,count+1)
        return False
CSS="""*{box-sizing:border-box}body{margin:0;background:#181a17;color:#f5f3e8;font:15px/1.6 system-ui,sans-serif}a{color:inherit}header{border-bottom:1px solid #ffffff26;background:#181a17}nav,main{width:min(1120px,calc(100% - 32px));margin:auto}nav{display:flex;gap:18px;align-items:center;flex-wrap:wrap;padding:16px 0}nav a{text-decoration:none;font-weight:700;font-size:13px}nav .brand{display:flex;align-items:center;gap:10px;margin-right:auto}nav img{width:44px;height:44px;object-fit:contain;background:#f5f3e8;border-radius:8px}main{padding:44px 0 64px}h1{font-size:clamp(36px,6vw,66px);line-height:1.05;letter-spacing:-.05em;margin:12px 0 20px}h2{font-size:25px;line-height:1.2;letter-spacing:-.025em}h3{margin:8px 0}p{overflow-wrap:anywhere}.eyebrow{color:#f35b50;text-transform:uppercase;letter-spacing:.14em;font-size:11px;font-weight:800}.muted{color:#b7b9ae}.panel{background:#222520;border:1px solid #ffffff20;border-radius:18px;padding:24px;margin:16px 0}.narrow{max-width:560px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px}.stat{padding:20px;border:1px solid #ffffff25;border-radius:16px;background:#222520}.stat b{display:block;font-size:36px;letter-spacing:-.04em}.stat span{color:#b7b9ae;font-size:13px}.tabs{display:flex;flex-wrap:wrap;gap:8px;margin:22px 0}.tabs a,.btn,button{border:1px solid #ffffff35;padding:10px 16px;border-radius:30px;color:inherit;background:transparent;text-decoration:none;font:inherit;font-weight:700;cursor:pointer;display:inline-block}.primary,button{background:#ed3027;color:white;border:1px solid #ed3027}.tabs a:hover,.btn:hover{border-color:#ed3027}label{display:block;font-size:13px;font-weight:700;margin:14px 0 6px}input,textarea,select{width:100%;font:inherit;color:#181a17;background:#f5f3e8;border:1px solid #bbb;padding:11px;border-radius:9px}input[type=checkbox]{width:auto;margin-right:8px}textarea{min-height:100px;resize:vertical}form button{margin-top:14px}form.inline{display:inline}form.inline button{margin:0;background:transparent;border:1px solid #ffffff35;font-size:13px;padding:7px 12px}.notice{background:#f5f3e8;color:#181a17;padding:16px;border-radius:12px;margin:16px 0}.error{border-left:4px solid #ed3027}.table{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:12px 8px;border-bottom:1px solid #ffffff20;text-align:left;vertical-align:top;overflow-wrap:anywhere}th{color:#b7b9ae}td form{min-width:130px}td select{padding:6px}.message{max-width:85%;padding:12px 16px;border-radius:14px;background:#343933;margin:12px 0;white-space:pre-wrap;overflow-wrap:anywhere}.message.mine{margin-left:auto;background:#832820}.message small{display:block;color:#e0ded7;font-size:11px;white-space:normal}.stars{color:#ffbf69;letter-spacing:2px}footer{padding:20px 0;border-top:1px solid #ffffff26;text-align:center;font-size:12px;color:#b7b9ae}a:focus-visible,button:focus-visible,input:focus-visible,textarea:focus-visible{outline:3px solid #ed3027;outline-offset:3px}@media(max-width:600px){main{padding:28px 0}.panel{padding:16px}nav{gap:12px}.grid{grid-template-columns:1fr 1fr}.stat{padding:14px}.stat b{font-size:27px}}"""
def field(t,name,typ='text',required=True,maxlen=200):
    return '<label for="'+name+'">'+esc(t)+'</label><input id="'+name+'" name="'+name+'" type="'+typ+'" maxlength="'+str(maxlen)+'" '+('required' if required else '')+'>'
def area(t,name='body',maxlen=2000):
    return '<label for="'+name+'">'+esc(t)+'</label><textarea id="'+name+'" name="'+name+'" maxlength="'+str(maxlen)+'" required></textarea>'
def hidden(name,val):return '<input type="hidden" name="'+esc(name)+'" value="'+esc(val)+'">'
def select(name,values,label):
    return '<label for="'+name+'">'+esc(label)+'</label><select id="'+name+'" name="'+name+'">'+''.join('<option>'+esc(v)+'</option>' for v in values)+'</select>'
def form(h,action,body,label,inline=False):
    return '<form '+('class="inline" ' if inline else '')+'method="post" action="'+esc(action)+'">'+hidden('csrf',h.cch_csrf)+body+'<button type="submit">'+esc(label)+'</button></form>'
def page(h,title,body,u=None,code=200):
    nav='<a href="/#services">Services</a><a href="/#work">Portfolio</a><a href="/testimonials">Testimonials</a>'
    if u:nav+=('<a href="/admin">Admin dashboard</a>' if u['role']=='admin' else '<a href="/client">My dashboard</a>')+form(h,'/portal/logout','','Sign out',True)
    else:nav+='<a href="/login">Client sign in</a><a href="/register">Register</a><a href="/admin/login">Admin</a>'
    b=('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>'+esc(title)+' | Chinenguo Creative Hub</title><style>'+CSS+'</style></head><body><header><nav><a class="brand" href="/"><img src="/assets/logo.png" alt="">CHINENGUO CREATIVE HUB</a>'+nav+'</nav></header><main><div class="eyebrow">Chinenguo Creative Hub / Portal</div><h1>'+esc(title)+'</h1>'+body+'</main><footer><a href="/privacy">Privacy & analytics</a> · <a href="/">Company website</a></footer></body></html>').encode()
    h.send_response(code);h.send_header('Content-Type','text/html; charset=utf-8');h.send_header('Cache-Control','no-store');h.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'");h.send_header('Set-Cookie',setcookie('cch_csrf',h.cch_csrf,86400));h.send_header('Content-Length',str(len(b)));h.end_headers();h.wfile.write(b)
def redirect(h,to,cookies=()):
    h.send_response(303);h.send_header('Location',to);h.send_header('Cache-Control','no-store')
    for v in cookies:h.send_header('Set-Cookie',v)
    h.end_headers()
def fail(h,msg,u=None,code=400):
    page(h,'Please check your request','<div class="notice error">'+esc(msg)+'</div><a class="btn" href="/login">Client sign in</a> <a class="btn" href="/admin/login">Admin sign in</a> <a class="btn" href="/">Return home</a>',u,code)
def unavailable(h,title):
    page(h,title,'<div class="notice">The portal is being configured. Account registration, private messages, bookings and saved analytics will be enabled once secure database storage is connected. Please do not submit personal information yet.</div><a class="btn primary" href="https://wa.me/263782912130">Contact us on WhatsApp</a> <a class="btn" href="/#booking">Request a service</a>',code=503)
def auth_page(h,p,u=None):
    admin=p=='/admin/login';register=p=='/register';title='Admin sign in' if admin else ('Create your client account' if register else 'Client sign in')
    if not READY:return unavailable(h,title)
    if admin and len(ADMIN_PASSWORD)<14:return page(h,title,'<div class="notice">The owner must set a private administrator password in the hosting settings before admin sign-in is enabled.</div>',code=503)
    if u:return redirect(h,'/admin' if u['role']=='admin' else '/client')
    body=field('Full name','name',maxlen=120) if register else ''
    if not admin:body+=field('Email address','email','email',maxlen=200)
    body+=field('Password (at least 12 characters)' if register else 'Password','password','password',maxlen=256)
    if register:body+='<label><input type="checkbox" name="agree" value="yes" required>I agree to the account data use described in the <a href="/privacy">privacy notice</a>.</label>'
    body=form(h,'/portal/admin-login' if admin else ('/portal/register' if register else '/portal/login'),body,'Create account' if register else 'Sign in')
    page(h,title,'<div class="panel narrow">'+body+('<p>Already registered? <a href="/login">Sign in</a></p>' if register else ('' if admin else '<p>New client? <a href="/register">Register here</a></p>'))+'</div>')
def tabs(admin=False):
    links=[('Overview','overview'),('Clients & sign-ins','clients'),('Visitor analytics','analytics'),('Bookings','bookings'),('Messages','messages'),('Testimonials','reviews')] if admin else [('Overview','overview'),('My bookings','bookings'),('Chat with admin','messages'),('My testimonials','reviews')]
    return '<div class="tabs">'+''.join('<a href="/'+('admin' if admin else 'client')+'?tab='+v+'">'+t+'</a>' for t,v in links)+'</div>'
def table(headers,rows):
    return '<div class="table"><table><thead><tr>'+''.join('<th>'+esc(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+str(x)+'</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table></div>' if rows else '<p class="muted">No records yet.</p>'
def cards(items):
    return '<div class="grid">'+''.join('<div class="stat"><b>'+str(n)+'</b><span>'+esc(t)+'</span></div>' for t,n in items)+'</div>'
def count(d,sql,args=()):return d.one(sql,args)['n']
def thread(h,d,uid,role):
    rows=d.all('SELECT * FROM cch_messages WHERE user_id=? ORDER BY created DESC,id DESC LIMIT 100',(uid,))
    b='<div class="panel"><h2>Conversation</h2><p class="muted">Private to the client and administrator. Refresh to check for replies.</p>'
    for r in reversed(rows):
        b+='<div class="message '+('mine' if r['sender']==role else '')+'"><small>'+esc('You' if r['sender']==role else ('Admin' if r['sender']=='admin' else 'Client'))+' · '+stamp(r['created'])+'</small>'+esc(r['body'])+'</div>'
    if not rows:b+='<p class="muted">No messages yet. Start the conversation.</p>'
    return b+form(h,'/portal/message',hidden('user_id',uid)+area('Your message'),'Send message')+'<p><a class="btn" href="'+('/admin?tab=messages&user='+quote(uid) if role=='admin' else '/client?tab=messages')+'">Refresh conversation</a></p></div>'
def client(h,d,u,q):
    uid=u['id'];tab=q.get('tab',['overview'])[0];b=tabs()
    if tab=='messages':b+=thread(h,d,uid,'client')
    elif tab=='bookings':
        b+='<div class="panel"><h2>Request a service</h2>'+form(h,'/portal/booking',select('service',SERVICES,'Service')+field('Preferred consultation date','preferred_date','date',False,10)+area('Project details (include your budget if known)'),'Request booking')+'</div>'
        rows=d.all('SELECT * FROM cch_bookings WHERE user_id=? ORDER BY created DESC LIMIT 100',(uid,))
        b+='<div class="panel"><h2>My booking requests</h2>'+table(['Reference','Service','Preferred date','Status'],[(esc(r['id']),esc(r['service']),esc(r['preferred_date']),esc(r['status'])) for r in rows])+'</div>'
    elif tab=='reviews':
        b+='<div class="panel"><h2>Share your experience</h2><p>Reviews are checked before publication. Your account name and rating will appear publicly if approved.</p>'+form(h,'/portal/review',select('rating',('5','4','3','2','1'),'Rating out of five')+area('Your testimonial',maxlen=1000),'Submit testimonial')+'</div>'
        rows=d.all('SELECT * FROM cch_reviews WHERE user_id=? ORDER BY created DESC LIMIT 50',(uid,))
        b+='<div class="panel"><h2>My testimonials</h2>'+table(['Rating','Review','Status'],[(r['rating'],esc(r['body']),esc(r['status'])) for r in rows])+'</div>'
    else:
        b+=cards([('My bookings',count(d,'SELECT COUNT(*) AS n FROM cch_bookings WHERE user_id=?',(uid,))),('Messages',count(d,'SELECT COUNT(*) AS n FROM cch_messages WHERE user_id=?',(uid,))),('Testimonials',count(d,'SELECT COUNT(*) AS n FROM cch_reviews WHERE user_id=?',(uid,)))])+'<div class="panel"><h2>Welcome, '+esc(u['name'])+'</h2><p>Request services, track your bookings, message our team and share feedback. Bookings are requests until confirmed by the admin.</p><a class="btn primary" href="/client?tab=bookings">Book a service</a> <a class="btn" href="/client?tab=messages">Chat with us</a></div>'
    page(h,'Client dashboard',b,u)
def admin(h,d,u,q):
    tab=q.get('tab',['overview'])[0];b=tabs(True);since=now()-30*86400
    if tab=='clients':
        rows=d.all('SELECT id,name,email,created,last_login FROM cch_users ORDER BY created DESC LIMIT 200')
        b+='<div class="panel"><h2>Registered clients</h2>'+table(['Name','Email','Joined','Last sign-in','Chat'],[(esc(r['name']),esc(r['email']),stamp(r['created']),stamp(r['last_login']),'<a href="/admin?tab=messages&user='+quote(r['id'])+'">Open</a>') for r in rows])+'</div>'
        rows=d.all('SELECT u.name,u.email,l.created FROM cch_logins l JOIN cch_users u ON l.user_id=u.id WHERE l.created>? ORDER BY l.created DESC LIMIT 100',(now()-90*86400,))
        b+='<div class="panel"><h2>Recent successful sign-ins</h2>'+table(['Client','Email','Time'],[(esc(r['name']),esc(r['email']),stamp(r['created'])) for r in rows])+'</div>'
    elif tab=='analytics':
        vals=[]
        for kind,label in [('guest','Guest browsers: portfolio'),('client','Signed-in visitors: portfolio')]:
            vals.append((label,count(d,"SELECT COUNT(DISTINCT visitor) AS n FROM cch_visits WHERE created>? AND page='portfolio' AND kind=?",(since,kind))))
        vals.append(('Guest browsers: website',count(d,"SELECT COUNT(DISTINCT visitor) AS n FROM cch_visits WHERE created>? AND page='home' AND kind='guest'",(since,))))
        b+=cards(vals)+'<div class="panel"><h2>Analytics · last 30 days</h2><p>Only visitors who opt in are counted. Guest IDs represent browser cookies, not verified people. No IP addresses, guest names or device fingerprints are stored. Portfolio visits are deduplicated per visitor per day.</p>'
        rows=d.all('SELECT day,page,kind,COUNT(*) AS n FROM cch_visits WHERE created>? GROUP BY day,page,kind ORDER BY day DESC LIMIT 100',(since,))
        b+=table(['Day','Page','Visitor type','Daily unique visits'],[(esc(r['day']),esc(r['page']),esc(r['kind']),r['n']) for r in rows])+'</div>'
        rows=d.all("SELECT u.name,v.day FROM cch_visits v JOIN cch_users u ON v.visitor=u.id WHERE v.kind='client' AND v.page='portfolio' AND v.created>? ORDER BY v.day DESC LIMIT 100",(since,))
        b+='<div class="panel"><h2>Signed-in portfolio activity (opted in)</h2>'+table(['Client','Day'],[(esc(r['name']),esc(r['day'])) for r in rows])+'</div>'
    elif tab=='bookings':
        rows=d.all('SELECT b.*,u.name,u.email FROM cch_bookings b JOIN cch_users u ON u.id=b.user_id ORDER BY b.created DESC LIMIT 100')
        b+='<div class="panel"><h2>Booking requests</h2>'+table(['Client','Service / details','Date','Status / action'],[(esc(r['name'])+'<br>'+esc(r['email']),esc(r['service'])+'<br>'+esc(r['body']),esc(r['preferred_date']),esc(r['status'])+form(h,'/portal/booking-status',hidden('id',r['id'])+select('status',('New','Contacted','Confirmed','Completed','Declined'),'Set status'),'Update')) for r in rows])+'</div>'
    elif tab=='messages':
        rows=d.all('SELECT u.id,u.name,u.email,MAX(m.created) AS recent FROM cch_users u LEFT JOIN cch_messages m ON u.id=m.user_id GROUP BY u.id,u.name,u.email ORDER BY COALESCE(MAX(m.created),0) DESC LIMIT 200')
        b+='<div class="panel"><h2>Client conversations</h2>'+table(['Name','Email','Latest message','Open'],[(esc(r['name']),esc(r['email']),stamp(r['recent']),'<a href="/admin?tab=messages&user='+quote(r['id'])+'">Chat</a>') for r in rows])+'</div>'
        uid=q.get('user',[''])[0]
        if uid and d.one('SELECT id FROM cch_users WHERE id=?',(uid,)):b+=thread(h,d,uid,'admin')
    elif tab=='reviews':
        rows=d.all('SELECT r.*,u.name FROM cch_reviews r JOIN cch_users u ON u.id=r.user_id ORDER BY r.created DESC LIMIT 100')
        b+='<div class="panel"><h2>Moderate testimonials</h2>'+table(['Client','Rating & review','Status / action'],[(esc(r['name']),str(r['rating'])+'/5<br>'+esc(r['body']),esc(r['status'])+form(h,'/portal/review-status',hidden('id',r['id'])+select('status',('Pending','Approved','Rejected'),'Set status'),'Update')) for r in rows])+'</div>'
    else:
        b+=cards([('Registered clients',count(d,'SELECT COUNT(*) AS n FROM cch_users')),('Successful sign-ins (30 days)',count(d,'SELECT COUNT(*) AS n FROM cch_logins WHERE created>?',(since,))),('Guest portfolio browsers (30 days)',count(d,"SELECT COUNT(DISTINCT visitor) AS n FROM cch_visits WHERE kind='guest' AND page='portfolio' AND created>?",(since,))),('New booking requests',count(d,"SELECT COUNT(*) AS n FROM cch_bookings WHERE status='New'")),('Client messages',count(d,"SELECT COUNT(*) AS n FROM cch_messages WHERE sender='client'")),('Testimonials awaiting review',count(d,"SELECT COUNT(*) AS n FROM cch_reviews WHERE status='Pending'"))])+'<div class="panel"><h2>Welcome, Administrator</h2><p>Use the tabs to view client activity, manage booking requests, reply to private conversations and moderate testimonials. Analytics count consenting browsers, not all visitors.</p></div>'
    page(h,'Admin dashboard',b,u)
def privacy(h,u=None):
    page(h,'Privacy & analytics','<div class="panel"><h2>Account and service information</h2><p>Chinenguo Creative Hub uses your submitted name, email, password hash, booking requests, private messages and sign-in history to operate the client portal. Passwords are hashed. Your messages are accessible to the administrator and you. Testimonials are public only after moderation, and show your account name.</p><h2>Optional analytics</h2><p>With your permission, we record a random browser identifier for guests, or your account ID while signed in, and the date of visits to our home and portfolio sections. Analytics and sign-in events are retained for up to 90 days in the active application database (purged during activity). This does not identify anonymous guests or track other websites. Declining analytics does not restrict access.</p><p>Account data and project communications are retained as needed to provide service. Request access, correction or deletion by emailing <a href="mailto:'+ADMIN_EMAIL+'">'+ADMIN_EMAIL+'</a>. You can change analytics preferences on the homepage.</p></div>',u)
def handles_get(h,p):
    if p not in ('/login','/register','/admin/login','/client','/admin','/testimonials','/privacy','/portal/status'):return False
    h.cch_csrf=csrf(h)
    if p=='/portal/status':h.j(200,{'ready':READY,'admin_ready':READY and len(ADMIN_PASSWORD)>=14});return True
    if p=='/privacy':privacy(h);return True
    if not READY:
        if p=='/testimonials':
            page(h,'Client testimonials','<div class="panel"><p class="muted">Our testimonial showcase is coming soon. Genuine client feedback will be displayed here after approval.</p><a class="btn" href="/#work">Explore our portfolio</a></div>');return True
        if p in ('/login','/register','/admin/login'):auth_page(h,p);return True
        unavailable(h,'Admin dashboard' if p=='/admin' else 'Client dashboard');return True
    try:
        with db() as d:
            u=current(h,d);q=parse_qs(urlparse(h.path).query)
            if p in ('/login','/register','/admin/login'):auth_page(h,p,u)
            elif p=='/testimonials':
                rows=d.all("SELECT r.rating,r.body,u.name FROM cch_reviews r JOIN cch_users u ON r.user_id=u.id WHERE r.status='Approved' ORDER BY r.created DESC LIMIT 100")
                b='<div class="grid">'+''.join('<article class="panel"><div class="stars">'+('★'*r['rating'])+('☆'*(5-r['rating']))+'</div><p>'+esc(r['body'])+'</p><b>'+esc(r['name'])+'</b></article>' for r in rows)+'</div>' if rows else '<div class="panel"><p>No approved testimonials yet.</p></div>'
                b+='<p><a class="btn primary" href="/client?tab=reviews">Share your experience</a></p>';page(h,'Client testimonials',b,u)
            elif p=='/admin':
                if not u or u['role']!='admin':redirect(h,'/admin/login')
                else:admin(h,d,u,q)
            elif p=='/client':
                if not u or u['role']!='client':redirect(h,'/login')
                else:client(h,d,u,q)
    except Exception:
        print('CCH portal GET failed',flush=True);unavailable(h,'Portal unavailable')
    return True
def session(h,d,uid):
    t=token();d.run('DELETE FROM cch_sessions WHERE expires<?',(now(),));d.run('INSERT INTO cch_sessions VALUES(?,?,?)',(digest(t),uid,now()+(43200 if uid=='admin' else 604800)))
    d.c.commit();redirect(h,'/admin' if uid=='admin' else '/client',[setcookie('cch_session',t,43200 if uid=='admin' else 604800),setcookie('cch_csrf',token(),86400)])
def handles_post(h,p):
    if not p.startswith('/portal/'):return False
    h.cch_csrf=csrf(h)
    if not READY:
        if p=='/portal/visit':h.j(503,{'ready':False})
        else:unavailable(h,'Portal unavailable')
        return True
    try:
        origin=h.headers.get('Origin','')
        if not origin or urlparse(origin).netloc!=h.headers.get('Host',''):raise ValueError('Invalid request origin.')
        n=int(h.headers.get('Content-Length','0'))
        if not 0<n<=16000:raise ValueError('Invalid request size.')
        if h.headers.get_content_type()!='application/x-www-form-urlencoded':raise ValueError('Invalid form type.')
        f={k:v[0] for k,v in parse_qs(h.rfile.read(n).decode(),keep_blank_values=True,max_num_fields=20).items()}
        if p=='/portal/visit':
            if h.headers.get('X-CCH-Analytics')!='1' or f.get('consent')!='yes' or f.get('page') not in ('home','portfolio'):raise ValueError('Analytics consent required.')
            if limited(h,'track'):h.j(429,{'error':'Too many requests'});return True
            with db() as d:
                u=current(h,d)
                if u and u['role']=='admin':h.j(200,{'counted':False});return True
                vid=cookie(h,'cch_visitor');fresh=not re.fullmatch(r'[A-Za-z0-9_-]{43}',vid)
                if fresh:vid=token()
                key=u['id'] if u else digest(vid);kind='client' if u else 'guest'
                d.run('DELETE FROM cch_visits WHERE created<?',(now()-90*86400,))
                d.run('INSERT INTO cch_visits VALUES(?,?,?,?,?) ON CONFLICT DO NOTHING',(date.today().isoformat(),key,f['page'],kind,now()))
                d.c.commit()
            b=b'{"counted":true}';h.send_response(200);h.send_header('Content-Type','application/json');h.send_header('Cache-Control','no-store');h.send_header('Set-Cookie',setcookie('cch_visitor',vid,7776000));h.send_header('Content-Length',str(len(b)));h.end_headers();h.wfile.write(b);return True
        if p=='/portal/analytics-off':
            if h.headers.get('X-CCH-Analytics')!='1':raise ValueError('Invalid request.')
            h.send_response(204);h.send_header('Set-Cookie',setcookie('cch_visitor','',0));h.end_headers();return True
        if not cookie(h,'cch_csrf') or not hmac.compare_digest(f.get('csrf',''),cookie(h,'cch_csrf')):raise ValueError('Session expired. Please reload the form.')
        with db() as d:
            u=current(h,d)
            if p=='/portal/logout':
                d.run('DELETE FROM cch_sessions WHERE id=?',(digest(cookie(h,'cch_session')),));d.c.commit();redirect(h,'/',[setcookie('cch_session','',0)]);return True
            if p in ('/portal/register','/portal/login','/portal/admin-login'):
                email=f.get('email','').strip().lower();pw=f.get('password','')
                if len(pw)>256 or limited(h,'register' if p=='/portal/register' else 'auth'):raise ValueError('Too many attempts or invalid credentials. Try again later.')
                if p=='/portal/admin-login':
                    if len(ADMIN_PASSWORD)<14 or not hmac.compare_digest(pw.encode(),ADMIN_PASSWORD.encode()):raise ValueError('Invalid administrator credentials.')
                    session(h,d,'admin');return True
                if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(email)>200:raise ValueError('Enter a valid email.')
                if p=='/portal/register':
                    name=f.get('name','').strip()
                    if not 1<=len(name)<=120 or len(pw)<12 or f.get('agree')!='yes':raise ValueError('Enter your name, a password of at least 12 characters, and consent.')
                    if d.one('SELECT id FROM cch_users WHERE email=?',(email,)):raise ValueError('Unable to create account. Try signing in.')
                    uid=secrets.token_hex(16)
                    d.run('INSERT INTO cch_users VALUES(?,?,?,?,?,?)',(uid,name,email,password_hash(pw),now(),now()))
                else:
                    row=d.one('SELECT id,password FROM cch_users WHERE email=?',(email,))
                    if not password_ok(pw,row['password'] if row else DUMMY) or not row:raise ValueError('Invalid email or password.')
                    uid=row['id'];d.run('UPDATE cch_users SET last_login=? WHERE id=?',(now(),uid))
                d.run('DELETE FROM cch_logins WHERE created<?',(now()-90*86400,));d.run('INSERT INTO cch_logins VALUES(?,?,?)',(secrets.token_hex(16),uid,now()));session(h,d,uid);return True
            if not u:raise ValueError('Sign in first.')
            if limited(h,'write',u['id']):raise ValueError('Too many requests. Try again later.')
            uid=u['id'];role=u['role'];body=f.get('body','').strip()
            if p=='/portal/message':
                target=f.get('user_id','') if role=='admin' else uid
                if not 1<=len(body)<=2000 or not d.one('SELECT id FROM cch_users WHERE id=?',(target,)):raise ValueError('Enter a valid message.')
                d.run('INSERT INTO cch_messages VALUES(?,?,?,?,?)',(secrets.token_hex(16),target,role,body,now()))
                to='/admin?tab=messages&user='+quote(target) if role=='admin' else '/client?tab=messages'
            elif p=='/portal/booking' and role=='client':
                service=f.get('service','');preferred=f.get('preferred_date','')
                if service not in SERVICES or not 1<=len(body)<=2000:raise ValueError('Choose a service and describe your project.')
                if preferred and date.fromisoformat(preferred)<date.today():raise ValueError('Choose a future date.')
                d.run('INSERT INTO cch_bookings VALUES(?,?,?,?,?,?,?)',('CCH-'+secrets.token_hex(6).upper(),uid,service,preferred,body,'New',now()));to='/client?tab=bookings'
            elif p=='/portal/review' and role=='client':
                if f.get('rating') not in ('1','2','3','4','5') or not 1<=len(body)<=1000:raise ValueError('Enter a rating and testimonial.')
                d.run('INSERT INTO cch_reviews VALUES(?,?,?,?,?,?)',(secrets.token_hex(16),uid,int(f['rating']),body,'Pending',now()));to='/client?tab=reviews'
            elif p=='/portal/review-status' and role=='admin':
                if f.get('status') not in ('Pending','Approved','Rejected'):raise ValueError('Invalid status.')
                d.run('UPDATE cch_reviews SET status=? WHERE id=?',(f['status'],f.get('id','')));to='/admin?tab=reviews'
            elif p=='/portal/booking-status' and role=='admin':
                if f.get('status') not in ('New','Contacted','Confirmed','Completed','Declined'):raise ValueError('Invalid status.')
                d.run('UPDATE cch_bookings SET status=? WHERE id=?',(f['status'],f.get('id','')));to='/admin?tab=bookings'
            else:raise ValueError('Access denied.')
            d.c.commit();redirect(h,to)
    except ValueError as e:
        if p in ('/portal/visit','/portal/analytics-off'):h.j(400,{'error':'Invalid analytics request'})
        else:fail(h,str(e))
    except Exception:
        print('CCH portal POST failed',flush=True)
        if p.startswith('/portal/visit'):h.j(503,{'error':'Storage unavailable'})
        else:unavailable(h,'Request not saved')
    return True
