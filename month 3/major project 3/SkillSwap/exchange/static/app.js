const menu=document.getElementById('menu');
const drawer=document.getElementById('side-menu');
if(menu && drawer){
  menu.addEventListener('click',()=>{drawer.showModal();menu.setAttribute('aria-expanded','true');});
  document.getElementById('close-menu').addEventListener('click',()=>drawer.close());
  drawer.addEventListener('close',()=>{menu.setAttribute('aria-expanded','false');menu.focus();});
  drawer.addEventListener('click',e=>{if(e.target===drawer){const r=drawer.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)drawer.close();}});
}
const unread=document.getElementById('unread');if(unread){async function poll(){try{let r=await fetch('/notifications/poll/');if(r.ok&&r.headers.get('content-type')?.includes('json')){let d=await r.json();unread.textContent=d.unread;}}catch(e){}}poll();setInterval(poll,5000);}
const data=document.getElementById('chart-data');if(data){let d=JSON.parse(data.textContent);function chart(id,rows,key){let el=document.getElementById(id);if(!rows.length){el.textContent='No session data yet.';return;}let max=Math.max(...rows.map(r=>r.n),1);rows.forEach(r=>{let line=document.createElement('div');line.className='chartrow';let label=document.createElement('div');label.className='chartlabel';let name=document.createElement('span');name.textContent=r[key];let value=document.createElement('b');value.textContent=r.n;label.append(name,value);let track=document.createElement('div');track.className='track';let bar=document.createElement('div');bar.className='bar';bar.style.width=(100*r.n/max)+'%';track.append(bar);line.append(label,track);el.append(line);});}chart('status-chart',d.statuses,'status');chart('skill-chart',d.skills,'name');}
