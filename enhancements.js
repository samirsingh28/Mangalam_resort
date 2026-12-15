(() => {
  const reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;
  const nav=document.getElementById('siteNav'), links=document.getElementById('navLinks'), toggle=document.getElementById('menuToggle');
  const stay=document.getElementById('stay'), celebrations=document.getElementById('celebrations');
  if(stay&&celebrations) celebrations.parentNode.insertBefore(stay,celebrations);
  const experiences=document.getElementById('experiences');
  if(experiences&&celebrations) celebrations.parentNode.insertBefore(experiences,celebrations);
  addEventListener('load',()=>setTimeout(()=>document.getElementById('preloader')?.classList.add('done'),reduce?0:700));
  addEventListener('scroll',()=>nav?.classList.toggle('scrolled',scrollY>45),{passive:true});
  const setMenu=(open)=>{links?.classList.toggle('open',open);toggle?.classList.toggle('is-open',open);toggle?.setAttribute('aria-expanded',String(open));toggle?.setAttribute('aria-label',open?'Close menu':'Open menu');};
  toggle?.addEventListener('click',()=>setMenu(!links.classList.contains('open')));
  links?.querySelectorAll('a').forEach(a=>a.addEventListener('click',()=>setMenu(false)));
  const observer=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('in');observer.unobserve(e.target)}}),{threshold:.1});document.querySelectorAll('.manifesto,.heritage-strip,.stay-editorial,.experience-editorial,.celebrations,.pool-story,.journal,.quote,.reserve,.contact').forEach(e=>observer.observe(e));
  const lightbox=document.getElementById('lightbox'), lightImage=document.getElementById('lightboxImage');document.querySelectorAll('.mosaic-item').forEach(item=>item.addEventListener('click',()=>{lightImage.src=item.dataset.full;lightImage.alt=item.querySelector('img').alt;lightbox.classList.add('open');document.body.style.overflow='hidden'}));const close=()=>{lightbox.classList.remove('open');document.body.style.overflow=''};document.getElementById('lightboxClose')?.addEventListener('click',close);lightbox?.addEventListener('click',e=>{if(e.target===lightbox)close()});document.addEventListener('keydown',e=>{if(e.key==='Escape')close()});
  if(!reduce)document.querySelectorAll('.gold-button,.line-link,.nav-book').forEach(btn=>btn.addEventListener('pointermove',e=>{const r=btn.getBoundingClientRect();btn.style.transform=`translate(${(e.clientX-r.left-r.width/2)*.1}px,${(e.clientY-r.top-r.height/2)*.1}px)`}).addEventListener('pointerleave',e=>e.currentTarget.style.transform=''));
  const form=document.getElementById('enquiryForm');form?.addEventListener('submit',async e=>{e.preventDefault();const button=form.querySelector('button'),status=document.getElementById('formStatus');button.disabled=true;status.textContent='Sending your enquiry…';try{const response=await fetch('/api/enquiries',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(form)))});if(!response.ok)throw new Error();form.reset();status.textContent='Thank you — we’ll be in touch shortly on 97710 09107.'}catch{status.textContent='Please try again or WhatsApp us on 97710 09107.'}finally{button.disabled=false}});
})();
