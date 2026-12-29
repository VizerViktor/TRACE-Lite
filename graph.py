import networkx as nx
from html import escape
from math import hypot
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from io import BytesIO
from textwrap import wrap

def groups(df):
    g=nx.Graph()
    g.add_edges_from(zip(df.src,df.dst))
    return sorted(nx.connected_components(g),key=lambda s:(-len(s),min(s)))

def neighborhood(df,center,depth):
    nodes={center}
    for _ in range(depth):
        links=df[df.src.isin(nodes)|df.dst.isin(nodes)]
        nodes.update(links.src,links.dst)
    return df[df.src.isin(nodes)&df.dst.isin(nodes)].sort_values('time')

def layout(edges):
    g=nx.DiGraph()
    g.add_edges_from(zip(edges.src,edges.dst))
    if nx.is_directed_acyclic_graph(g):
        layers=list(nx.topological_generations(g))
        if len(layers)<=7 and max(map(len,layers))<=6:
            return {n:(100+800*i/max(1,len(layers)-1),400*(j+1)/(len(layer)+1))
                    for i,layer in enumerate(layers) for j,n in enumerate(sorted(layer))}
    pos=nx.spring_layout(g.to_undirected(),seed=7,iterations=120)
    bounds=[(min(p[i] for p in pos.values()),max(p[i] for p in pos.values())) for i in range(2)]
    return {n:tuple(start+span*((p[i]-lo)/(hi-lo) if hi>lo else .5)
                    for i,((lo,hi),start,span) in enumerate(zip(bounds,[85,50],[830,300]))) for n,p in pos.items()}

def color(s):
    return '#ff637d' if s>=70 else '#ffc271' if s>=40 else '#38deca'

def player(edges,scores,center):
    pos=layout(edges)
    svg=[]
    for i,r in enumerate(edges.itertuples()):
        x,y=pos[r.src]; u,v=pos[r.dst]
        t=escape(f'{r.time:%d.%m %H:%M:%S}  •  {r.id}  •  {r.src} → {r.dst}  •  {r.amount:,} ₸',quote=True)
        svg.append(f'<g class="wire" data-info="{t}"><title>{t}</title><path id="e{i}" d="M{x},{y} L{u},{v}" fill="none" stroke="currentColor" stroke-width="2"/>')
        import math
        a=math.degrees(math.atan2(v-y,u-x))
        svg.append(f'<path transform="translate({x+.64*(u-x)} {y+.64*(v-y)}) rotate({a})" d="M-7 -5 L5 0 L-7 5Z" fill="currentColor"/>')
        if len(edges)<=12:
            svg.append(f'<text x="{(x+u)/2}" y="{(y+v)/2-8}" stroke="#101e30" stroke-width="5" paint-order="stroke" fill="#dae8f7">{r.amount:,} ₸</text>')
        svg.append('</g>')
    for n,(x,y) in pos.items():
        c=color(scores[n])
        svg.append(f'<g transform="translate({x} {y})"><circle r="23" stroke="{c}" stroke-width="{4 if n==center else 1.5}" fill="#12233c"/><text fill="{c}" y="5">{scores[n]}</text><text y="42" fill="white">{escape(n)}</text></g>')
    return """<style>body{margin:0;background:#101e30;color:white;font:14px Arial;border-radius:16px;padding:14px}svg{background:radial-gradient(#253951 1px,transparent 1px) 0 0/18px 18px}text{text-anchor:middle;font:bold 14px Arial}.wire{color:#53809d}.active,.wire:hover{color:#34f6dc;filter:drop-shadow(0 0 4px #129788)}button{background:#35e1ca;color:#071b2b;border:0;border-radius:8px;padding:10px;font-weight:bold;cursor:pointer}input{accent-color:#36ddc9;width:40%;vertical-align:middle}p{font:14px monospace;color:#befaf4}</style>
    <svg viewBox="0 0 1000 410" width="100%" height="335">"""+''.join(svg)+"""<circle id="dot" r="6" fill="#faffff" visibility="hidden"/></svg>
    <button id="go">▶ По времени</button> <input type="range" id="step" min="0" value="0"><span id="count"></span> <button id="reset">Все</button><p id="info">Стрелки показывают направление переводов. Нажмите ▶ для повтора.</p>
    <script>
    const wires=[...document.querySelectorAll('.wire')];let timer,frame;
    step.max=wires.length;
    function stop(){clearInterval(timer);go.textContent='▶ По времени';timer=null}
    function draw(k){cancelAnimationFrame(frame);step.value=k;count.textContent=k+' / '+wires.length;
    wires.forEach((w,i)=>{w.style.opacity=!k||i<k?1:.1;w.classList.toggle('active',i===k-1)});
    info.textContent=k?wires[k-1].dataset.info:'Все операции';dot.setAttribute('visibility',k?'visible':'hidden');
    if(!k)return;let path=document.getElementById('e'+(k-1)),start=performance.now();
    function move(now){let f=Math.min(1,(now-start)/1100),p=path.getPointAtLength(path.getTotalLength()*f);dot.setAttribute('cx',p.x);dot.setAttribute('cy',p.y);if(f<1)frame=requestAnimationFrame(move)}
    frame=requestAnimationFrame(move)}
    go.onclick=()=>{if(timer)return stop();let k=+step.value;if(k===wires.length)k=0;draw(++k);go.textContent='Ⅱ Пауза';timer=setInterval(()=>{if(k===wires.length)return stop();draw(++k)},1500)};
    step.oninput=()=>{stop();draw(+step.value)};reset.onclick=()=>{stop();draw(0)};
    </script>"""

def report(name,edges,scores):
    pdfmetrics.registerFont(TTFont('Trace','DejaVuSans.ttf'))
    buf=BytesIO()
    c=Canvas(buf,pagesize=(842,595))
    c.setTitle('TRACE Lite | '+name)
    def put(x,y,s,size=10):
        c.setFillColor('#132943');c.setFont('Trace',size);c.drawString(x,y,str(s))
    put(32,550,'TRACE Lite   /   '+name+'   •   '+str(scores[name])+'/100',20)
    put(32,520,'Выбранный граф   •   '+str(len(edges))+' операций. Риск указывает на необходимость проверки. Решение принимает аналитик.')
    pos={n:(x*.79+22,470-y*.92) for n,(x,y) in layout(edges).items()}
    c.setStrokeColor('#698999')
    for r in edges.itertuples():
        x,y=pos[r.src];u,v=pos[r.dst];c.line(x,y,u,v)
        dx,dy=u-x,v-y;l=hypot(dx,dy) or 1
        m,b=x+.6*dx,y+.6*dy
        for s in [-1,1]:c.line(m,b,m+(-9*dx+s*4*dy)/l,b+(-9*dy-s*4*dx)/l)
    for n,(x,y) in pos.items():
        c.setFillColor(color(scores[n]));c.circle(x,y,9,fill=1)
        put(x-30,y-22,f'{n} · {scores[n]}',9)
    put(32,30,'Красный — высокий риск, оранжевый — средний, бирюзовый — низкий. Подробности на следующих страницах.')
    y=0
    for r in edges.itertuples():
        if y<90:
            c.showPage();put(32,555,'TRACE Lite   /   Операции графа   /   '+name,16);y=515
        put(32,y,f'{r.time}     {r.id}      {r.src} → {r.dst}      {r.amount:,} ₸      {r.risk_score}/100',11)
        for line in wrap(r.reason,132)[:3]:
            y-=14;put(32,y,line,9)
        y-=25
    c.save()
    return buf.getvalue()
