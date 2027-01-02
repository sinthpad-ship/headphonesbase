import json,re
from pathlib import Path
from urllib.parse import urlsplit,unquote
from html.parser import HTMLParser
from html import unescape
root=Path('out');data=json.load(open('data/headphones.json'))
assert len(data)>=50 and len({h['slug'] for h in data})==len(data)
# Slugs are used as filesystem paths and public route segments.
assert all(re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', h['slug']) for h in data), 'invalid catalogue route slug'
for h in data:
 for field in ['brand','model','design','form','connection','anc','uses','specs','sourceUrl','checkedAt']:assert h.get(field),(h['slug'],field)
 assert h['sourceUrl'].startswith('https://')
 assert root.joinpath('headphones',h['slug'],'index.html').exists()
class Page(HTMLParser):
 def __init__(self):super().__init__();self.links=[];self.h1=0;self.canonical=[];self.description=[];self.ids=[];self.images=[]
 def handle_starttag(self,t,a):
  d=dict(a)
  if t=='a' and d.get('href'):self.links.append(d['href'])
  if t=='img':self.images.append(d)
  if t=='h1':self.h1+=1
  if d.get('id'):self.ids.append(d['id'])
  if t=='link' and d.get('rel')=='canonical':self.canonical.append(d.get('href'))
  if t=='meta' and d.get('name')=='description':self.description.append(d.get('content'))
count=0
for f in root.rglob('index.html'):
 if '_not-found' in str(f) or '/404/' in str(f):continue
 s=f.read_text();p=Page();p.feed(s);assert p.h1==1,(f,'h1',p.h1);assert p.canonical==['https://headphonesbase.com/'+('' if f.parent==root else f.parent.relative_to(root).as_posix()+'/')],(f,'canonical',p.canonical);assert len(p.description)==1 and (p.description[0] or '').strip(),(f,'description');assert 'main' in p.ids,(f,'skip target')
 for link in p.links:
  u=urlsplit(link)
  if u.scheme or u.netloc:continue
  path=unquote(u.path)
  if not path:continue
  dest=(root/path.lstrip('/')).resolve()
  assert dest.is_relative_to(root.resolve()),(f,link,'internal link escapes export')
  assert dest.is_file() or (dest/'index.html').is_file(),(f,link)
 for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>',s):json.loads(block)
 count+=1
import xml.etree.ElementTree as ET
urls=[n.text for n in ET.parse(root/'sitemap.xml').getroot().iter('{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
assert len(urls)==len(set(urls))==count,(len(urls),count)
# Require exact route coverage, not just matching counts (aliases can hide omissions).
expected_urls={'https://headphonesbase.com/'+('' if f.parent==root else f.parent.relative_to(root).as_posix()+'/') for f in root.rglob('index.html') if '_not-found' not in str(f) and '/404/' not in str(f)}
assert set(urls)==expected_urls,('sitemap route mismatch',sorted(expected_urls-set(urls)),sorted(set(urls)-expected_urls))
for url in urls:
 u=urlsplit(url)
 assert u.scheme=='https' and u.netloc=='headphonesbase.com' and not u.query and not u.fragment,(url,'invalid production sitemap URL')
 assert (root/u.path.lstrip('/')/'index.html').is_file(),url
manifest=json.load(open(root/'data/v1/manifest.json'))
assert manifest['counts']['models']==len(data)
graph=json.load(open(root/'data/v1/graph.json'));ids={x['id'] for x in graph['entities']}
assert len(ids)==len(graph['entities'])
for edge in graph['relationships']:
 assert edge['subject'] in ids and edge['object'] in ids and edge['sources'],edge
snapshot_records=json.load(open(root/'data/v1/headphones.json'))['records']
# A matching manifest count alone cannot detect missing or duplicated snapshot records.
assert sorted(record['slug'] for record in snapshot_records)==sorted(h['slug'] for h in data),'snapshot catalogue coverage mismatch'
for record in snapshot_records:
 assert json.load(open(root/'data/v1/models'/f"{record['slug']}.json"))==record
 for field in record['fields'].values():
  assert field['status'] in ['documented','unknown','not-published','not-applicable','conflicting']
  if field['status']=='documented':assert field['value'] is not None and field['sources']
  else:assert field['value'] is None
for collection in ['history','technology']:
 records=json.load(open('data/'+collection+'.json'))
 assert len({x['id'] for x in records})==len(records)
 for record in records:
  assert record['sources']
  assert (root/collection/record['slug']/'index.html').is_file()
  for src in record['sources']:assert src['url'].startswith('https://') and src['verifiedAt']
# No uncleared source photographs may leak into HTML or Product markup.
for h in data:
 image=h.get('image',{})
 assert image.get('rightsStatus') in ('cleared','unverified') or not image,(h['slug'],'unknown image rights status')
 html=(root/'headphones'/h['slug']/'index.html').read_text()
 if image.get('rightsStatus')=='cleared':
  assert all(image.get(k) for k in ('url','sourceUrl','license','licenseUrl','attribution','checkedAt')),h['slug']
  page=Page();page.feed(html)
  assert any(img.get('src')==image['url'] and img.get('alt','').strip() for img in page.images),(h['slug'],'cleared image missing from rendered img src')
  assert image['licenseUrl'] in html,h['slug']
  # The source credit must be visible as text, not only in serialized data.
  visible=Page();visible.feed(html)
  assert image['sourceUrl'] in visible.links,(h['slug'],'missing clickable image provenance')
  assert image['sourceUrl'].startswith('https://') and image['licenseUrl'].startswith('https://'),(h['slug'],'insecure image evidence')
  assert image['url'].startswith('https://') or (image['url'].startswith('/') and not image['url'].startswith('//')),(h['slug'],'insecure image URL')
  if image['url'].startswith('https://'):
   remote_image=urlsplit(image['url'])
   assert remote_image.hostname and not remote_image.username and not remote_image.password,(h['slug'],'invalid remote image host or credentials')
  if image['url'].startswith('/'):
   local_url=urlsplit(image['url'])
   assert not local_url.query and not local_url.fragment,(h['slug'],'local image URL must be a plain path')
   local_image=(root/unquote(local_url.path).lstrip('/')).resolve()
   assert local_image.is_relative_to(root.resolve()),(h['slug'],'image path escapes export')
   assert local_image.is_file() and local_image.stat().st_size>0,(h['slug'],'missing or empty local image')
 else:
  assert not re.search(r'<img[^>]+alt="'+re.escape(h['brand']+' '+h['model']),html)
print(f'Validated {len(urls)} sitemap URLs, graph integrity and JSON snapshot contracts.')
print(f'Validated {len(data)} models, {count} HTML routes, internal links, metadata, skip targets and JSON-LD.')
# Commercial records must identify a real catalogue model and a tagged destination.
from urllib.parse import parse_qs
from datetime import date
from html import unescape
offers=json.load(open('data/offers.json'))
assert len({o['id'] for o in offers})==len(offers)
for o in offers:
 assert o['productSlug'] in {h['slug'] for h in data}
 assert date.fromisoformat(o['verifiedAt']) < date.fromisoformat(o['expiresAt'])
 u=urlsplit(o['url'])
 assert u.scheme=='https' and o['evidenceUrl'].startswith('https://')
 if o['merchant']=='Amazon.com':
  assert u.hostname=='www.amazon.com' and re.fullmatch(r'/dp/[A-Z0-9]{10}',u.path)
  assert parse_qs(u.query).get('tag')==['headphonesbas-20']
  assert 'price' not in o and 'availability' not in o
 if o['approved'] and date.fromisoformat(o['verifiedAt'])<=date.today()<date.fromisoformat(o['expiresAt']):
  html=unescape((root/'headphones'/o['productSlug']/'index.html').read_text())
  assert o['url'] in html
  if o['merchant']=='Amazon.com':assert 'As an Amazon Associate I earn from qualifying purchases.' in html
  if o['affiliate']:assert 'sponsored nofollow noopener noreferrer' in html and '(paid link)' in html
 else:
  html=unescape((root/'headphones'/o['productSlug']/'index.html').read_text())
  assert o['url'] not in html,(o['id'],'inactive offer leaked into HTML')
print(f'Validated {len(offers)} commercial records and affiliate disclosures.')

# Partner research is not merchant approval; every model must have a researched route.
programs=json.load(open('data/partner-programs.json'))
assert {p['brand'] for p in programs}=={h['brand'] for h in data}
assert sorted(slug for p in programs for slug in p['models'])==sorted(h['slug'] for h in data)
assert all(p['approvedForHeadphonesBase'] is False and p['url'].startswith('https://') for p in programs)
print(f'Validated partner research mapping for {len(programs)} brands and {len(data)} models; no partner approval claimed.')
