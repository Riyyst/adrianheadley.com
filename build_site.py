from __future__ import annotations
import json, re, html as htmlmod, shutil, posixpath
from pathlib import Path
from bs4 import BeautifulSoup, NavigableString, Tag
import yaml
import mistune

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / 'content'
renderer = mistune.create_markdown(escape=True)

def slugify(v):
    return re.sub(r'[^a-z0-9]+','-',str(v).lower()).strip('-') or 'item'

def load_yaml(path): return yaml.safe_load(path.read_text(encoding='utf-8')) or {}

def asset_ref(value, target_dir=''):
    """Return an asset path relative to the page being generated.

    Existing website assets must keep their original locations.  Using root-absolute
    /Assets/... paths breaks local file testing and any deployment served below the
    domain root.  This helper normalises the stored path and then calculates the
    correct relative URL for the target page directory.
    """
    value=str(value or '')
    if not value:
        return ''
    if value.startswith(('http://','https://','mailto:','tel:','data:','#')):
        return value
    clean=re.sub(r'^(?:\.\./)+','',value).lstrip('/')
    if clean.startswith(('Assets/','Pages/')):
        return posixpath.relpath(clean, target_dir or '.')
    return value

# Backwards-compatible name for code paths that already target the site root.
def public_url(value):
    return asset_ref(value, '')


def load_folder(folder):
    vals=[load_yaml(p) for p in (CONTENT/folder).glob('*.yml')]
    vals.sort(key=lambda x:(int(x.get('position',999)), str(x.get('title') or x.get('role') or '')))
    return [x for x in vals if x.get('visible',True) is not False]

def render(md): return renderer(md or '')

def load_articles():
    out=[]
    for p in (CONTENT/'articles').glob('*.md'):
        text=p.read_text(encoding='utf-8')
        parts=text.split('---',2)
        if len(parts)!=3: continue
        meta=yaml.safe_load(parts[1]) or {}; meta['body']=parts[2].strip()
        meta.setdefault('slug',p.stem); out.append(meta)
    out=[x for x in out if x.get('published',False) is True]
    out.sort(key=lambda x:(int(x.get('position',999)),str(x.get('title',''))))
    return out

def article_sort_key(a):
    try: pos=int(a.get('position',999))
    except (TypeError, ValueError): pos=999
    return (pos, str(a.get('title','')).lower())

def category_order(pages):
    raw=(pages.get('article-categories') or {}).get('categories') or []
    return [str(c).strip() for c in raw if str(c).strip()]

def group_articles(articles, order):
    """Return [(category, [articles...])] in display order.
    Categories follow the saved order; any category not listed comes after, ordered by its
    lowest article position. Articles inside a category are ordered by position, then title."""
    cats={}
    for a in articles: cats.setdefault(str(a.get('category') or 'General Articles'),[]).append(a)
    for items in cats.values(): items.sort(key=article_sort_key)
    def key(c):
        return (order.index(c), 0) if c in order else (len(order), article_sort_key(cats[c][0])[0])
    return [(c,cats[c]) for c in sorted(cats,key=key)]

def article_books(articles):
    books={}
    for a in articles:
        parts=re.split(r'^##\s+',a.get('body',''),flags=re.M)
        pages=[]
        if len(parts)>1:
            for part in parts[1:]:
                lines=part.strip().splitlines(); heading=lines[0].strip() if lines else ''
                body='\n'.join(lines[1:]).strip(); pages.append({'heading':heading,'html':[render(body)]})
        else: pages=[{'html':[render(a.get('body',''))]}]
        books[a['slug']]={'title':a.get('title',''),'subtitle':a.get('subtitle',''),'category':a.get('category',''),'pages':pages,'slug':a['slug']}
    return books

def html_to_md(node):
    def conv(n):
        if isinstance(n,NavigableString): return str(n)
        if not isinstance(n,Tag): return ''
        nm=n.name.lower(); inn=''.join(conv(c) for c in n.children)
        if nm in ('script','style'): return ''
        if nm in ('h1','h2','h3','h4','h5','h6'): return '#'*int(nm[1])+' '+inn.strip()+'\n\n'
        if nm=='p': return inn.strip()+'\n\n'
        if nm=='br': return '\n'
        if nm in ('strong','b'): return '**'+inn.strip()+'**'
        if nm in ('em','i'): return '*'+inn.strip()+'*'
        if nm=='a':
            href=(n.get('href') or '').strip(); text=re.sub(r'\s+',' ',inn).strip(); return f'[{text}]({href})' if href else text
        if nm=='li': return '- '+re.sub(r'\s+',' ',inn).strip()+'\n'
        if nm in ('ul','ol'): return inn.rstrip()+'\n\n'
        if nm=='blockquote': return '\n'.join('> '+x if x.strip() else '>' for x in inn.strip().splitlines())+'\n\n'
        return inn
    return re.sub(r'\n{3,}','\n\n',conv(node)).strip()

def inject_assets(soup, rel):
    head=soup.head
    if not head.find('link',href=rel+'Assets/managed-theme.css'): head.append(soup.new_tag('link',rel='stylesheet',href=rel+'Assets/managed-theme.css'))
    if not head.find('script',src=rel+'Assets/content-data.js'): head.append(soup.new_tag('script',src=rel+'Assets/content-data.js'))

def root_prefix(fp): return '' if fp.parent==ROOT else '../'

def fix_article_template():
    """Load the Articles index as a template and correctly rewrite relative paths
    for a generated page living in Pages/articles/.  The old implementation simply
    prepended ../../ which caused paths such as ../../../Assets/... after repeated
    builds.
    """
    from urllib.parse import urljoin
    import posixpath
    src=(ROOT/'Pages/articles.html').read_text(encoding='utf-8')
    soup=BeautifulSoup(src,'html.parser')
    source_url='Pages/articles.html'
    target_dir='Pages/articles'
    for tag in soup.find_all(['a','link','img','script','source']):
        attr='href' if tag.name in ('a','link') else 'src'
        v=tag.get(attr)
        if not v or v.startswith(('http://','https://','mailto:','tel:','#','data:','/')):
            continue
        resolved=urljoin(source_url, v)
        if resolved.startswith(('http://','https://')):
            tag[attr]=resolved
            continue
        target=resolved.split('?',1)[0].split('#',1)[0]
        rel=posixpath.relpath(target, target_dir)
        suffix=resolved[len(target):] if len(resolved)>len(target) else ''
        tag[attr]=rel+suffix
    return soup


def apply_page_extras(pages, site):
    """Apply editable page fields that the main build does not cover: images, button labels/links,
    social links, footer labels, brand logo and a few headings. Runs after the main page pass and
    only changes a value when the field has been filled in, so empty fields leave the page as it is."""
    def load(fp): return BeautifulSoup(fp.read_text(encoding='utf-8'),'html.parser')
    def save(fp,soup): fp.write_text('<!DOCTYPE html>\n'+re.sub(r'^(?:<!DOCTYPE html>\s*)+','',str(soup),flags=re.I),encoding='utf-8')
    def link(a,url=None,label=None):
        if a is None: return
        if url:
            a['href']=url
            if str(url).startswith(('http://','https://')): a['target']='_blank'; a['rel']='noopener noreferrer'
            else: a.attrs.pop('target',None)
        if label: a.string=label
    def img(im,src=None,alt=None,tdir=''):
        if im is None: return
        if src: im['src']=asset_ref(src,tdir)
        if alt is not None and alt!='': im['alt']=alt

    # ---- site-wide: brand logo, social links, footer labels
    for fp in sorted(ROOT.glob('*.html'))+sorted((ROOT/'Pages').glob('*.html')):
        tdir='' if fp.parent==ROOT else 'Pages'; pre='' if fp.parent==ROOT else '../'
        doc=load(fp)
        if site.get('brand_logo'): img(doc.select_one('.brand img'),site.get('brand_logo'),site.get('brand_logo_alt'),tdir)
        for a in doc.select('.footer-social a'):
            lab=(a.get('aria-label') or '').lower()
            if 'linkedin' in lab and site.get('linkedin'): link(a,site['linkedin'])
            elif 'facebook' in lab and site.get('facebook'): link(a,site['facebook'])
            elif lab.startswith('x') and site.get('x'): link(a,site['x'])
        for a in doc.select('.footer-policy-links a'):
            href=a.get('href','')
            for key,page in (('privacy_label','privacy.html'),('security_label','security.html'),('terms_label','terms.html')):
                if href.endswith(page) and site.get(key): a.string=site[key]
            if href.startswith('http') and (site.get('support_url') or site.get('support_label')): link(a,site.get('support_url'),site.get('support_label'))
        save(fp,doc)

    # ---- home
    fp=ROOT/'index.html'; s=load(fp); h=pages.get('home',{})
    img(s.select_one('.hero-avatar-img'),h.get('hero_image'),h.get('hero_image_alt'),'')
    link(s.select_one('.home-section-action a'),h.get('featured_button_link'),h.get('featured_button_label'))
    if h.get('project_link_label'):
        for span in s.select('.home-card-link'):
            first=next((c for c in span.children if isinstance(c,NavigableString)),None)
            if first: first.replace_with(h['project_link_label']+' ')
    if h.get('latest_eyebrow') and s.select_one('.home-latest-copy .eyebrow'): s.select_one('.home-latest-copy .eyebrow').string=h['latest_eyebrow']
    link(s.select_one('.home-latest-copy a.btn'),h.get('latest_button_link'),h.get('latest_button_label'))
    link(s.select_one('.home-linkedin-action a'),h.get('linkedin_button_url') or site.get('linkedin'),h.get('linkedin_button_label'))
    save(fp,s)

    # ---- business
    fp=ROOT/'Pages/business.html'; s=load(fp); b=pages.get('business',{})
    img(s.select_one('img.business-modern-logo'),b.get('logo_image'),b.get('logo_alt'),'Pages')
    link(s.select_one('.business-hero-copy a.btn'),b.get('hero_button_url'),b.get('hero_button_label'))
    for i,art in enumerate(s.select('.business-service-list .business-service-item'),1):
        if b.get(f'service_{i}_title') and art.h3: art.h3.string=b[f'service_{i}_title']
        if b.get(f'service_{i}_text') and art.p: art.p.string=b[f'service_{i}_text']
    for i,step in enumerate(s.select('.business-process .business-process-step'),1):
        if b.get(f'process_{i}_title') and step.h3: step.h3.string=b[f'process_{i}_title']
        if b.get(f'process_{i}_text') and step.p: step.p.string=b[f'process_{i}_text']
    cards=s.select('#digital-card img.card-art')
    for im,(k,a) in zip(cards,(('card_front_image','card_front_alt'),('card_back_image','card_back_alt'))): img(im,b.get(k),b.get(a),'Pages')
    link(s.select_one('#digital-card a.btn'),b.get('card_button_url'),b.get('card_button_label'))
    link(s.select_one('.business-contact-strip a'),b.get('cta_button_url'),b.get('cta_button_label'))
    save(fp,s)

    # ---- contact
    fp=ROOT/'Pages/contact.html'; s=load(fp); c=pages.get('contact',{})
    cards=s.select('img.card-art')
    for im,(k,a) in zip(cards,(('card_front_image','card_front_alt'),('card_back_image','card_back_alt'))): img(im,c.get(k),c.get(a),'Pages')
    link(s.select_one('a.contact-card-view-btn'),c.get('card_button_url'),c.get('card_button_label'))
    if c.get('form_button_label') and s.select_one('button.form-submit-btn'): s.select_one('button.form-submit-btn').string=c['form_button_label']
    save(fp,s)

    # ---- career page extras
    fp=ROOT/'Pages/professional.html'; s=load(fp); pr=pages.get('professional',{})
    if pr.get('cv_button_label') and s.select_one('.cv-modal-trigger'): s.select_one('.cv-modal-trigger').string=pr['cv_button_label']
    if pr.get('qualifications_heading'):
        for h2 in s.find_all('h2'):
            if 'Qualifications' in h2.get_text(): h2.string=pr['qualifications_heading']; break
    save(fp,s)

    # ---- toggles / form labels on pages that show a flip-card
    for fp,key in ((ROOT/'Pages/contact.html','contact'),(ROOT/'Pages/business.html','business'),(ROOT/'Pages/card-personal.html','card-personal'),(ROOT/'Pages/card-consultancy.html','card-consultancy')):
        s=load(fp); d=pages.get(key,{})
        for btn in s.select('.digital-card-side-btn'):
            t=btn.get_text(strip=True).lower()
            if t=='front' and d.get('toggle_front_label'): btn.string=d['toggle_front_label']
            elif t=='back' and d.get('toggle_back_label'): btn.string=d['toggle_back_label']
        if key=='contact':
            for field,lk in (('name','form_label_name'),('email','form_label_email'),('topic','form_label_topic'),('subject','form_label_subject'),('message','form_label_message')):
                lab=s.find('label',attrs={'for':field})
                if lab is not None and d.get(lk): lab.string=d[lk]
        save(fp,s)

    # ---- career: badge section intro
    fp=ROOT/'Pages/professional.html'; s=load(fp); pr=pages.get('professional',{})
    if pr.get('badges_intro') and s.select_one('.badge-browser__header p'): s.select_one('.badge-browser__header p').string=pr['badges_intro']
    save(fp,s)

    # ---- articles index heading/intro
    fp=ROOT/'Pages/articles.html'; s=load(fp); ac=pages.get('article-categories',{}); m=s.find('main')
    if m is not None:
        if ac.get('page_heading') and m.find('h1'): m.find('h1').string=ac['page_heading']
        if ac.get('page_intro') and m.find('p'): m.find('p').string=ac['page_intro']
    save(fp,s)

    # ---- 404 page
    fp=ROOT/'404.html'; s=load(fp); n=pages.get('not-found',{})
    if n.get('page_title') and s.title: s.title.string=n['page_title']
    if n.get('eyebrow') and s.select_one('main .eyebrow'): s.select_one('main .eyebrow').string=n['eyebrow']
    if n.get('heading') and s.select_one('main h1'): s.select_one('main h1').string=n['heading']
    if n.get('text') and s.select_one('.error-copy'): s.select_one('.error-copy').string=n['text']
    img(s.select_one('.error-gif'),n.get('image'),n.get('image_alt'),'')
    if n.get('search_label') and s.select_one('.error-search-label'): s.select_one('.error-search-label').string=n['search_label']
    if n.get('search_placeholder') and s.select_one('.error-search-input'): s.select_one('.error-search-input')['placeholder']=n['search_placeholder']
    link(s.select_one('main a.btn'),n.get('button_url'),n.get('button_label'))
    save(fp,s)

    # ---- CV page fallback to the site-wide CV file
    fp=ROOT/'Pages/cv.html'; s=load(fp); cv=pages.get('cv',{})
    if site.get('cv_pdf') and not cv.get('pdf_path') and s.find('iframe'): s.find('iframe')['src']=asset_ref(site['cv_pdf'],'Pages')
    save(fp,s)

def main():
    articles=load_articles(); projects=load_folder('projects'); career=load_folder('career'); badges=load_folder('badges')
    pages={p.stem:load_yaml(p) for p in (CONTENT/'pages').glob('*.yml')}
    site=pages.get('site',{})
    # Managed data JS
    search=[]
    static_pages=[('Home','index.html'),('Career','Pages/professional.html'),('Business','Pages/business.html'),('Projects','Pages/projects.html'),('Articles','Pages/articles.html'),('Contact','Pages/contact.html'),('Privacy','Pages/privacy.html'),('Security & Trust','Pages/security.html'),('Terms of Use','Pages/terms.html')]
    for title,path in static_pages: search.append({'title':title,'type':'Page','description':title,'path':path,'keywords':title})
    for p in projects: search.append({'title':p.get('title',''),'type':'Project','description':p.get('summary',''),'path':f"Pages/projects.html?project={p.get('slug','')}",'keywords':' '.join(p.get('points',[]))})
    for a in articles: search.append({'title':a.get('title',''),'type':'Article','description':a.get('teaser',a.get('subtitle','')),'path':f"Pages/articles/{a.get('slug','')}.html",'keywords':f"{a.get('category','')} {a.get('subtitle','')}"})
    for c in career: search.append({'title':c.get('role',''),'type':'Career','description':c.get('description',''),'path':f"Pages/professional.html?focus={c.get('role','')}",'keywords':' '.join(c.get('tags',[]))})
    for b in badges: search.append({'title':b.get('title',''),'type':'Certification','description':b.get('category',''),'path':f"Pages/professional.html?focus={b.get('title','')}",'keywords':b.get('category','')})
    project_cases={p.get('slug',''):{'title':p.get('title',''),'summary':p.get('summary',''),'body':render(p.get('case_study',''))} for p in projects if p.get('case_study')}
    data={'career':career,'projects':projects,'articles':articles,'articleBooks':article_books(articles),'badges':badges,'searchIndex':search,'site':site,'projectCaseStudies':project_cases}
    (ROOT/'Assets/content-data.js').write_text('window.AHContent = '+json.dumps(data,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf-8')
    # theme
    primary=site.get('primary_colour','#2563EB'); secondary=site.get('secondary_colour','#22C1C3'); bg=site.get('background_colour','#F5F5F7'); surface=site.get('surface_colour','#FFFFFF'); textc=site.get('text_colour','#111827'); muted=site.get('muted_text_colour','#4B5563'); border=site.get('border_colour','#E5E7EB')
    css=f":root{{--bg:{bg};--bg-alt:{surface};--text:{textc};--text-soft:{muted};--accent:{primary};--accent-strong:{secondary};--border-subtle:{border};--border-strong:{border};--accent-soft:color-mix(in srgb, {primary} 10%, transparent);--managed-primary:{primary};--managed-secondary:{secondary};}}\n"
    (ROOT/'Assets/managed-theme.css').write_text(css,encoding='utf-8')
    # assets in public html
    for fp in ROOT.rglob('*.html'):
        if '/admin/' in fp.as_posix(): continue
        soup=BeautifulSoup(fp.read_text(encoding='utf-8'),'html.parser'); inject_assets(soup,root_prefix(fp)); fp.write_text('<!DOCTYPE html>\n'+re.sub(r'^(?:<!DOCTYPE html>\s*)+','',str(soup),flags=re.I),encoding='utf-8')
    # global navigation, footer and managed metadata
    managed_page_keys={'index.html':'home','Pages/professional.html':'professional','Pages/business.html':'business','Pages/projects.html':'projects','Pages/articles.html':None,'Pages/contact.html':'contact','Pages/privacy.html':'privacy','Pages/security.html':'security','Pages/terms.html':'terms','Pages/card-personal.html':'card-personal','Pages/card-consultancy.html':'card-consultancy','Pages/cv.html':'cv'}
    for fp in ROOT.rglob('*.html'):
        if '/admin/' in fp.as_posix(): continue
        doc=BeautifulSoup(fp.read_text(encoding='utf-8'),'html.parser')
        relkey=str(fp.relative_to(ROOT)).replace('\\','/')
        key=managed_page_keys.get(relkey)
        info=pages.get(key,{}) if key else {}
        if info.get('page_title') and doc.find('title'): doc.find('title').string=info['page_title']
        if info.get('meta_description'):
            meta=doc.find('meta',attrs={'name':'description'})
            if meta: meta['content']=info['meta_description']
        if doc.select_one('.brand-name'): doc.select_one('.brand-name').string=site.get('brand_name','Adrian Headley')
        if doc.select_one('.brand-subtle'): doc.select_one('.brand-subtle').string=site.get('brand_subtitle','Portfolio')
        navlabels=site.get('nav',{}) or {}
        navhrefs=['index.html','Pages/professional.html','Pages/business.html','Pages/projects.html','Pages/articles.html','Pages/contact.html']
        navkeys=['home','career','business','projects','articles','contact']
        for link,key in zip(doc.select('.nav .nav-link'),navkeys):
            if key in navlabels: link.string=navlabels[key]
        if doc.select_one('.footer-copyright'): doc.select_one('.footer-copyright').string=site.get('footer_text','© 2025–2026 Adrian Headley')
        fp.write_text('<!DOCTYPE html>\n'+re.sub(r'^(?:<!DOCTYPE html>\s*)+','',str(doc),flags=re.I),encoding='utf-8')

    # home
    fp=ROOT/'index.html'; s=BeautifulSoup(fp.read_text(encoding='utf-8'),'html.parser'); h=pages.get('home',{})
    if s.select_one('.hero .eyebrow'): s.select_one('.hero .eyebrow').string=h.get('hero_eyebrow','')
    if s.select_one('.hero-title'):
        el=s.select_one('.hero-title'); el.clear(); hero_title=h.get('hero_title','I’m Adrian Headley')
        if 'Adrian Headley' in hero_title:
            before,after=hero_title.split('Adrian Headley',1);
            if before: el.append(before)
            sp=s.new_tag('span',attrs={'class':'highlight'}); sp.string='Adrian Headley'; el.append(sp)
            if after: el.append(after)
        else:
            el.string=hero_title
    if s.select_one('.hero-subtitle'):
        el=s.select_one('.hero-subtitle'); el.clear(); el.append(h.get('hero_subtitle','')); el.append(s.new_tag('br')); el.append(h.get('hero_supporting_text',''))
    if s.select_one('#featured-work-title'): s.select_one('#featured-work-title').string=h.get('featured_heading','Featured work'); s.select_one('.home-featured-work .section-header p').string=h.get('featured_intro','')
    fc=s.select_one('.home-featured-grid');
    if fc:
        fc.clear()
        for p in projects:
            if not p.get('featured_on_home',False): continue
            a=s.new_tag('a',attrs={'class':'home-featured-card','href':p.get('link') or f"Pages/projects.html?project={p.get('slug','')}"});
            if str(p.get('link','')).startswith(('http://','https://')): a['target']='_blank'; a['rel']='noopener noreferrer'
            im=s.new_tag('img',attrs={'alt':'','aria-hidden':'true','class':'projects-card-logo-image','decoding':'async','draggable':'false','loading':'lazy','src':asset_ref(p.get('logo',''), '')}); a.append(im)
            c=s.new_tag('span',attrs={'class':'home-featured-card-content'}); st=s.new_tag('strong'); st.string=p.get('title',''); c.append(st); ds=s.new_tag('span'); ds.string=p.get('summary',''); c.append(ds); lk=s.new_tag('span',attrs={'class':'home-card-link'}); lk.append('View project '); ar=s.new_tag('span',attrs={'aria-hidden':'true'}); ar.string='→'; lk.append(ar); c.append(lk); a.append(c); fc.append(a)
    if articles:
        ordered=[a for _c,its in group_articles(articles, category_order(pages)) for a in its]; a=next((x for x in ordered if x.get('featured') is True), ordered[0]); el=s.select_one('#latest-article-title'); el.string=h.get('latest_heading') or a.get('title',''); intro=s.select_one('.home-latest-copy > p:nth-of-type(2)'); intro.string=h.get('latest_intro') or a.get('subtitle') or a.get('teaser',''); book=s.select_one('.home-latest-book'); book['href']=f"Pages/articles/{a.get('slug','')}.html"; book.attrs.pop('data-book-id',None); book['aria-label']=f"Open {a.get('title','')}"; cover=book.select_one('.article-book-cover'); cover.clear()
        if a.get('cover_image'):
            cover.append(s.new_tag('img',attrs={'class':'article-book-image','src':asset_ref(a.get('cover_image'), 'Pages'),'alt':a.get('title',''),'loading':'lazy'}))
        else:
            kk=s.new_tag('span',attrs={'class':'article-book-kicker'}); kk.string='Adrian Headley'; cover.append(kk); rr=s.new_tag('span',attrs={'class':'article-book-rule','aria-hidden':'true'}); cover.append(rr); tt=s.new_tag('span',attrs={'class':'article-book-title'}); tt.string=a.get('title',''); cover.append(tt); sst=s.new_tag('span',attrs={'class':'article-book-subtitle'}); sst.string=a.get('subtitle',''); cover.append(sst)
    if s.select_one('.home-summary-inner > p'): s.select_one('.home-summary-inner > p').string=h.get('linkedin_text','')
    fp.write_text('<!DOCTYPE html>\n'+re.sub(r'^(?:<!DOCTYPE html>\s*)+','',str(s),flags=re.I),encoding='utf-8')
    # articles index
    fp=ROOT/'Pages/articles.html'; s=BeautifulSoup(fp.read_text(encoding='utf-8'),'html.parser'); ap=pages.get('articles',{}); s.select_one('.articles-heading p').string=ap.get('intro') or 'Browse the latest articles. Open any cover to read the full article.'
    if ap.get('heading') and s.select_one('.articles-heading h1'): s.select_one('.articles-heading h1').string=ap['heading']
    if ap.get('page_title') and s.find('title'): s.find('title').string=ap['page_title'];
    for meta in s.find_all('meta', attrs={'name':'description'}): meta['content']='Read articles by Adrian Headley on business, technology, website performance, projects and professional interests.'
    wrap=s.select_one('.article-categories'); wrap.clear(); cats={}
    for cat,items in group_articles(articles, category_order(pages)):
        sec=s.new_tag('section',attrs={'class':'article-category-section','aria-labelledby':f"cat-{slugify(cat)}"}); h2=s.new_tag('h2',attrs={'class':'article-category-title','id':f"cat-{slugify(cat)}"}); h2.string=cat; sec.append(h2); lib=s.new_tag('div',attrs={'class':'book-library','aria-label':cat})
        for a in items:
            link=s.new_tag('a',attrs={'class':'article-book','href':f"articles/{a.get('slug','')}.html"}); cover=s.new_tag('span',attrs={'class':'article-book-cover'});
            if a.get('cover_image'):
                cover.append(s.new_tag('img',attrs={'class':'article-book-image','src':asset_ref(a.get('cover_image'), 'Pages'),'alt':a.get('title',''),'loading':'lazy'}))
            else:
                k=s.new_tag('span',attrs={'class':'article-book-kicker'}); k.string='Adrian Headley'; cover.append(k); r=s.new_tag('span',attrs={'class':'article-book-rule','aria-hidden':'true'}); cover.append(r); t=s.new_tag('span',attrs={'class':'article-book-title'}); t.string=a.get('title',''); cover.append(t); st=s.new_tag('span',attrs={'class':'article-book-subtitle'}); st.string=a.get('subtitle',''); cover.append(st)
            link.append(cover); lib.append(link)
        sec.append(lib); wrap.append(sec)
    old=s.select_one('.article-reader-backdrop');
    if old: old.decompose()
    fp.write_text('<!DOCTYPE html>\n'+re.sub(r'^(?:<!DOCTYPE html>\s*)+','',str(s),flags=re.I),encoding='utf-8')
    # projects
    fp=ROOT/'Pages/projects.html'; s=BeautifulSoup(fp.read_text(encoding='utf-8'),'html.parser'); pinfo=pages.get('projects',{}); s.select_one('#main-projects .section-header h1').string=pinfo.get('heading','Projects'); s.select_one('#main-projects .section-header p').string=pinfo.get('intro',''); grid=s.select_one('.projects-feature-grid'); grid.clear()
    for p in projects:
        art=s.new_tag('article',attrs={'class':'business-card projects-card projects-card-case-study','data-project-case-study':p.get('slug',''),'id':p.get('slug',''),'role':'button','tabindex':'0','aria-label':f"Open {p.get('title','')} project case study"});
        if p.get('logo'): art.append(s.new_tag('img',attrs={'alt':f"{p.get('title','')} logo",'class':'projects-card-logo-image','decoding':'async','draggable':'false','src':asset_ref(p.get('logo'), 'Pages')}))
        h2=s.new_tag('h2',attrs={'class':'projects-card-title'}); h2.string=p.get('title',''); art.append(h2); pp=s.new_tag('p'); pp.string=p.get('summary',''); art.append(pp); ul=s.new_tag('ul',attrs={'class':'business-points'}); [ul.append(s.new_tag('li')) for _ in []]
        for q in p.get('points',[]): li=s.new_tag('li'); li.string=q; ul.append(li)
        art.append(ul); hint=s.new_tag('span',attrs={'aria-hidden':'true','class':'project-card-hint'}); hint.string='View case study →'; art.append(hint); act=s.new_tag('div',attrs={'class':'business-actions business-actions-centered'});
        if p.get('link'):
            a=s.new_tag('a',attrs={'class':'btn primary-btn project-live-link','href':p['link']});
            if str(p['link']).startswith(('http://','https://')): a['target']='_blank'; a['rel']='noopener noreferrer'
            a.string=p.get('link_label') or f"Visit {p.get('title','')}"; act.append(a)
        art.append(act); grid.append(art)
    fp.write_text('<!DOCTYPE html>\n'+re.sub(r'^(?:<!DOCTYPE html>\s*)+','',str(s),flags=re.I),encoding='utf-8')
    # professional
    fp=ROOT/'Pages/professional.html'; s=BeautifulSoup(fp.read_text(encoding='utf-8'),'html.parser'); pinfo=pages.get('professional',{}); s.select_one('#main-professional .section-header h1').string=pinfo.get('heading','Career & experience'); s.select_one('#main-professional .section-header p').string=pinfo.get('intro',''); tl=s.select_one('#career-timeline'); tl.clear()
    for c in career:
        a=s.new_tag('article',attrs={'class':'timeline-item'+(' is-current' if 'Present' in c.get('period','') else '')}); a.append(s.new_tag('span',attrs={'class':'timeline-dot','aria-hidden':'true'})); wrap=s.new_tag('div',attrs={'class':'timeline-content'}); h3=s.new_tag('h3',attrs={'class':'timeline-role'}); h3.string=c.get('role',''); wrap.append(h3); m=s.new_tag('div',attrs={'class':'timeline-meta'}); m.string=c.get('period',''); wrap.append(m); p=s.new_tag('p',attrs={'class':'timeline-description'}); p.string=c.get('description',''); wrap.append(p); tags=s.new_tag('div',attrs={'class':'timeline-tags'});
        for t in c.get('tags',[]): sp=s.new_tag('span',attrs={'class':'tag'}); sp.string=t; tags.append(sp)
        wrap.append(tags); a.append(wrap); tl.append(a)
    scroll=s.select_one('#badgeBrowserScroll'); scroll.clear(); groups={}
    for b in badges: groups.setdefault(b.get('category','Other'),[]).append(b)
    sel=s.select_one('#badgeCategory'); sel.clear(); op=s.new_tag('option',attrs={'value':'all'}); op.string='All categories'; sel.append(op)
    for cat,items in groups.items():
        op=s.new_tag('option',attrs={'value':cat}); op.string=cat; sel.append(op); group=s.new_tag('div',attrs={'class':'badge-rail__group','data-badge-category':cat}); hd=s.new_tag('div',attrs={'class':'badge-rail__h'}); hd.string=cat; group.append(hd); grid=s.new_tag('div',attrs={'class':'badge-rail__grid'})
        for b in sorted(items,key=lambda x:int(x.get('position',999))):
            if b.get('destination_type')=='pdf': node=s.new_tag('button',attrs={'class':'badge-link badge-link--pdf','data-pdf':b.get('destination_url',''),'data-title':b.get('title',''),'title':b.get('title',''),'type':'button'})
            else: node=s.new_tag('a',attrs={'class':'badge-link','href':b.get('destination_url',''),'target':'_blank','rel':'noopener noreferrer','title':b.get('title','')})
            node.append(s.new_tag('img',attrs={'alt':f"{b.get('title','')} badge",'decoding':'async','loading':'lazy','src':asset_ref(b.get('image',''), 'Pages')})); grid.append(node)
        group.append(grid); scroll.append(group)
    fp.write_text('<!DOCTYPE html>\n'+re.sub(r'^(?:<!DOCTYPE html>\s*)+','',str(s),flags=re.I),encoding='utf-8')
    # business
    fp=ROOT/'Pages/business.html'; s=BeautifulSoup(fp.read_text(encoding='utf-8'),'html.parser'); bi=pages.get('business',{}); s.select_one('.business-hero-copy .business-gold-eyebrow').string=bi.get('hero_eyebrow',''); s.select_one('.business-hero-copy h1').string=bi.get('hero_heading',''); s.select_one('.business-hero-copy p:nth-of-type(2)').string=bi.get('hero_paragraph_1',''); s.select_one('.business-hero-copy p:nth-of-type(3)').string=bi.get('hero_paragraph_2',''); s.select_one('#services .business-gold-eyebrow').string=bi.get('services_eyebrow',''); s.select_one('#services h2').string=bi.get('services_heading',''); s.select_one('#services .business-modern-heading > p:last-child').string=bi.get('services_intro','')
    s.select_one('#approach .business-gold-eyebrow').string=bi.get('process_eyebrow',''); s.select_one('#approach h2').string=bi.get('process_heading','')
    s.select_one('#digital-card .business-gold-eyebrow').string=bi.get('card_eyebrow',''); s.select_one('#digital-card .business-card-feature-copy h2').string=bi.get('card_heading',''); s.select_one('#digital-card .business-card-feature-copy p').string=bi.get('card_text',''); s.select_one('.business-contact-strip .business-gold-eyebrow').string=bi.get('cta_eyebrow',''); s.select_one('.business-contact-strip h2').string=bi.get('cta_heading',''); s.select_one('.business-contact-strip p:last-child').string=bi.get('cta_text',''); fp.write_text('<!DOCTYPE html>\n'+re.sub(r'^(?:<!DOCTYPE html>\s*)+','',str(s),flags=re.I),encoding='utf-8')
    # contact
    fp=ROOT/'Pages/contact.html'; s=BeautifulSoup(fp.read_text(encoding='utf-8'),'html.parser'); ci=pages.get('contact',{});
    for sel,key in [('.contact-page-eyebrow','eyebrow'),('.contact-page-header h1','heading'),('.contact-page-header > p:last-child','intro'),('.contact-form-heading h2','form_heading'),('.contact-form-heading p','form_intro'),('.form-hint','form_hint'),('.contact-card-eyebrow','card_eyebrow'),('.contact-card-copy h2','card_title'),('.contact-card-copy p','card_text')]:
        if s.select_one(sel): s.select_one(sel).string=ci.get(key,'')
    fp.write_text('<!DOCTYPE html>\n'+re.sub(r'^(?:<!DOCTYPE html>\s*)+','',str(s),flags=re.I),encoding='utf-8')
    # legal
    for name in ('privacy','security','terms'):
        fp=ROOT/f'Pages/{name}.html'; s=BeautifulSoup(fp.read_text(encoding='utf-8'),'html.parser'); pi=pages.get(name,{})
        if s.select_one('.policy-eyebrow'): s.select_one('.policy-eyebrow').string=pi.get('eyebrow','')
        if s.select_one('.policy-header h1'): s.select_one('.policy-header h1').string=pi.get('heading','')
        if s.select_one('.policy-lead'): s.select_one('.policy-lead').string=pi.get('lead','')
        cont=s.select_one('.policy-content'); frag=BeautifulSoup(render(pi.get('body','')),'html.parser'); cont.clear(); sec=None
        for child in list(frag.contents):
            if isinstance(child,Tag) and child.name=='h2':
                if sec: cont.append(sec)
                sec=s.new_tag('section',attrs={'class':'policy-section'}); sec.append(child)
            else:
                if sec is None: sec=s.new_tag('section',attrs={'class':'policy-section'})
                sec.append(child)
        if sec: cont.append(sec)
        fp.write_text('<!DOCTYPE html>\n'+re.sub(r'^(?:<!DOCTYPE html>\s*)+','',str(s),flags=re.I),encoding='utf-8')
    # digital cards and CV
    for filename,key in [('Pages/card-personal.html','card-personal'),('Pages/card-consultancy.html','card-consultancy')]:
        fp=ROOT/filename; s=BeautifulSoup(fp.read_text(encoding='utf-8'),'html.parser'); info=pages.get(key,{})
        if s.select_one('.digital-card-intro h1'): s.select_one('.digital-card-intro h1').string=info.get('heading','')
        if s.select_one('.digital-card-intro p'): s.select_one('.digital-card-intro p').string=info.get('intro','')
        imgs=s.select('.digital-card-face img')
        vals=[('front_image','front_alt'),('back_image','back_alt')]
        for im,(src_key,alt_key) in zip(imgs,vals):
            if info.get(src_key): im['src']=asset_ref(info.get(src_key), 'Pages')
            if info.get(alt_key): im['alt']=info.get(alt_key)
        acts=s.select('.digital-card-actions a')
        for a,(url_key,label_key) in zip(acts,[('email_url','email_label'),('website_url','website_label')]):
            if info.get(url_key): a['href']=info.get(url_key)
            if info.get(label_key): a.string=info.get(label_key)
        sw=s.select_one('.digital-card-switch')
        if sw:
            sw.clear(); sw.append(info.get('switch_text',''))
            link=s.new_tag('a',href=info.get('switch_link_url') or ('card-consultancy.html' if key=='card-personal' else 'card-personal.html')); link.string=info.get('switch_link_label',''); sw.append(' '); sw.append(link); sw.append('.')
        fp.write_text('<!DOCTYPE html>\n'+re.sub(r'^(?:<!DOCTYPE html>\s*)+','',str(s),flags=re.I),encoding='utf-8')
    fp=ROOT/'Pages/cv.html'; s=BeautifulSoup(fp.read_text(encoding='utf-8'),'html.parser'); info=pages.get('cv',{})
    if s.find('title'): s.find('title').string=info.get('page_title','CV | Adrian Headley')
    frame=s.find('iframe')
    if frame and info.get('pdf_path'): frame['src']=asset_ref(info.get('pdf_path'), 'Pages')
    if frame and info.get('title'): frame['title']=info.get('title')
    fp.write_text('<!DOCTYPE html>\n'+re.sub(r'^(?:<!DOCTYPE html>\s*)+','',str(s),flags=re.I),encoding='utf-8')
    apply_page_extras(pages, site)
    # article detail pages
    base=fix_article_template()
    outdir=ROOT/'Pages/articles'; outdir.mkdir(exist_ok=True)
    for a in articles:
        page=BeautifulSoup(str(base),'html.parser')
        main=page.find('main'); main.clear()
        sec=page.new_tag('section',attrs={'class':'section article-detail-page'})

        # Place navigation outside the padded section so it can sit exactly at
        # the viewport edge, independent of the article content width.
        utility=page.new_tag('div',attrs={'class':'article-detail-utility article-detail-utility-edge'})
        back=page.new_tag('a',attrs={'class':'article-detail-back','href':'../articles.html','aria-label':'Back to articles'})
        back.append(page.new_tag('span',attrs={'aria-hidden':'true','class':'article-back-arrow'}))
        back.append('Back to articles')
        utility.append(back)
        main.append(utility)

        hdr=page.new_tag('header',attrs={'class':'article-detail-header'})
        kicker=page.new_tag('div',attrs={'class':'article-detail-kicker'})
        kicker.string=a.get('category','Article')
        hdr.append(kicker)
        h1=page.new_tag('h1'); h1.string=a.get('title',''); hdr.append(h1)
        subtitle=a.get('subtitle','')
        if subtitle:
            sub=page.new_tag('p',attrs={'class':'article-detail-subtitle'}); sub.string=subtitle; hdr.append(sub)
        byline=page.new_tag('p',attrs={'class':'article-detail-byline'})
        byline.append('By Adrian Headley')
        hdr.append(byline)
        sec.append(hdr)

        body_md=a.get('body','')
        word_count=len(re.findall(r"\b[\w’'-]+\b", re.sub(r'[`*_#>\[\]()]',' ',body_md)))
        minutes=max(1,round(word_count/220))

        image_value=a.get('article_image') or a.get('cover_image')
        has_image=bool(image_value)
        layout=page.new_tag('div',attrs={'class':'article-detail-layout'+(' has-article-image' if has_image else ' no-article-image')})

        rail=page.new_tag('aside',attrs={'class':'article-detail-rail','aria-label':'Article information'})
        if a.get('date'):
            meta_block=page.new_tag('div',attrs={'class':'article-meta-block'})
            label=page.new_tag('span',attrs={'class':'article-meta-label'}); label.string='Published'; meta_block.append(label)
            date=page.new_tag('time',attrs={'class':'article-meta-value'}); date.string=str(a.get('date')); meta_block.append(date)
            rail.append(meta_block)
        meta_block=page.new_tag('div',attrs={'class':'article-meta-block'})
        label=page.new_tag('span',attrs={'class':'article-meta-label'}); label.string='Reading time'; meta_block.append(label)
        rt=page.new_tag('span',attrs={'class':'article-meta-value'}); rt.string=f'{minutes} min read'; meta_block.append(rt)
        rail.append(meta_block)
        share=page.new_tag('button',attrs={'type':'button','class':'article-share-button','data-share-url':f"https://www.adrianheadley.com/Pages/articles/{a.get('slug','')}.html",'data-share-title':a.get('title',''),'aria-label':f"Share {a.get('title','')}"})
        svg=page.new_tag('svg',attrs={'viewBox':'0 0 24 24','aria-hidden':'true','focusable':'false'})
        path1=page.new_tag('path',attrs={'d':'M12 16V4m0 0 4.5 4.5M12 4 7.5 8.5'})
        path2=page.new_tag('path',attrs={'d':'M5 13v5.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V13'})
        svg.append(path1); svg.append(path2); share.append(svg)
        span=page.new_tag('span'); span.string='Share'; share.append(span); rail.append(share)
        layout.append(rail)

        body=page.new_tag('article',attrs={'class':'article-detail-body'})
        frag=BeautifulSoup(render(body_md),'html.parser')
        for n in list(frag.contents): body.append(n)
        layout.append(body)

        if image_value:
            visual=page.new_tag('aside',attrs={'class':'article-detail-visual','aria-label':'Article image'})
            figure=page.new_tag('figure',attrs={'class':'article-detail-hero'})
            img=page.new_tag('img',attrs={'src':asset_ref(image_value, 'Pages/articles'),'alt':a.get('title',''),'loading':'eager'})
            figure.append(img); visual.append(figure)
            layout.append(visual)
        else:
            layout.append(page.new_tag('aside',attrs={'class':'article-detail-visual article-detail-visual-empty','aria-hidden':'true'}))

        sec.append(layout)
        main.append(sec)
        old=page.select_one('.article-reader-backdrop')
        if old: old.decompose()
        if page.find('title'): page.find('title').string=f"{a.get('title','')} | Adrian Headley"
        desc=page.find('meta',attrs={'name':'description'})
        if desc: desc['content']=a.get('seo_description') or a.get('subtitle') or ''
        canon=page.find('link',attrs={'rel':'canonical'})
        if canon: canon['href']=f"https://www.adrianheadley.com/Pages/articles/{a.get('slug','')}.html"
        for attrs,val in [({'property':'og:title'},a.get('title','')),({'property':'og:description'},a.get('seo_description') or a.get('subtitle') or ''),({'property':'og:url'},f"https://www.adrianheadley.com/Pages/articles/{a.get('slug','')}.html"),({'name':'twitter:title'},a.get('title','')),({'name':'twitter:description'},a.get('seo_description') or a.get('subtitle') or '')]:
            m=page.find('meta',attrs=attrs)
            if m: m['content']=val
        # Remove accidental duplicate doctypes from repeated generations.
        import page_extras; page_extras.site_wide(page, pages.get('site',{}) or {}, asset_ref, 'Pages/articles')
        rendered=str(page)
        rendered=re.sub(r'^(?:<!DOCTYPE html>\s*)+','',rendered,flags=re.I)
        pagepath=outdir/f"{a.get('slug','')}.html"; pagepath.write_text('<!DOCTYPE html>\n'+rendered,encoding='utf-8')
    # Keep source article output directory clean. Remove old generated pages for unpublished/deleted articles.
    valid={a.get('slug') for a in articles}
    for p in outdir.glob('*.html'):
        if p.stem not in valid: p.unlink()
    # editable images, links, buttons, footer and brand logo (runs last, adjusts finished pages)
    import page_extras
    page_extras.apply(ROOT, pages, asset_ref)

if __name__=='__main__': main()
