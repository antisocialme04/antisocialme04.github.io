"""Chinenguo public site. Validates booking requests; does not retain client data."""
import os, json, re, secrets
import portal
from datetime import date
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, quote
ROOT=Path(__file__).resolve().parent
SERVICES={'Branding & visual identity','Graphic design','Web design & development','Software & digital solutions','Video & motion graphics','Creative strategy & content','Other / General enquiry'}
FILES={'/index.html','/assets/logo.png','/assets/reel-poster.jpg','/assets/studio-reel.mp4'}
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw):
        super().__init__(*a,directory=str(ROOT),**kw)
    def end_headers(self):
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','DENY')
        super().end_headers()
    def j(self,code,obj):
        body=json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        p=urlparse(self.path).path
        if portal.handles_get(self,p):return
        if p=='/api/status':return self.j(200,{'ready':True,'mode':'client-delivery'})
        if p=='/':self.path='/index.html';return super().do_GET()
        if p in FILES:return super().do_GET()
        return self.j(404,{'error':'Not found'})
    def do_HEAD(self):
        p=urlparse(self.path).path
        if p=='/':self.path='/index.html';return super().do_HEAD()
        if p in FILES:return super().do_HEAD()
        self.send_error(404)
    def do_POST(self):
        if portal.handles_post(self,urlparse(self.path).path):return
        if urlparse(self.path).path!='/api/enquiries':return self.j(404,{'error':'Not found'})
        if self.headers.get_content_type()!='application/json':return self.j(415,{'error':'JSON required'})
        origin=self.headers.get('Origin')
        if origin and urlparse(origin).netloc!=self.headers.get('Host',''):return self.j(403,{'error':'Origin not allowed'})
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=24000:raise ValueError()
            d=json.loads(self.rfile.read(n))
            if not isinstance(d,dict):raise ValueError()
        except (ValueError,UnicodeError):return self.j(400,{'error':'Invalid request'})
        clean={}
        for k,limit in {'name':120,'email':200,'phone':60,'service':120,'date':10,'budget':80,'message':4000}.items():
            v=d.get(k,'')
            if not isinstance(v,str) or len(v)>limit:return self.j(400,{'error':'Invalid '+k})
            clean[k]=v.strip()
        if not clean['name'] or not clean['message'] or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',clean['email']) or clean['service'] not in SERVICES or d.get('consent') is not True:
            return self.j(400,{'error':'Check required fields and consent'})
        if clean['date']:
            try:
                if date.fromisoformat(clean['date'])<date.today():raise ValueError()
            except ValueError:return self.j(400,{'error':'Choose a valid future date'})
        ref='CCH-'+secrets.token_hex(5).upper()
        msg='CHINENGUO CREATIVE HUB - Project enquiry\nReference: '+ref+'\n'+'\n'.join(k.title()+': '+(v or 'Not specified') for k,v in clean.items())
        return self.j(200,{'reference':ref,'whatsapp':'https://wa.me/263782912130?text='+quote(msg,safe=''),'email':'mailto:ashlymudeka3@gmail.com?subject='+quote('Project enquiry '+ref,safe='')+'&body='+quote(msg,safe=''),'delivered':False})
if __name__=='__main__':
    port=int(os.environ.get('PORT','8000'))
    print('Chinenguo Creative Hub on port '+str(port),flush=True)
    ThreadingHTTPServer(('0.0.0.0',port),Handler).serve_forever()
