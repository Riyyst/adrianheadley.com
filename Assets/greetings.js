(function () {
  'use strict';
  const titles = {
    new_year: 'Happy New Year!',
    easter: 'Happy Easter!',
    halloween: 'Happy Halloween!',
    christmas: 'Merry Christmas!'
  };
  const anchor = document.currentScript;
  const site = window.AHContent?.site || {};
  const presets = {
    launch: ['New project', 'reveal', '#123b70', '#ffffff'],
    update: ['Website update', 'gradient', '#1649aa', '#ffffff'],
    article: ['New article', 'book', '#162f59', '#ffffff'],
    achievement: ['Professional achievement', 'stars', '#192843', '#ffe3a0'],
    availability: ['Open to new opportunities', 'fade', '#105953', '#ffffff'],
    business: ['AH Consultancy', 'gold', '#25221c', '#ffe0a0'],
    maintenance: ['Planned maintenance', 'none', '#fff1cf', '#523810'],
    notice: ['Important notice', 'none', '#84263a', '#ffffff'],
    remembrance: ['We will remember them', 'poppies', '#1b2029', '#fffaf4'],
    custom: ['', 'none', '#1d4ed8', '#ffffff']
  };
  const text = value => typeof value === 'string' ? value.trim() : '';
  const today = new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/London',year:'numeric',month:'2-digit',day:'2-digit'});
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  let current, active;
  function reduced(){
    if(motion.matches || document.body.classList.contains('reduce-motion')) return true;
    try { if(document.cookie.split('; ').includes('ah-motion=reduce')) return true; } catch {}
    try { return localStorage.getItem('ah-motion')==='reduce'; } catch { return false; }
  }
  function render(force=false){
    const day=today.format(new Date());
    const item=(Array.isArray(site.announcements)?site.announcements:[]).find(a=>
      a?.enabled===true && Object.hasOwn(presets,a.kind) &&
      (a.kind!=='custom'||text(a.heading)||text(a.message)) &&
      (!a.start || a.start<=day) && (!a.end || day<=a.end));
    const season=Object.keys(titles).find(key=>site.greetings?.[key]===true);
    if(!force && active===(item||season)) return;
    active=item||season;
    current?.remove();
    if(!active) return;
    const banner=document.createElement('aside');
    current=banner;
    anchor.before(banner);
    const still=reduced() || !banner.animate;
    if(item){
      const [heading,animation,bg,fg]=presets[item.kind];
      const effect=item.effect && item.effect!=='auto' ? item.effect : animation;
      banner.className='home-notice';
      banner.dataset.effect=effect;
      banner.dataset.kind=item.kind;
      banner.classList.toggle('still',still);
      const colour=(value,fallback)=>/^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i.test(value)?value:fallback;
      banner.style.setProperty('--notice-bg',colour(item.background,bg));
      banner.style.setProperty('--notice-fg',colour(item.foreground,fg));
      const row=document.createElement('div');
      row.className='notice-row';
      const copy=document.createElement('div');
      copy.className='notice-copy';
      for(const [tag,value] of [['strong',text(item.heading)||heading],['p',text(item.message)]]){
        if(!value) continue;
        const node=document.createElement(tag);
        node.textContent=value;
        copy.append(node);
      }
      row.append(copy);
      if(text(item.url)&&text(item.button)){
        try{
          const path=text(item.url);
          const link=new URL(path,document.baseURI);
          const local=location.protocol==='file:' && !/^[a-z]+:|^[\\/]{2}/i.test(path);
          if(['http:','https:'].includes(link.protocol) || (local && link.protocol==='file:')){
            const a=document.createElement('a');
            a.href=link.href;
            a.textContent=text(item.button);
            row.append(a);
          }
        }catch{}
      }
      const art=document.createElement('span');
      art.className='notice-art';
      art.setAttribute('aria-hidden','true');
      // Only fixed artwork enters the markup. Editor text uses textContent.
      if(effect==='book') art.innerHTML='<i></i><i></i><i></i>';
      if(effect==='stars'||effect==='poppies') art.innerHTML='<i></i><i></i><i></i>';
      if(art.childElementCount) row.prepend(art);
      banner.append(row);
      return;
    }
    banner.className='seasonal-greeting';
    banner.dataset.season=season;
    const title=document.createElement('strong');
    title.textContent=titles[season];
    banner.append(title);
  const repeat = (n, fn) => Array.from({length:n}, (_,i) => fn(i)).join('');
  const star = '<path fill="#ffda86" d="M0 -7 1.8 -2 7 -2 3 1 4 6 0 3 -4 6 -3 1 -7 -2 -1.8 -2Z"/>';
  const sparkle = '<path fill="currentColor" d="M0 -5Q.4 -.5 4 0Q.4 .5 0 5Q-.4 .5 -4 0Q-.4 -.5 0 -5Z"/>';
  function fireworks(){
    return [[44,48,38,'#ffd58a'],[127,37,30,'#92deff'],[93,70,23,'#ffabbc']].map(([x,y,r,c])=>
      `<g transform="translate(${x} ${y})"><g class="burst" style="transform-origin:center" stroke="${c}" stroke-linecap="round">
      ${repeat(18,i=>`<g transform="rotate(${i*20})"><path d="M0 -6V-${r*(i%2?.55:.8)}" stroke-width="1.5"/><circle cy="-${r*(i%2?.72:1)}" r="1.15" fill="${c}"/></g>`)}</g></g>`).join('');
  }
  function easter(){
    return `<g class="palm"><path d="M9 98Q30 41 110 13" fill="none" stroke="#306e50" stroke-width="2"/>
      ${repeat(10,i=>`<g transform="translate(${14+i*8} ${87-i*12+i*i*.53}) rotate(${-63+i*5})">
      <path fill="#428462" d="M0 0Q12 -17 32 -19Q20 -6 0 0"/><path fill="#68a05e" d="M0 0Q13 3 29 18Q9 16 0 0"/></g>`)}</g>
      <g class="dove" stroke="#6f9a96" stroke-linejoin="round" fill="white">
      <path d="M106 64Q109 36 135 13Q138 44 124 61" fill="#d5ebe7"/>
      <path d="M76 72L44 69L58 80L54 91L87 80Q116 85 135 61Q143 53 151 53Q148 36 134 43L119 53Q96 53 76 72Z"/>
      <path class="wing" d="M118 63Q105 33 65 14Q67 29 78 39L66 33Q74 48 85 51L75 49Q83 64 103 67"/>
      <circle cx="144" cy="47" r="1.7" fill="#16394d"/><path d="M151 48L159 51L151 53" fill="#cc903d" stroke="none"/></g>`;
  }
  function halloween(){
    return `<g class="web" stroke="#d6c8ec" stroke-width="1.2" fill="none" opacity=".8" style="transform-origin:top left">
      ${repeat(6,i=>`<path d="M0 0L${112*Math.cos(i*.314)} ${112*Math.sin(i*.314)}"/>`)}
      ${repeat(5,i=>`<path d="M${20+i*19} 0${repeat(5,j=>{const r=20+i*19;return `Q${r*.85*Math.cos((j+.5)*.314)} ${r*.85*Math.sin((j+.5)*.314)} ${r*Math.cos((j+1)*.314)} ${r*Math.sin((j+1)*.314)}`})}"/>`)}</g>
      <g class="spider" stroke="#f3b35e" stroke-width="2" fill="#160f20"><path d="M127 -90V56" stroke="#ddd2ee" stroke-width="1"/>
      ${repeat(2,i=>`<path transform="translate(127 66) scale(${i?-1:1} 1)" d="M8 -5L17 -16L25 -9M9 0L23 -6L30 2M10 4L20 7L25 16M6 8L13 15L13 23" fill="none"/>`)}
      <ellipse cx="127" cy="65" rx="12" ry="14"/><circle cx="123" cy="69" r="1.6"/><circle cx="131" cy="69" r="1.6"/></g>`;
  }
  function christmas(){
    return `<g class="tree"><path fill="#bc7950" d="M75 72H87V93H75Z"/>
      ${repeat(3,i=>`<path fill="${['#298364','#389c73','#53b38b'][i]}" d="M81 ${34-i*10}L${37+i*10} ${82-i*19}Q81 ${93-i*19} ${125-i*10} ${82-i*19}Z"/>`)}
      <g transform="translate(81 13)">${star}</g>
      <path d="M65 42Q81 49 94 35M56 60Q83 69 104 54M49 77Q78 86 114 72" stroke="#f7d58c" stroke-width="2" fill="none"/>
      ${repeat(7,i=>`<circle cx="${[78,92,71,89,56,98,78][i]}" cy="${[32,47,54,69,72,77,74][i]}" r="3.1" fill="${i%2?'#ffd470':'#e9474f'}"/>`)}</g>
      ${[29,106,137].map((x,i)=>`<g transform="translate(${x} 92) scale(${[.76,1,.66][i]})"><g class="gift">
      <path fill="${i===2?'#f2b65b':'#d53947'}" d="M0 0V-30H34V0Z"/><path fill="#ffdf97" d="M14 0V-30H20V0ZM-2 -28H36V-23H-2Z"/>
      <path stroke="#ffdf97" stroke-width="3" fill="none" d="M17 -30C-8 -31 10 -51 17 -30C24 -51 42 -31 17 -30"/></g></g>`).join('')}`;
  }
  const draw = {new_year:fireworks, easter, halloween, christmas}[season];
  const svg = `<svg aria-hidden="true" viewBox="0 0 180 100">${draw()}${season==='new_year'||season==='christmas'?repeat(8,i=>`<g transform="translate(${12+i*22} ${9+(i*37)%79})"><g class="spark">${sparkle}</g></g>`):''}</svg>`;
  banner.insertAdjacentHTML('afterbegin',svg);
  banner.insertAdjacentHTML('beforeend',svg);

  if (still) return;
  const play = (name, frames, duration, gap=170) => {
    banner.querySelectorAll('.'+name).forEach((el,i)=>el.animate(frames,{
      duration, delay:i*gap, easing:'ease-out',fill:'backwards'
    }));
  };
  play('burst',[
    {transform:'translateY(32px) scale(.02)',opacity:0},
    {transform:'scale(.08)',opacity:1,offset:.18},
    {transform:'scale(1)',opacity:1,offset:.48},
    {transform:'translateY(6px) scale(1.09)',opacity:0,offset:.78},
    {transform:'scale(1)',opacity:1}
  ],1850,440);
  play('spark',[{opacity:0},{opacity:1},{opacity:.15},{opacity:1}],1500,135);
  play('palm',['-38','9','-5','3','0'].map(a=>({transform:`rotate(${a}deg)`})),2850);
  play('dove',[{transform:'translate(-90px,30px)',opacity:0},{transform:'translate(-30px,-7px)',opacity:1},{transform:'none'}],2350);
  play('wing',[0,22,-8,20,-6,18,0].map(a=>({transform:`rotate(${a}deg)`})),2800);
  play('web',[{transform:'scale(.05)'},{transform:'scale(1)'}],950);
  play('spider',[-100,6,-23,3,-9,0].map(y=>({transform:`translateY(${y}px)`})),3250,390);
  play('tree',[{transform:'scale(.1)'},{transform:'scale(1.06)'},{transform:'scale(1)'}],1100);
  play('gift',[-148,0,-18,0,-6,0].map(y=>({transform:`translateY(${y}px)`})),1450,340);
  }
  function stop(){
    current?.classList.add('still');
    current?.getAnimations?.({subtree:true}).forEach(a=>a.cancel());
  }
  motion.addEventListener?.('change',e=>{if(e.matches) stop()});
  document.addEventListener('change',e=>{
    if(e.target.id==='motion-toggle' && e.target.checked) stop();
  });
  window.addEventListener('pageshow',e=>{if(e.persisted) render(true)});
  document.addEventListener('visibilitychange',()=>{if(!document.hidden) render()});
  render();
  if(site.announcements?.some(a=>a.enabled && (a.start||a.end))){
    setInterval(()=>render(),60000);
  }
})();
