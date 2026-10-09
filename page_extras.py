"""Extra editable page elements (images, links, button labels, footer/social, brand logo).

Called at the very end of build_site.main(), after every page has been generated, so it only
*adjusts* markup that already exists. A blank value always means "leave the page as it is",
except for social links / donate link, where a blank value removes that link.
"""
from bs4 import BeautifulSoup

def _txt(v):
    return str(v).strip() if v is not None else ''

def _set_text(el, v):
    v = _txt(v)
    if el is not None and v:
        el.string = v

def _set_link(a, url=None, label=None):
    if a is None:
        return
    url, label = _txt(url), _txt(label)
    if label:
        a.string = label
    if url:
        a['href'] = url
        if url.startswith(('http://', 'https://')):
            a['target'] = '_blank'; a['rel'] = 'noopener noreferrer'
        else:
            a.attrs.pop('target', None); a.attrs.pop('rel', None)

def _set_img(img, src, alt, asset_ref, target_dir):
    if img is None:
        return
    if _txt(src):
        img['src'] = asset_ref(_txt(src), target_dir)
    if alt is not None and _txt(alt):
        img['alt'] = _txt(alt)

def site_wide(soup, site, asset_ref, target_dir):
    img = soup.select_one('.brand-mark img')
    _set_img(img, site.get('brand_logo'), site.get('brand_logo_alt'), asset_ref, target_dir)
    social = {'LinkedIn': 'linkedin', 'Facebook': 'facebook', 'X (Twitter)': 'x'}
    for a in soup.select('.footer-social a[aria-label]'):
        key = social.get(a.get('aria-label'))
        if key and key in site:
            url = _txt(site.get(key))
            if url:
                a['href'] = url
            else:
                a.decompose()          # blank = hide this social icon
    for a in soup.select('.footer-policy-links a'):
        href = a.get('href', '')
        if href.startswith('http') or 'buymeacoffee' in href:
            if 'support_url' in site and not _txt(site.get('support_url')):
                a.decompose()
                continue
            _set_link(a, site.get('support_url'), site.get('support_label'))
        elif href.endswith('privacy.html'):
            _set_text(a, site.get('privacy_label'))
        elif href.endswith('security.html'):
            _set_text(a, site.get('security_label'))
        elif href.endswith('terms.html'):
            _set_text(a, site.get('terms_label'))

def _home(soup, h, site, asset_ref):
    _set_img(soup.select_one('.hero-avatar-img'), h.get('hero_image'), h.get('hero_image_alt'), asset_ref, '')
    _set_link(soup.select_one('.home-section-action a'), h.get('featured_button_link'), h.get('featured_button_label'))
    label = _txt(h.get('project_link_label'))
    if label:
        for lk in soup.select('.home-card-link'):
            arrow = lk.find('span')
            lk.clear(); lk.append(label + ' ')
            if arrow is not None:
                lk.append(arrow)
    _set_text(soup.select_one('.home-latest-copy .eyebrow'), h.get('latest_eyebrow'))
    _set_link(soup.select_one('.home-latest-copy a.btn'), h.get('latest_button_link'), h.get('latest_button_label'))
    _set_link(soup.select_one('.home-linkedin-action a'), h.get('linkedin_button_url') or site.get('linkedin'), h.get('linkedin_button_label'))

def _business(soup, b, asset_ref):
    main = soup.find('main')
    if main is None:
        return
    imgs = main.find_all('img')            # template order: logo, card front, card back
    if len(imgs) >= 3:
        _set_img(imgs[0], b.get('logo_image'), b.get('logo_alt'), asset_ref, 'Pages')
        _set_img(imgs[1], b.get('card_front_image'), b.get('card_front_alt'), asset_ref, 'Pages')
        _set_img(imgs[2], b.get('card_back_image'), b.get('card_back_alt'), asset_ref, 'Pages')
    btns = main.select('a.btn')            # template order: hero, digital card, contact strip
    if len(btns) >= 3:
        _set_link(btns[0], b.get('hero_button_url'), b.get('hero_button_label'))
        _set_link(btns[1], b.get('card_button_url'), b.get('card_button_label'))
        _set_link(btns[2], b.get('cta_button_url'), b.get('cta_button_label'))

def _contact(soup, c, asset_ref):
    main = soup.find('main')
    if main is None:
        return
    imgs = main.find_all('img')            # template order: card front, card back
    if len(imgs) >= 2:
        _set_img(imgs[0], c.get('card_front_image'), c.get('card_front_alt'), asset_ref, 'Pages')
        _set_img(imgs[1], c.get('card_back_image'), c.get('card_back_alt'), asset_ref, 'Pages')
    btns = main.select('a.btn')
    if btns:
        _set_link(btns[0], c.get('card_button_url'), c.get('card_button_label'))

def apply(root, pages, asset_ref):
    site = pages.get('site', {}) or {}
    for fp in sorted(root.rglob('*.html')):
        rel = fp.relative_to(root).as_posix()
        if rel.startswith(('admin/', '.venv/', 'Pages/articles/')) or '/.venv/' in rel:
            continue   # article pages are handled while they are generated (keeps SVG attribute case)
        soup = BeautifulSoup(fp.read_text(encoding='utf-8'), 'html.parser')
        target_dir = fp.parent.relative_to(root).as_posix()
        target_dir = '' if target_dir == '.' else target_dir
        site_wide(soup, site, asset_ref, target_dir)
        if rel == 'index.html':
            _home(soup, pages.get('home', {}) or {}, site, asset_ref)
        elif rel == 'Pages/business.html':
            _business(soup, pages.get('business', {}) or {}, asset_ref)
        elif rel == 'Pages/contact.html':
            _contact(soup, pages.get('contact', {}) or {}, asset_ref)
        out = str(soup)
        import re
        out = re.sub(r'^(?:<!DOCTYPE html>\s*)+', '', out, flags=re.I)
        fp.write_text('<!DOCTYPE html>\n' + out, encoding='utf-8')
