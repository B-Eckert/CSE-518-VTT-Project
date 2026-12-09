"""Decode and re-encode raster assets; pin the vetted Imgur destination through TLS."""
import base64
import http.client
import io
import ipaddress
import re
import socket
import ssl
import time
import warnings
from urllib.parse import urlsplit,urljoin
from PIL import Image,UnidentifiedImageError
from rules import need
MAX=8*1024*1024
def remote(url,hops=0,deadline=None):
    if deadline is None:deadline=time.monotonic()+12
    u=urlsplit(url)
    need(u.scheme=='https' and u.hostname in ('imgur.com','www.imgur.com','i.imgur.com') and u.port in (None,443) and not u.username and not u.password and not u.query and not u.fragment,'Use an HTTPS single-image Imgur link')
    m=re.fullmatch(r'/([A-Za-z0-9]{5,16})(?:\.(png|jpe?g|webp))?',u.path,re.I)
    need(m,'Albums and unsupported image links cannot be imported')
    if u.hostname!='i.imgur.com':return remote('https://i.imgur.com/'+m[1]+'.png',hops,deadline)
    rows=socket.getaddrinfo(u.hostname,443,type=socket.SOCK_STREAM)
    need(rows and all(ipaddress.ip_address(v[4][0]).is_global for v in rows),'Image destination is unavailable')
    raw=socket.create_connection((rows[0][4][0],443),timeout=6)
    con=http.client.HTTPSConnection(u.hostname,timeout=6)
    try:
        con.sock=ssl.create_default_context().wrap_socket(raw,server_hostname=u.hostname)
        con.request('GET',u.path,headers={'User-Agent':'518-VTT-Prototype/1.0','Accept':'image/png,image/jpeg,image/webp'})
        res=con.getresponse()
        if res.status in (301,302,303,307,308):
            need(hops<2,'Too many image redirects');return remote(urljoin(url,res.getheader('Location','')),hops+1,deadline)
        need(res.status==200,'Imgur could not supply that image')
        need(int(res.getheader('Content-Length','0'))<=MAX,'Image exceeds 8 MiB')
        need(res.getheader('Content-Type','').split(';')[0].strip().lower() in ('image/jpeg','image/png','image/webp'),'Image provider returned an unsupported response')
        contents=bytearray()
        while len(contents)<=MAX:
            remaining=deadline-time.monotonic();need(remaining>0,'Image download timed out')
            part=res.read1(min(65536,MAX+1-len(contents)))
            if not part:break
            contents.extend(part)
        need(len(contents)<=MAX,'Image exceeds 8 MiB');return bytes(contents)
    finally:con.close();raw.close()
def ingest(p):
    original=p.get('url','');raw=remote(original) if original else base64.b64decode(p['bytes'],validate=True)
    need(0<len(raw)<=MAX,'Upload a PNG, JPEG or WebP under 8 MiB')
    try:
        with warnings.catch_warnings(),Image.open(io.BytesIO(raw)) as im:
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            need(im.format in ('JPEG','PNG','WEBP') and im.width*im.height<=16777216 and max(im.size)<=8192 and getattr(im,'n_frames',1)==1,'Unsupported format or image dimensions')
            im.load();out=io.BytesIO();im.convert('RGBA' if 'A' in im.getbands() else 'RGB').save(out,'WEBP',quality=90)
            return out.getvalue(),original,str(p.get('rights','User supplied'))[:1000]
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError,Image.DecompressionBombWarning) as ex:raise ValueError('Image could not be decoded') from ex

