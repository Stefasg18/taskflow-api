import os,json,random,math,time,secrets,threading,zlib,struct,functools
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
R=['wood','brick','sheep','wheat','ore']
C=['#e95848','#4db3ff','#f4bd45','#f4f4ed']
ROOMS={}; LOCK=threading.RLock()
COST={'road':{'wood':1,'brick':1},'settle':{'wood':1,'brick':1,'sheep':1,'wheat':1},'city':{'wheat':2,'ore':3},'dev':{'sheep':1,'wheat':1,'ore':1}}
def ck(x,m='Недопустимое действие'):
 if not x:raise ValueError(m)
def board():
 types=['wood']*4+['brick']*3+['sheep']*4+['wheat']*4+['ore']*3+['desert'];random.shuffle(types)
 nums=[2,3,3,4,4,5,5,6,6,8,8,9,9,10,10,11,11,12];random.shuffle(nums)
 t=[];v=[];e=[];vm={};em={}
 for q in range(-2,3):
  for r in range(-2,3):
   if abs(q+r)>2:continue
   x=350+math.sqrt(3)*57*(q+r/2);y=295+85.5*r;res=types.pop();h={'x':x,'y':y,'res':res,'n':0 if res=='desert' else nums.pop(),'v':[]}
   for k in range(6):
    a=math.radians(30+60*k);xx=x+57*math.cos(a);yy=y+57*math.sin(a);key=(round(xx,3),round(yy,3))
    if key not in vm:vm[key]=len(v);v.append({'x':xx,'y':yy,'p':None,'level':0,'tiles':[]})
    j=vm[key];h['v'].append(j);v[j]['tiles'].append(len(t))
   for k in range(6):
    a,b=sorted((h['v'][k],h['v'][(k+1)%6]))
    if (a,b) not in em:em[a,b]=len(e);e.append({'a':a,'b':b,'p':None,'count':0})
    e[em[a,b]]['count']+=1
   t.append(h)
 coast=[x for x in e if x['count']==1];coast.sort(key=lambda x:math.atan2((v[x['a']]['y']+v[x['b']]['y'])/2-295,(v[x['a']]['x']+v[x['b']]['x'])/2-350))
 ps=['any']*4+R[:];random.shuffle(ps);ports=[{'a':coast[i*3]['a'],'b':coast[i*3]['b'],'res':ps[i]} for i in range(9)]
 deck=['knight']*14+['vp']*5+['roads']*2+['plenty']*2+['monopoly']*2;random.shuffle(deck)
 return dict(tiles=t,vs=v,es=e,ports=ports,players=[],phase='lobby',turn=0,setup=0,anchor=None,dice=[],log=[],chat=[],offers=[],robber=next(i for i,x in enumerate(t) if x['res']=='desert'),bank=dict.fromkeys(R,19),deck=deck,longest=None,army=None,winner=None,discard={},free=0,played=False)
def player(n,i):return dict(name=n,token=secrets.token_urlsafe(24),color=C[i],hand=dict.fromkeys(R,0),dev=[],newdev=[],knights=0,seen=time.time())
def log(g,s):g['log']=(g['log']+[s])[-60:]
def adj(g,j):return [e['b'] if e['a']==j else e['a'] for e in g['es'] if j in (e['a'],e['b'])]
def connected(g,i,j):
 p=g['vs'][j]['p'];return p==i or (p is None and any(e['p']==i and j in (e['a'],e['b']) for e in g['es']))
def sv(g,i,j,s=False):return g['vs'][j]['p'] is None and all(g['vs'][a]['p'] is None for a in adj(g,j)) and (s or connected(g,i,j))
def er(g,i,j,s=False):
 e=g['es'][j];return e['p'] is None and (g['anchor'] in (e['a'],e['b']) if s else any(connected(g,i,k) for k in (e['a'],e['b'])))
def pay(g,p,c):
 ck(all(p['hand'][r]>=n for r,n in c.items()),'Недостаточно ресурсов')
 for r,n in c.items():p['hand'][r]-=n;g['bank'][r]+=n
def gain(g,p,r,n):
 n=min(n,g['bank'][r]);p['hand'][r]+=n;g['bank'][r]-=n
def length(g,i):
 ed={j:e for j,e in enumerate(g['es']) if e['p']==i}
 def walk(v,used):
  if used and g['vs'][v]['p'] not in (None,i):return 0
  return max([0]+[1+walk(e['b'] if e['a']==v else e['a'],used|{j}) for j,e in ed.items() if j not in used and v in (e['a'],e['b'])])
 return max([0]+[walk(v,set()) for e in ed.values() for v in (e['a'],e['b'])])
def points(g,i,private=False):
 p=g['players'][i];return sum(v['level'] for v in g['vs'] if v['p']==i)+2*(g['longest']==i)+2*(g['army']==i)+(p['dev'].count('vp')+p['newdev'].count('vp') if private else 0)
def refresh(g):
 for key,vals,limit in [('longest',[length(g,i) for i in range(len(g['players']))],5),('army',[p['knights'] for p in g['players']],3)]:
  m=max(vals);leaders=[i for i,n in enumerate(vals) if n==m];g[key]=None if m<limit else g[key] if g[key] in leaders else leaders[0] if len(leaders)==1 else None
 if g['phase'] not in ('lobby','setupsettle','setuproad','end') and points(g,g['turn'],True)>=10:g['winner']=g['turn'];g['phase']='end'
def move(g,i,d):
 p=g['players'][i];a=d.get('action');ph=g['phase'];me=g['turn']==i
 def idx(key,arr):
  j=d.get(key);ck(type(j)==int and 0<=j<len(arr));return j
 def normal():ck(me and ph=='build','Сначала бросьте кубики')
 if a=='chat':
  s=str(d.get('text','')).strip()[:250];ck(s);g['chat']=(g['chat']+[[p['name'],s]])[-40:];return
 if a=='addbot':
  ck(i==0 and ph=='lobby' and len(g['players'])<4,'Нет свободного места');bot_player(g);return
 if a=='removebot':
  ck(i==0 and ph=='lobby' and g['players'][-1].get('bot'),'Последнее место не занято ботом');g['players'].pop();return
 if a=='start':
  ck(i==0 and ph=='lobby' and 3<=len(g['players'])<=4,'Нужно 3–4 игрока');g['phase']='setupsettle';return
 if a=='discard':
  ck(ph=='discard' and str(i) in g['discard']);c=d.get('cards',{});ck(isinstance(c,dict) and set(c)<=set(R) and all(type(n)==int and n>=0 for n in c.values()) and sum(c.values())==g['discard'][str(i)],'Неверное количество');pay(g,p,c);del g['discard'][str(i)]
  if not g['discard']:g['phase']='robber'
  return
 if a=='canceloffer':
  ck(ph=='build' and me);g['offers']=[];return
 if a=='decline':
  ck(ph=='build');o=next((x for x in g['offers'] if x['id']==d.get('id')),None);ck(o and o.get('target')==i);g['offers']=[];log(g,p['name']+' отклоняет предложение');return
 if a=='acceptbot':
  ck(ph=='build' and me);o=next((x for x in g['offers'] if x['id']==d.get('id')),None);j=d.get('bot');ck(o and o['p']==i and type(j)==int and 0<=j<len(g['players']) and g['players'][j].get('bot'));answer=o.get('replies',{}).get(str(j));ck(answer and answer['status'] in ('yes','counter'),'Нет действующего предложения');u=g['players'][j];give=answer['give'];want=answer['want'];ck(all(p['hand'][r]>=n for r,n in give.items()) and all(u['hand'][r]>=n for r,n in want.items()),'Недостаточно ресурсов')
  for r,n in give.items():p['hand'][r]-=n;u['hand'][r]+=n
  for r,n in want.items():u['hand'][r]-=n;p['hand'][r]+=n
  g['offers']=[];log(g,p['name']+' заключает сделку с '+u['name']);return
 if a=='accept':
  ck(ph=='build');o=next((x for x in g['offers'] if x['id']==d.get('id')),None);ck(o and o['p']!=i and o.get('target',i)==i and not p.get('bot'),'Предложение недоступно');u=g['players'][o['p']];ck(all(u['hand'][r]>=n for r,n in o['give'].items()) and all(p['hand'][r]>=n for r,n in o['want'].items()),'Недостаточно ресурсов')
  for r,n in o['give'].items():u['hand'][r]-=n;p['hand'][r]+=n
  for r,n in o['want'].items():p['hand'][r]-=n;u['hand'][r]+=n
  g['offers']=[];log(g,p['name']+' обменивается с '+u['name']);return
 ck(me,'Ход другого игрока')
 if a=='settle':
  j=idx('v',g['vs']);s=ph=='setupsettle';ck((s or ph=='build') and sv(g,i,j,s) and sum(v['p']==i and v['level']==1 for v in g['vs'])<5,'Нельзя строить здесь')
  if not s:pay(g,p,COST[a])
  g['vs'][j].update(p=i,level=1);log(g,p['name']+' строит поселение')
  if s:
   if g['setup']>=len(g['players']):
    for t in g['vs'][j]['tiles']:
     r=g['tiles'][t]['res']
     if r in R:gain(g,p,r,1)
   g['anchor']=j;g['phase']='setuproad'
 elif a=='road':
  j=idx('e',g['es']);s=ph=='setuproad';ck((s or ph=='build') and er(g,i,j,s) and sum(e['p']==i for e in g['es'])<15,'Нельзя строить здесь')
  if not s:
   if g['free']:g['free']-=1
   else:pay(g,p,COST[a])
  g['es'][j]['p']=i;log(g,p['name']+' строит дорогу')
  if s:
   g['setup']+=1;n=len(g['players']);g['anchor']=None
   if g['setup']==2*n:g['turn']=0;g['phase']='roll'
   else:g['turn']=g['setup'] if g['setup']<n else 2*n-1-g['setup'];g['phase']='setupsettle'
 elif a=='city':
  normal();j=idx('v',g['vs']);ck(g['vs'][j]['p']==i and g['vs'][j]['level']==1 and sum(v['p']==i and v['level']==2 for v in g['vs'])<4);pay(g,p,COST[a]);g['vs'][j]['level']=2
 elif a=='roll':
  ck(ph=='roll');g['dice']=[random.randint(1,6),random.randint(1,6)];n=sum(g['dice']);log(g,p['name']+' бросает '+str(n))
  if n==7:
   g['discard']={str(j):sum(u['hand'].values())//2 for j,u in enumerate(g['players']) if sum(u['hand'].values())>7};g['phase']='discard' if g['discard'] else 'robber';g['resume']='build'
  else:
   demand={r:dict.fromkeys(range(len(g['players'])),0) for r in R}
   for k,t in enumerate(g['tiles']):
    if t['n']==n and k!=g['robber']:
     for j in t['v']:
      v=g['vs'][j]
      if v['p'] is not None:demand[t['res']][v['p']]+=v['level']
   for r,dd in demand.items():
    if sum(dd.values())<=g['bank'][r] or sum(n>0 for n in dd.values())==1:
     for j,n in dd.items():gain(g,g['players'][j],r,n)
   g['phase']='build'
 elif a=='robber':
  ck(ph=='robber');j=idx('tile',g['tiles']);ck(j!=g['robber']);g['robber']=j;g['targets']=sorted({g['vs'][v]['p'] for v in g['tiles'][j]['v'] if g['vs'][v]['p'] not in (None,i) and sum(g['players'][g['vs'][v]['p']]['hand'].values())});g['phase']='steal' if g['targets'] else g.get('resume','build')
 elif a=='steal':
  j=d.get('target');ck(ph=='steal' and j in g.get('targets',[]));u=g['players'][j];r=random.choice([r for r in R for _ in range(u['hand'][r])]);u['hand'][r]-=1;p['hand'][r]+=1;g['phase']=g.get('resume','build')
 elif a in ('bank','offer'):
  normal();r=d.get('give');w=d.get('want');ck(r in R and w in R and r!=w)
  if a=='bank':
   ck(g['bank'][w]>0,'Банк пуст');rate=4
   for port in g['ports']:
    if any(g['vs'][v]['p']==i for v in (port['a'],port['b'])):rate=min(rate,3 if port['res']=='any' else 2 if port['res']==r else 4)
   pay(g,p,{r:rate});gain(g,p,w,1)
  else:
   x=d.get('x');y=d.get('y');ck(type(x)==int and type(y)==int and 1<=x<=19 and 1<=y<=19 and p['hand'][r]>=x);g['offers']=[dict(id=secrets.token_hex(4),p=i,give={r:x},want={w:y},replies={})]
 elif a=='dev':
  normal();ck(g['deck'],'Карты закончились');pay(g,p,COST[a]);p['newdev'].append(g['deck'].pop())
 elif a=='play':
  card=d.get('card');r=d.get('r');w=d.get('w');ck(ph in ('roll','build') and not g['played'] and card in p['dev'] and card!='vp')
  if card=='plenty':ck(r in R and w in R and g['bank'][r]>=1+(r==w) and g['bank'][w]>=1)
  if card=='monopoly':ck(r in R)
  if card=='roads':ck(ph=='build')
  p['dev'].remove(card);g['played']=True
  if card=='knight':p['knights']+=1;g['resume']=ph;g['phase']='robber'
  if card=='roads':g['free']=2
  if card=='plenty':gain(g,p,r,1);gain(g,p,w,1)
  if card=='monopoly':
   for j,u in enumerate(g['players']):
    if j!=i:p['hand'][r]+=u['hand'][r];u['hand'][r]=0
 elif a=='end':
  normal();p['dev']+=p['newdev'];p['newdev']=[];g['turn']=(i+1)%len(g['players']);g['phase']='roll';g['dice']=[];g['offers']=[];g['free']=0;g['played']=False
 else:raise ValueError('Неизвестное действие')
 refresh(g)
def bot_player(g):
 i=len(g['players']);p=player(['','Атлас','Лира','Орион'][i] if i>0 else 'Атлас',i);p['bot']=True;g['players'].append(p)
def production(g,i):
 result=dict.fromkeys(R,0)
 for v in g['vs']:
  if v['p']==i:
   for j in v['tiles']:
    t=g['tiles'][j]
    if t['res'] in R:result[t['res']]+=(6-abs(7-t['n']))*v['level']
 return result
def bot_goal(g,i):
 p=g['players'][i];h=p['hand'];sites=[j for j in range(len(g['vs'])) if sv(g,i,j)];cities=sum(v['p']==i and v['level']==1 for v in g['vs']);roads=sum(e['p']==i for e in g['es'])
 goals=[]
 if sites and cities<5:goals.append(('settle',1.8))
 if cities and sum(v['p']==i and v['level']==2 for v in g['vs'])<4:goals.append(('city',2.1))
 if roads<15 and any(er(g,i,j) for j in range(len(g['es']))):goals.append(('road',1.0 if sites else 1.65))
 if g['deck']:goals.append(('dev',1.2 if p['knights']<3 else .85))
 return min(goals,key=lambda item:(sum(max(0,n-h[r]) for r,n in COST[item[0]].items())+.6)/item[1])[0] if goals else 'dev'
def resource_value(g,i,r,delta=0):
 h=g['players'][i]['hand'];prod=production(g,i);cost=COST[bot_goal(g,i)]
 stock=h[r]+delta;need=cost.get(r,0)
 return max(.45,1.15+1.6*(stock<need)+.7*(stock==need and need>0)+.7/(1+prod[r]/4)-.14*max(0,stock-need-1))
def bot_reply(g,j,o):
 p=g['players'][j];h=p['hand'];r,x=next(iter(o['give'].items()));w,y=next(iter(o['want'].items()));leader=points(g,o['p'])>=max(points(g,k) for k in range(len(g['players']))) and points(g,o['p'])>=6
 if h[w]<y:return dict(status='no',reason='У меня недостаточно этого ресурса')
 receive=sum(resource_value(g,j,r,k) for k in range(x))
 loss=sum(resource_value(g,j,w,-k-1) for k in range(y))
 factor=1.30 if leader else 1.10
 if receive>=loss*factor:return dict(status='yes',give={r:x},want={w:y},reason='Хорошая сделка')
 if leader and points(g,o['p'])>=8:return dict(status='no',reason='Ты слишком близко к победе')
 if h[w]-y<COST[bot_goal(g,j)].get(w,0) and h[w]<=2:return dict(status='no',reason='Этот ресурс нужен мне для строительства')
 for n in range(x+1,min(19,x+4)+1):
  if sum(resource_value(g,j,r,k) for k in range(n))>=loss*factor:return dict(status='counter',give={r:n},want={w:y},reason='Добавь ещё '+str(n-x)+' карт(ы)')
 if y>1 and receive>=sum(resource_value(g,j,w,-k-1) for k in range(y-1))*factor:return dict(status='counter',give={r:x},want={w:y-1},reason='Отдам меньше карт')
 return dict(status='no',reason='Мне это невыгодно')
def bot_score(g,i,j):
 v=g['vs'][j];ts=[g['tiles'][k] for k in v['tiles']];owned={g['tiles'][k]['res'] for u in g['vs'] if u['p']==i for k in u['tiles']}
 return sum((6-abs(7-t['n']))*(1.15 if t['res'] in ('wood','brick','wheat') else 1) for t in ts if t['n'])+2.7*len({t['res'] for t in ts if t['n']})+sum(2.4 for t in ts if t['res'] not in owned and t['n']>0)+sum(2 for port in g['ports'] if j in (port['a'],port['b']))+random.random()*.35
def bot_move(g,i):
 p=g['players'][i];h=p['hand'];ph=g['phase']
 def do(a,**kw):move(g,i,dict(action=a,**kw))
 def afford(a):return all(h[r]>=n for r,n in COST[a].items())
 if ph=='discard':
  n=g['discard'].get(str(i),0);c=dict.fromkeys(R,0)
  for _ in range(n):
   r=max(R,key=lambda r:h[r]-c[r]);c[r]+=1
  if n:do('discard',cards=c)
  return
 if ph=='setupsettle':
  v=max((j for j in range(len(g['vs'])) if sv(g,i,j,True)),key=lambda j:bot_score(g,i,j));do('settle',v=v);return
 if ph=='setuproad':
  opts=[j for j in range(len(g['es'])) if er(g,i,j,True)]
  def quality(j):
   e=g['es'][j];v=e['b'] if e['a']==g['anchor'] else e['a'];return max([0]+[bot_score(g,i,k) for k in adj(g,v) if sv(g,i,k,True)])
  do('road',e=max(opts,key=quality));return
 if ph=='roll':g['botsteps']=0;g['bottraded']=False;do('roll');return
 if ph=='robber':
  def threat(j):
   return sum((2+points(g,g['vs'][v]['p'])*.45 if g['vs'][v]['p']!=i else -6)*g['vs'][v]['level'] for v in g['tiles'][j]['v'] if g['vs'][v]['p'] is not None)*(6-abs(7-g['tiles'][j]['n']))+random.random()
  do('robber',tile=max((j for j in range(len(g['tiles'])) if j!=g['robber']),key=threat));return
 if ph=='steal':do('steal',target=max(g['targets'],key=lambda j:points(g,j)));return
 if ph!='build':return
 g['botsteps']=g.get('botsteps',0)+1
 if g['botsteps']>14:do('end');return
 if not g['played']:
  for card in ['knight','plenty','roads','monopoly']:
   if card not in p['dev']:continue
   if card=='plenty':
    avail=[r for r in R if g['bank'][r]]
    if not avail:continue
    r=min(avail,key=lambda x:h[x]);avail2=[x for x in avail if x!=r or g['bank'][x]>1]
    if not avail2:continue
    do('play',card=card,r=r,w=min(avail2,key=lambda x:h[x]));return
   if card=='monopoly':do('play',card=card,r=max(R,key=lambda r:sum(production(g,j)[r] for j,u in enumerate(g['players']) if j!=i)*resource_value(g,i,r)));return
   do('play',card=card);return
 cities=[j for j,v in enumerate(g['vs']) if v['p']==i and v['level']==1]
 sites=[j for j in range(len(g['vs'])) if sv(g,i,j)]
 roads=[j for j in range(len(g['es'])) if er(g,i,j)]
 if cities and sum(v['p']==i and v['level']==2 for v in g['vs'])<4 and afford('city'):do('city',v=max(cities,key=lambda j:bot_score(g,i,j)));return
 if sites and sum(v['p']==i and v['level']==1 for v in g['vs'])<5 and afford('settle'):do('settle',v=max(sites,key=lambda j:bot_score(g,i,j)));return
 if roads and sum(e['p']==i for e in g['es'])<15 and (g['free'] or afford('road')):
  def quality(j):
   e=g['es'][j];opts=[k for k in (e['a'],e['b']) if not connected(g,i,k)]
   return max([0]+[bot_score(g,i,k) if sv(g,i,k,True) else max([0]+[bot_score(g,i,a)*.65 for a in adj(g,k) if sv(g,i,a,True)]) for k in opts])+random.random()
  do('road',e=max(roads,key=quality));return
 if g['deck'] and afford('dev') and (bot_goal(g,i)=='dev' or sum(h.values())>=8):do('dev');return
 if not g.get('bottraded'):
  g['bottraded']=True;goal=COST[bot_goal(g,i)]
  missing=[r for r,n in goal.items() if h[r]<n]
  surplus=[r for r in R if h[r]>goal.get(r,0)+1]
  humans=[j for j,u in enumerate(g['players']) if not u.get('bot') and j!=i and time.time()-u['seen']<15 and points(g,j)<8]
  if missing and surplus and humans:
   want=max(missing,key=lambda r:resource_value(g,i,r));give=min(surplus,key=lambda r:resource_value(g,i,r));target=min(humans,key=lambda j:points(g,j))
   if give!=want:
    g['offers']=[dict(id=secrets.token_hex(4),p=i,target=target,give={give:1},want={want:1},expires=time.time()+16,replies={})];return
 targets=['settle','city','road'] if sites else ['city','road','settle']
 for goal in targets:
  cost=COST[goal];missing=[r for r,n in cost.items() if h[r]<n and g['bank'][r]]
  if len(missing)!=1:continue
  w=missing[0]
  for r in R:
   if r==w:continue
   rate=4
   for port in g['ports']:
    if any(g['vs'][v]['p']==i for v in (port['a'],port['b'])):rate=min(rate,3 if port['res']=='any' else 2 if port['res']==r else 4)
   if h[r]-cost.get(r,0)>=rate:do('bank',give=r,want=w);return
 do('end')
def tick_bots(g):
 if g['phase'] in ('lobby','end'):return
 if time.time()-g.get('botlast',0)<.8:return
 g['botlast']=time.time()
 try:
  if g['phase']=='discard':
   for j,p in enumerate(g['players']):
    if p.get('bot') and str(j) in g['discard']:bot_move(g,j);return
  elif g['players'][g['turn']].get('bot'):
   if g['offers'] and g['offers'][0].get('expires',0)>time.time():return
   if g['offers']:g['offers']=[]
   bot_move(g,g['turn'])
  elif g['phase']=='build' and g['offers']:
   o=g['offers'][0]
   for j,p in enumerate(g['players']):
    if not p.get('bot') or j==o['p'] or str(j) in o.get('replies',{}):continue
    o.setdefault('replies',{})[str(j)]=bot_reply(g,j,o);return
 except (ValueError,IndexError) as e:
  log(g,'Бот: '+str(e))
  if g['phase']=='build' and g['players'][g['turn']].get('bot'):move(g,g['turn'],dict(action='end'))
def view(g,i,code):
 s={k:v for k,v in g.items() if k not in ('players','deck')};s.update(code=code,me=i,players=[])
 for j,p in enumerate(g['players']):
  u=dict(name=p['name'],color=p['color'],online=p.get('bot',False) or time.time()-p['seen']<15,bot=p.get('bot',False),total=sum(p['hand'].values()),points=points(g,j,j==i),knights=p['knights'],roads=length(g,j))
  if j==i:u.update(hand=p['hand'],dev=p['dev'],newdev=p['newdev'])
  s['players'].append(u)
 s['legalV']=[j for j in range(len(g['vs'])) if sv(g,i,j,g['phase']=='setupsettle')];s['legalE']=[j for j in range(len(g['es'])) if er(g,i,j,g['phase']=='setuproad')];return s
ICON_SVG="<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 128 128\"><polygon fill=\"#19383d\" points=\"0,0 128,0 128,128 0,128\"/><polygon fill=\"#122a31\" points=\"64,9 113,37 113,94 64,123 15,94 15,37\"/><polygon fill=\"#b17f3c\" points=\"64,5 115,34 115,90 64,119 13,90 13,34\"/><polygon fill=\"#f0ca77\" points=\"64,5 115,34 115,85 64,114 13,85 13,34\"/><polygon fill=\"#3f7270\" points=\"64,12 108,38 108,81 64,107 20,81 20,38\"/><polygon fill=\"#6c9860\" points=\"20,67 43,51 65,61 83,44 108,58 108,81 64,107 20,81\"/><polygon fill=\"#426849\" points=\"20,76 48,67 65,80 88,62 108,73 108,81 64,107 20,81\"/><polygon fill=\"#e2ae61\" points=\"63,70 85,79 64,94 43,83\"/><polygon fill=\"#234e39\" points=\"35,29 23,58 47,58\"/><polygon fill=\"#91b678\" points=\"35,29 23,58 35,54\"/><polygon fill=\"#234e39\" points=\"91,30 80,56 102,56\"/><polygon fill=\"#91b678\" points=\"91,30 80,56 91,52\"/><polygon fill=\"#263332\" points=\"40,60 64,46 89,60 89,82 64,98 40,82\"/><polygon fill=\"#e6c696\" points=\"43,58 64,48 64,91 43,79\"/><polygon fill=\"#b28b60\" points=\"64,48 86,59 86,79 64,91\"/><polygon fill=\"#f4dfb4\" points=\"36,58 58,34 70,48 64,72\"/><polygon fill=\"#b8553d\" points=\"36,58 58,34 70,48 64,72\"/><polygon fill=\"#883c32\" points=\"58,34 80,46 92,59 64,72 70,48\"/><polygon fill=\"#de8061\" points=\"36,58 58,34 61,40 43,60\"/><polygon fill=\"#513e35\" points=\"49,68 57,72 57,87 49,82\"/><polygon fill=\"#f7d67f\" points=\"73,70 80,66 80,75 73,79\"/></svg>"
ICON_SHAPES=[["#19383d",[[0,0],[128,0],[128,128],[0,128]]],["#122a31",[[64,9],[113,37],[113,94],[64,123],[15,94],[15,37]]],["#b17f3c",[[64,5],[115,34],[115,90],[64,119],[13,90],[13,34]]],["#f0ca77",[[64,5],[115,34],[115,85],[64,114],[13,85],[13,34]]],["#3f7270",[[64,12],[108,38],[108,81],[64,107],[20,81],[20,38]]],["#6c9860",[[20,67],[43,51],[65,61],[83,44],[108,58],[108,81],[64,107],[20,81]]],["#426849",[[20,76],[48,67],[65,80],[88,62],[108,73],[108,81],[64,107],[20,81]]],["#e2ae61",[[63,70],[85,79],[64,94],[43,83]]],["#234e39",[[35,29],[23,58],[47,58]]],["#91b678",[[35,29],[23,58],[35,54]]],["#234e39",[[91,30],[80,56],[102,56]]],["#91b678",[[91,30],[80,56],[91,52]]],["#263332",[[40,60],[64,46],[89,60],[89,82],[64,98],[40,82]]],["#e6c696",[[43,58],[64,48],[64,91],[43,79]]],["#b28b60",[[64,48],[86,59],[86,79],[64,91]]],["#f4dfb4",[[36,58],[58,34],[70,48],[64,72]]],["#b8553d",[[36,58],[58,34],[70,48],[64,72]]],["#883c32",[[58,34],[80,46],[92,59],[64,72],[70,48]]],["#de8061",[[36,58],[58,34],[61,40],[43,60]]],["#513e35",[[49,68],[57,72],[57,87],[49,82]]],["#f7d67f",[[73,70],[80,66],[80,75],[73,79]]]]
@functools.lru_cache(maxsize=3)
def icon_png(size):
 def inside(x,y,poly):
  hit=False
  for j,(ax,ay) in enumerate(poly):
   bx,by=poly[j-1]
   if (ay>y)!=(by>y) and x<(bx-ax)*(y-ay)/(by-ay)+ax:hit=not hit
  return hit
 layers=[(bytes.fromhex(c[1:]),p,min(x for x,y in p),max(x for x,y in p),min(y for x,y in p),max(y for x,y in p)) for c,p in ICON_SHAPES]
 def color(x,y):
  for rgb,p,a,b,c,d in reversed(layers):
   if a<=x<=b and c<=y<=d and inside(x,y,p):return rgb
  return b'\x19\x38\x3d'
 scale=128/size
 raw=b''.join(b'\x00'+b''.join(color((x+.5)*scale,(y+.5)*scale) for x in range(size)) for y in range(size))
 def chunk(tag,data):return struct.pack('!I',len(data))+tag+data+struct.pack('!I',zlib.crc32(tag+data)&0xffffffff)
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!2I5B',size,size,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(raw,9))+chunk(b'IEND',b'')
HTML=r'''<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Catan Online — Остров поселенцев</title><link rel="icon" type="image/svg+xml" href="/icon.svg?v=5"><link rel="apple-touch-icon" sizes="180x180" href="/icon-180.png"><link rel="manifest" href="/manifest.webmanifest"><meta name="theme-color" content="#19383d"><style>
*{box-sizing:border-box}body{margin:0;background:#101b25;color:#efe9d9;font:15px system-ui,Arial,sans-serif}button,input,select{font:inherit}button{cursor:pointer;border:0;border-radius:8px;padding:10px 14px;background:#d9a64d;color:#20170a;font-weight:700}button:hover{filter:brightness(1.13)}button:disabled{opacity:.42;cursor:not-allowed}.alt{background:#304350;color:#f5eee1}input,select{background:#14232e;color:#fff;border:1px solid #485762;border-radius:8px;padding:9px;min-width:0}header{display:flex;align-items:center;justify-content:space-between;padding:18px 24px;background:#182a36;border-bottom:1px solid #3c4b50;gap:12px}h1,h2,h3,p{margin:0}h1{font:700 29px Georgia,serif;color:#f2ca78;letter-spacing:1px}small,.muted{color:#acbdc4}.menu{max-width:650px;margin:9vh auto;padding:32px;background:#1a2e3b;border:1px solid #4b6269;border-radius:20px;box-shadow:0 12px 40px #0005}.menu h2{font:700 42px Georgia,serif;color:#f5d389;margin:10px 0}.menu p{line-height:1.6;margin:12px 0}.menu input{width:100%;margin:7px 0}.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.layout{display:grid;grid-template-columns:205px minmax(0,1fr) 280px;gap:12px;padding:12px;max-width:1600px;margin:auto}.panel{background:#1b2c37;border:1px solid #344b57;border-radius:13px;padding:13px;min-width:0}.panel h3{margin:3px 0 12px;color:#e3c485}.board{background:radial-gradient(ellipse,#307c91,#17445e 68%,#153347);border-radius:14px;overflow:hidden}.board svg{width:100%;display:block;max-height:68vh;min-height:290px}.status{background:#253d48;padding:12px;border-radius:10px;display:flex;justify-content:space-between;gap:8px;margin-bottom:10px}.player{border:1px solid #3f515d;border-radius:9px;padding:10px;margin-bottom:8px}.player.active{border-color:#e8bc66;background:#33404a}.cards{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0}.resource{display:grid;place-items:center;min-width:54px;padding:8px 7px;border-radius:8px;color:#fff;flex:1}.resource strong{font-size:21px}.actions{display:grid;grid-template-columns:1fr 1fr;gap:7px}.actions button{font-size:13px;padding:9px 5px}.chosen{outline:2px solid #fff}.log{height:130px;overflow:auto;font-size:12px;color:#b8c5c6;line-height:1.6}.trade{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin:8px 0}.trade input{width:100%}.error{color:#ffb1a3;min-height:22px;padding:6px 0}.dice{font-size:25px;white-space:nowrap}.hint{font-size:13px;line-height:1.5;margin:8px 0;color:#d6d4bb}.land{stroke:#d9ba78;stroke-width:2}.edge{cursor:pointer;stroke-linecap:round}.vertex,.clickable{cursor:pointer}.chat{max-height:100px;overflow:auto;font-size:12px}.hide{display:none!important}@media(max-width:1100px){.layout{grid-template-columns:170px minmax(0,1fr)}.right{grid-column:1/-1}}@media(max-width:650px){header{padding:10px}h1{font-size:20px}.layout{display:flex;flex-direction:column;padding:7px}.left{order:2}.right{order:3}.board svg{min-height:270px;max-height:none}.menu{margin:20px 10px;padding:20px}.menu h2{font-size:34px}}

.solo{margin-top:20px;padding:14px;background:#142831;border:1px solid #536a64;border-radius:12px}.solo small{display:block;letter-spacing:1.5px;margin-bottom:8px}.board{background:radial-gradient(ellipse at 42% 32%,#367d88,#153d50 66%,#0a2638);border:1px solid #597c81;box-shadow:inset 0 0 50px #06141c88,0 8px 20px #0005}.land{stroke:#d9bd82;stroke-width:1.8;stroke-linejoin:round}.player{box-shadow:inset 0 1px #ffffff0a}.resource{border:1px solid #ffffff2a;box-shadow:inset 0 1px #ffffff40,0 3px 4px #0004}.menu{background:radial-gradient(ellipse at 10% 0%,#304b48,#172d3a 75%)}button{box-shadow:0 2px 3px #0004}header{background:linear-gradient(100deg,#152b37,#233b40)}.edge{filter:drop-shadow(0 2px 1px #172027)}.vertex{filter:drop-shadow(0 2px 1px #101b25)} 

body{background:radial-gradient(ellipse at 40% -10%,#2b4240,#101d28 65%);color:#f3e8cd}.layout{grid-template-columns:190px minmax(0,1fr) 302px;gap:14px}.panel{background:linear-gradient(145deg,#293d43,#152932);border-color:#526465;box-shadow:0 6px 16px #0003}.board{position:relative;background:radial-gradient(ellipse at 49% 45%,#69b2a1 0%,#2a7f87 34%,#164e6b 66%,#102b44 100%);border:1px solid #6b9292;box-shadow:inset 0 0 60px #06141c80,0 12px 30px #0006}.board svg{max-height:73vh}.land{stroke:#d9bd82;stroke-width:1.6}.status{border:1px solid #56706d;background:linear-gradient(120deg,#304b4d,#203742)}.menu{border-color:#9c895c;background:radial-gradient(ellipse at 20% 5%,#4b5c45,#18303b 65%)}.offerbox{padding:10px;margin:9px 0;background:#11262c;border:1px solid #607c71;border-radius:10px}.exchange{font-size:19px;font-weight:bold;margin:7px 0}.exchange span{color:#e5ba68}.reply{padding:9px 7px;margin-top:8px;border-left:3px solid #84949b;background:#ffffff06;border-radius:4px}.reply small{display:block;margin:4px 0}.reply.yes{border-color:#74b784}.reply.counter{border-color:#e9b65b}.reply.no{border-color:#d27664}.reply button{font-size:12px;padding:7px}.tradelegend{display:flex;justify-content:space-between;font-size:11px;color:#a8b9b9}.vertex:hover{filter:drop-shadow(0 0 6px #fff3b0)}@media(max-width:1100px){.layout{grid-template-columns:170px minmax(0,1fr)}}@media(max-width:650px){.layout{display:flex}.board svg{max-height:none}}

.arttag{position:absolute;left:12px;top:10px;font-size:10px;letter-spacing:1.6px;text-transform:uppercase;color:#b8d7ce;pointer-events:none;z-index:1}.board{background:radial-gradient(ellipse at 48% 46%,#63aca2 0%,#247687 40%,#143b5b 79%,#0d2b45);border-color:#82a29a}.land{stroke:#d9bd82;stroke-width:1.5}.vertex{filter:drop-shadow(0 2px 2px #101b25)}

:root{color-scheme:dark}body{background:#152c32;color:#f6ead3}header{padding:10px 20px;background:#1a3035}header h1{font-size:24px}.layout{grid-template-columns:172px minmax(0,1fr) 270px;gap:12px;padding:12px}.panel{padding:11px;background:#20383c;border-color:#44605e}.status{min-height:77px;align-items:center;margin-bottom:8px;padding:8px 12px}.board{background:radial-gradient(ellipse at 50% 49%,#477f83 0%,#32646f 49%,#244854 100%);border-color:#648782;box-shadow:inset 0 0 60px #102f3940,0 8px 20px #0003}.board svg{max-height:72vh;min-height:340px}.land{stroke:#d9c39b;stroke-width:1.55}.arttag{font-size:9px;color:#b9d1c9}.player.active{border:1px solid #e7bf6a;background:#3c4740;box-shadow:inset 3px 0 #e7bf6a}.log{height:92px}.chat{max-height:70px}.dicepad{display:flex;align-items:center;justify-content:center;gap:10px;padding:7px 12px;background:#162c30;border:1px solid #516962;border-radius:12px;color:#f5e2b3;box-shadow:none;min-width:220px;white-space:nowrap;perspective:350px}.dicepad:disabled{opacity:1;cursor:default}.dicepad.ready{border-color:#edc372;background:#32493e;box-shadow:0 0 0 2px #e3b95936,0 3px 12px #0004;cursor:pointer}.dicepad.ready:hover{background:#415b46;transform:translateY(-1px)}.die{display:grid;grid-template-columns:repeat(3,1fr);grid-template-rows:repeat(3,1fr);gap:3px;padding:8px;width:51px;height:51px;border-radius:10px;background:linear-gradient(145deg,#fff8e6,#e1cfad);border:1px solid #f8edda;box-shadow:inset 0 -4px 0 #baa584,0 4px 0 #9c896b,0 6px 6px #0005;transform:rotate(-7deg);color:#40382f}.die.red{background:linear-gradient(145deg,#d86f55,#a63f35);border-color:#e49478;box-shadow:inset 0 -4px #81332b,0 4px 0 #692923,0 6px 6px #0005;color:#fff4db;transform:rotate(7deg)}.die i{width:100%;height:100%;border-radius:50%}.die .pip{background:currentColor;box-shadow:inset 0 1px 2px #0005}.dicetext{text-align:left;display:flex;flex-direction:column;gap:4px;padding-left:4px}.dicetext strong{font-size:11px;letter-spacing:.55px}.dicetext small{font-size:11px;font-weight:400}.rolling .die{animation:tumble .42s infinite linear}.rolling .die.red{animation:tumble .48s infinite reverse linear}@keyframes tumble{0%{transform:translateY(0) rotateZ(0) rotateY(0)}25%{transform:translateY(-9px) rotateZ(90deg) rotateY(60deg)}50%{transform:translateY(-3px) rotateZ(180deg) rotateY(130deg)}75%{transform:translateY(-9px) rotateZ(270deg) rotateY(210deg)}100%{transform:translateY(0) rotateZ(360deg) rotateY(360deg)}}@media(prefers-reduced-motion:reduce){.rolling .die{animation:none}}@media(max-width:1100px){.layout{grid-template-columns:150px minmax(0,1fr)}.right{grid-column:1/-1}}@media(max-width:650px){.layout{display:flex;padding:7px}.status{flex-wrap:wrap;justify-content:center}.status>div{flex:1;min-width:130px}.dicepad{min-width:0;padding:6px;gap:6px}.die{width:38px;height:38px;padding:6px;gap:2px}.dicetext strong{font-size:9px}.dicetext small{font-size:9px}.board svg{min-height:260px;max-height:none}}
.brand{display:flex;align-items:center;gap:12px;min-width:0}.brand img{border-radius:11px;box-shadow:0 2px 6px #0004;flex:none}@media(max-width:650px){.brand{gap:7px}.brand img{width:37px;height:37px}.brand h1{font-size:18px}}
</style></head><body><header><div class="brand"><img src="/icon.svg?v=5" alt="" width="48" height="48"><div><h1>CATAN · ONLINE</h1><small>Остров поселенцев · неофициальная игра</small></div></div><div class="row"><button class="alt" onclick="document.getElementById('rules').showModal()">Правила</button><button class="alt hide" id="leave" onclick="leave()">Выйти</button></div></header>
<div id="menu" class="menu"><small>МНОГОПОЛЬЗОВАТЕЛЬСКАЯ СТРАТЕГИЯ</small><h2>Остров ждёт.</h2><p>Осваивайте землю, торгуйте ресурсами и стройте города. Соберите друзей и первым наберите 10 победных очков.</p><input id="nick" placeholder="Ваш ник" maxlength="24"><button onclick="enter(true)" style="width:100%">Создать комнату с друзьями</button><div class="solo"><small>ОДИНОЧНАЯ ИГРА</small><div class="row"><select id="botcount" style="flex:1"><option value="2">2 бота · 3 игрока</option><option value="3" selected>3 бота · 4 игрока</option></select><button onclick="enter('solo')">⚔ Играть с ботами</button></div></div><p class="muted">Уже есть приглашение?</p><div class="row"><input id="code" placeholder="Код комнаты" maxlength="6" style="flex:1"><button class="alt" onclick="enter(false)">Войти</button></div><div class="error" id="menuerr"></div></div>
<div id="game" class="layout hide"><aside class="panel left"><h3>Игроки</h3><div id="players"></div><div id="roominfo"></div><button class="alt" onclick="invite()">Пригласить друзей</button></aside><main><div class="status"><div><strong id="phase"></strong><p id="sub" class="muted"></p></div><button id="dice" class="dicepad" onclick="rollDice()" aria-label="Бросить два кубика" disabled><span class="die" id="die1"></span><span class="die red" id="die2"></span><span class="dicetext"><strong id="dicelabel">КУБИКИ</strong><small id="dicesub">Ожидание хода</small></span></button></div><div class="board"><div class="arttag" id="arttag">ОСТРОВ ПОСЕЛЕНЦЕВ</div><svg id="map" viewBox="45 12 610 566"></svg></div><div class="panel" style="margin-top:10px"><div class="row" style="justify-content:space-between"><strong>Ваши ресурсы</strong><small id="score"></small></div><div id="hand" class="cards"></div><div id="devs" class="row"></div></div></main><aside class="panel right"><h3>Управление</h3><div id="primary" class="row"></div><p class="hint" id="hint"></p><div id="build" class="actions"></div><div class="error" id="err"></div><div id="special"></div><h3>Торговля</h3><div class="trade"><select id="give"></select><select id="want"></select><input id="x" type="number" value="1" min="1" max="19"><input id="y" type="number" value="1" min="1" max="19"></div><div class="row"><button class="alt" onclick="trade('bank')">Банк / порт</button><button class="alt" onclick="trade('offer')">Предложить</button></div><div id="offers"></div><div class="tradelegend"><span>Отдаю →</span><span>← Получаю</span></div><h3 style="margin-top:16px">Журнал партии</h3><div id="log" class="log"></div><h3 style="margin-top:12px">Чат комнаты</h3><div class="chat" id="chat"></div><div class="row"><input id="msg" placeholder="Сообщение" maxlength="250" style="flex:1;width:90px"><button class="alt" onclick="chat()">➤</button></div></aside></div>
<dialog id="rules" style="background:#223541;color:#fff;border:1px solid #a68a54;border-radius:15px;max-width:570px;padding:22px"><h2>Правила игры</h2><p style="line-height:1.7;margin:15px 0">3–4 игрока. Сначала каждый размещает два поселения и две дороги в обратном порядке. Поселения не могут находиться на соседних вершинах. На втором поселении выдаются соседние ресурсы. Каждый ход бросьте два кубика: подходящие гексы производят ресурсы для поселений (1) и городов (2). При 7 игроки с более чем 7 картами сбрасывают половину, активный игрок перемещает разбойника и крадёт карту у соседа. Разбойник блокирует добычу. Торгуйте с банком (4:1), портами (3:1 или 2:1) и соперниками. Дорога: дерево + глина. Поселение: дерево, глина, шерсть, зерно. Город: 2 зерна + 3 руды. Карта развития: шерсть, зерно, руда. Самая длинная дорога (от 5) и крупнейшая армия (от 3 рыцарей) дают по 2 очка. Победа — 10 очков в свой ход. Комнаты временные: перезапуск сервера сбрасывает партию.</p><button onclick="document.getElementById('rules').close()">Закрыть</button></dialog>
<script>
const $=id=>document.getElementById(id),R=['wood','brick','sheep','wheat','ore'],N={wood:'Дерево',brick:'Глина',sheep:'Шерсть',wheat:'Зерно',ore:'Руда',desert:'Пустыня'},I={wood:'🌲',brick:'🧱',sheep:'🐑',wheat:'🌾',ore:'⛰',desert:'🏜'},F={wood:'#386c42',brick:'#aa563b',sheep:'#83a950',wheat:'#d3a643',ore:'#7d8b8d',desert:'#cbb47b'},D={knight:'Рыцарь',vp:'Победное очко',roads:'Две дороги',plenty:'Изобилие',monopoly:'Монополия'};let session=null,S=null,mode='',busy=false,timer=null,rolling=false;
function esc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
for(let id of ['give','want'])$(id).innerHTML=R.map(r=>'<option value="'+r+'">'+N[r]+'</option>').join('');$('want').selectedIndex=1;$('code').value=new URLSearchParams(location.search).get('room')||'';$('nick').value=localStorage.getItem('catanNick')||'';
async function req(data){let res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});let j=await res.json();if(!res.ok)throw Error(j.error||'Ошибка сервера');return j}
async function enter(create){try{let name=$('nick').value.trim();if(!name)throw Error('Введите ник');let j=await req({action:create==='solo'?'solo':create?'create':'join',bots:+$('botcount').value,name,code:$('code').value.trim().toUpperCase()});session={code:j.code,token:j.token};localStorage.setItem('catanSession',JSON.stringify(session));localStorage.setItem('catanNick',name);openGame()}catch(e){$('menuerr').textContent=e.message}}
function openGame(){$('menu').classList.add('hide');$('game').classList.remove('hide');$('leave').classList.remove('hide');poll();clearInterval(timer);timer=setInterval(poll,1300)}
function leave(){clearInterval(timer);session=null;S=null;mode='';localStorage.removeItem('catanSession');$('menu').classList.remove('hide');$('game').classList.add('hide');$('leave').classList.add('hide')}
async function poll(){if(!session||busy||rolling)return;busy=true;try{let s=await req({...session,action:'state'});if(session){S=s;render()}}catch(e){$('err').textContent=e.message}finally{busy=false}}
async function act(action,extra={}){if(!session||busy||rolling)return;busy=true;try{S=await req({...session,action,...extra});$('err').textContent='';render()}catch(e){$('err').textContent=e.message}finally{busy=false}}
function invite(){let u=location.origin+'/?room='+session.code;if(navigator.clipboard)navigator.clipboard.writeText(u).then(()=>{$('err').textContent='Ссылка скопирована'}).catch(()=>prompt('Ссылка для друзей',u));else prompt('Ссылка для друзей',u)}
function trade(a){act(a,{give:$('give').value,want:$('want').value,x:+$('x').value,y:+$('y').value})}
function chat(){let text=$('msg').value.trim();if(text){act('chat',{text});$('msg').value=''}}
function selectMode(m){mode=m;render()}
const dots={1:[4],2:[0,8],3:[0,4,8],4:[0,2,6,8],5:[0,2,4,6,8],6:[0,2,3,5,6,8]};
function face(id,n){$(id).innerHTML=Array.from({length:9},(_,i)=>'<i class="'+(dots[n].includes(i)?'pip':'')+'"></i>').join('')}
function drawDice(){if(rolling||!S)return;let ready=S.phase==='roll'&&S.turn===S.me;let d=S.dice.length===2?S.dice:[1,6];face('die1',d[0]);face('die2',d[1]);$('dice').disabled=!ready;$('dice').classList.toggle('ready',ready);$('dicelabel').textContent=ready?'БРОСИТЬ КУБИКИ':S.dice.length?'ВЫПАЛО '+(d[0]+d[1]):'КУБИКИ';$('dicesub').textContent=ready?'Нажми на кубики':S.dice.length?'Результат броска':'Ожидание хода'}
async function rollDice(){if(!S||!session||rolling||S.turn!==S.me||S.phase!=='roll')return;rolling=true;let active=session;let pad=$('dice');pad.disabled=true;pad.classList.remove('ready');pad.classList.add('rolling');$('dicelabel').textContent='БРОСОК…';$('dicesub').textContent='Кубики вращаются';let animation=setInterval(()=>{face('die1',1+Math.floor(Math.random()*6));face('die2',1+Math.floor(Math.random()*6))},95);let started=Date.now();try{while(busy&&session===active)await new Promise(r=>setTimeout(r,35));if(session!==active)return;busy=true;let state=await req({...active,action:'roll'});await new Promise(r=>setTimeout(r,Math.max(0,1050-(Date.now()-started))));if(session===active){S=state;$('err').textContent=''}}catch(e){if(session===active)$('err').textContent=e.message}finally{clearInterval(animation);pad.classList.remove('rolling');rolling=false;busy=false;if(session===active)render()}}
function mapClick(type,id){if(!S||S.turn!==S.me)return;if(S.phase==='setupsettle'&&type==='v')act('settle',{v:id});else if(S.phase==='setuproad'&&type==='e')act('road',{e:id});else if(S.phase==='robber'&&type==='tile')act('robber',{tile:id});else if(S.phase==='build'){if(type==='e'&&mode==='road')act('road',{e:id});if(type==='v'&&['settle','city'].includes(mode))act(mode,{v:id})}}
const pfHexArt={"sea":"data:image/webp;base64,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","desert":"data:image/webp;base64,UklGRroFAABXRUJQVlA4IK4FAADwHQCdASpcAGoAPvVqqlAqpqQithsNiVAeiWQAzFZMPwiY+F/uS1ZKbiVbj/3zfiJ/bdHHgLY0sPa+hn8ZXZyB/ZNfdef1B/iBYSTjUPXNyEJ32+WygJNAXBmG52nSRtMgfkS+d486B+c6dCJ3IA+L9VlM7idDw4F+BYHSdmck/YEMGhfRpTfgrZ5QARSpxe0GP7uB81gi2U63wvGTkg0nS4YKhE/f5nXj5aANnbGjcHqRQ3mX8eI/E2GgRUW9vtnCdLgjOrM2Nplhj1bf7VJBpFZF7snmT9wVyvqOqV+NRLZ/4wef7P06AM6BUqvpY/c2r7jGyjlPgAD++h9Mo1LCC6IevAfbbCvHckLFi7aB6tWAdkwDnU8m0A5MhsSBDcvegG5WKq0+10A7SLDuE2v3oJehh2Gu/jh/Nw/vbiWYhizc1yikZ82KCGvTmBTrKThiKObk6aPK0tYtbdljybNBg6o8dNZTTIlKA0JcpvfevQeKuaXSFdYqHOJ5+sNLFqiGOVAqMOCIqCoVuOQdrynH+nu3n6A5fKwCGQ8o7HbP8+Iq7FSibXbfPC6L+pwNxQx6wHLnkauEab9w+SOGt0LccJLC57NKN6GOfiUZ1R0Sd8rubzqjxfZxAAHsBapbtL1NKpIQ+pxL7901dYUEp9TrN3b+k3+wVNmp3yH5GCZnprVnSiJiLSxtM9Boos7cAbI6iC3oyEvt6f02TlQKcnsOZ5gD/gRHm4/OGSdRtBaNSDFp+TkMQbM56R4ObzxJBgYmY7rurIS8QpA1VzpzCXF9/hn5nMJ7sMkkLls6fdeIVYo8hZrXETwfyJpOOnsdy5XQ8W/wnpW/Cmo4NEGJYrix8OJ8A4wxF3yLnCyujM/7p48RryA6U2WcHxuaxdwiTKv6nkedAdQDh6+YN2ROM1izmCh+8WFN/S9KWHZO+8vQep3BOQRhgtmgYUGAVn5dcQ3p6iO1D8OI0aXEtQj/j07enhXOorZh83vNDsG7ufbOTgWNoCDPjz828txT+A5zeMTAIJCZA/TEQygydQYwCmwY6RHjT6vs/EU649kiQbpmVQcSDqABC41Fv3/Rar6AHnZkF51TeqXmW7BHeQRAgx3I4VpwfVWIFdUiVZgvyVzQPFtMW40UDef2PKz58Gpebt71vT4aPFFtzJzvRal+iCVpdx9BWluvTORCBuRul3r9ompDAmee1Z7UO11Ed+6PwoT0XxnkANVz2N97pamSHoBxHmCGJ4o7p5iB4YkfzuWjZ/Aet17yRgJECk8Tn4AtSUXHOEL1b33zUUc45eP2AmSXue3k1Kl53GwKpC+TcHGNeGV+uhxVunlPdhqINaRc9uwjYeNu86KpbhW5sI7NCyUtOMzdE2S1gn+bKBKpsOW8kam8MifllYsDB4YrF8LeGkB8OkYSFFWubBSYPB5c51RAEW/1VOO4BFk1tQL8JT6INkOrwfG5M56I1CGca4vCAeSb/t9zkFHva+bLV8C3Cyd2LTpXHGgnhXq9YP7DINjk9ziPQjw7F2ioedvsCd205bKgZRcsHIuSmzLXxDOviu5p9+OkFo8RgxJwe7CBokqjAewRGjVwnJ8iJB/RG82N1BEmcEsgvJmlf1GwYzcfIniXlIbwNMv3nKPIY8LUOCZEktxqJ3A0k8tJ822wq6fh0eD1bElBBzq7D6Nd5GBDuUX01hwE1xt1glxeO2FsF2UbgMUl3nqam5zs9SKlc25Y6riDqdhKTF9c6pSJh7Wym/oPAK2KSP5Cqy1uHwsOwCVjcb/WvDYpSX6Sf5VHdzcmER1YqsDInIRE9SQd44+9oTwi6rBKGeFxOocQTySmqiPjepNbjLC5aTu4/e//a1OiJhSz23nbc7q4lE47K7woQwjfZ/IQO1p88Bys8msdDyz8Iwaeh0OtAcQBu8RCwzGskHMaL8B3ZAQAfTkvwAAAAA==","mountain":"data:image/webp;base64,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","forest":"data:image/webp;base64,UklGRuwDAABXRUJQVlA4IOADAACQGQCdASpcAGoAPwFurFArJqQitVZNIWAgCWUAzCO1qy+31r5si5XaJTQr//ljxd+ws/PN5pjCUfdPmx55dkc6Upag/+l/E48XRitzd6F/fdf/cMATGYMFIlqAfY892Pl32Oea4IegYVnNyO0hB239lKgkgxMXpN2pVLEZQONzsdYPSiF/93uroR0HtvkhiB+gQcRMiq7kNU7unLp6Ex0KqCg6R6G83VoT3mVZRuChHMrgwaNVQ5svt0LvnH0k4U/5lP58dl7VsT53w0nNF1FFwr1spQAA/vofTJ97NhBGumFOLSnIdg5SSrHeoLGqBXQQwJ7Xg6c6zV+VjGzxq87DQzaz3x2RP2UmUfxX9dorRnDvTF2qB0m+3WeQiU3cq9DjDTijFfpNeOUxh7AkR7G5geMIDi4u2wEGywhAszcgu+uwNA7y5S+s8DR6YaE01TSW2hCwvz1cUftFLiecVFkU2Nb0Dg3aN6jtPxQMp250i54PvS7JCnvKTUJhRz8MAZyQB6BL/wN9RVP59BU56PxDCWH2ONM6sqgxiAqreOUFW9LVyOIEhqezLv6pQZDIYtTg8GDbE2T4tQANyoC+q/B5ptXl3hSEYv921f1zKemHjWENSy4d/kyEM28K3MGnO1wxrUPl+K+wisgvXj08fwdBW2U108oUhbBzUKVwlNoZenQknh1vxmW/qxukys7kjLNZMaKWmaUTr0K81433cyNoYmKGk9k9IfwFcsl7qo5F2QGgGt9EYNsYxw4S4dlsUjclnIaKBiGW7mGFxMzyTy9v/DkflbbF0H4BDNyCyflXagh8buFWGYmjvF6iVeDO5JW0v7wlDJ8FeuPuADSsCo2bJ4raBqOU79+YJsJeTW/St5jhFHpZdmb8NNcoKEZukBA8+M2BUrSr+MAPBnPPZTBP0RsAdP4K0uKWElnG1suuTAhuEJj/ojHkD1hwcbuWI0B/GFSaiFH2jDDeK1AJ94HxAKO/YV6jMz49heBTkv1TbqcDYLqw4ELK3EMa0vJCRLFOGwINlsi5QyWolqb22wfy6LLEpj9kXjMpbow1crab47zJ7ptlfs3gudxewJ6Wadz57ylhZRw4yafe/NVJm8nfzOG6F70idW11tMeW8y5v59AMjyZqmnVY4og9JbRCJT6JcvU9W4ck/HoG7UwuTdEhQEz9KLqauAC5BiGlZfQnmwC+kLxIJhELfwGqrU1RXCKlKzv1nqj2ahPDs9/RQKL5LMGOr/wkAGlN6LA7OhKCT8ujn2EjTrepW1xnA9CjggN3wuvQAcf/yulIGeSLKrnjZHaJy0/CB7pqAe3S6AAAAA==","brick":"data:image/webp;base64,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","sheep":"data:image/webp;base64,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","wheat":"data:image/webp;base64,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"};
function pfHexDefs(w,h){return Object.entries(pfHexArt).map(([k,v])=>'<image id="pfHex-'+k+'" x="'+(-w/2)+'" y="'+(-h/2)+'" width="'+w+'" height="'+h+'" preserveAspectRatio="none" href="'+v+'"/>').join('')}
function terrain(t,k){
const photo={wood:'forest',ore:'mountain',desert:'desert',brick:'brick',sheep:'sheep',wheat:'wheat'}[t.res];
if(photo)return '<g pointer-events="none" transform="translate('+t.x+' '+t.y+')"><use href="#pfHex-'+photo+'"/></g>';

let x=t.x,y=t.y,seed=k*193+27;function rnd(){seed=(seed*1664525+1013904223)>>>0;return seed/4294967296}
let a='<g pointer-events="none" transform="translate('+x+' '+y+')">';
function p(d,fill,stroke='none',w=1){return '<path d="'+d+'" fill="'+fill+'" stroke="'+stroke+'" stroke-width="'+w+'" stroke-linejoin="round" stroke-linecap="round"/>'}
function ellipse(x,y,rx,ry,c,o=1){return '<ellipse cx="'+x+'" cy="'+y+'" rx="'+rx+'" ry="'+ry+'" fill="'+c+'" opacity="'+o+'"/>'}
function pine(u,v,h){let b=h*.42;return ellipse(u+3,v+2,b*1.1,3,'#223b29',.24)+p('M'+(u-1.6)+' '+(v-4)+' h3.2 v7 h-3.2Z','#755339')+p('M'+u+' '+(v-h)+' L'+(u-b)+' '+(v-2)+' Q'+u+' '+(v+2)+' '+(u+b)+' '+(v-2)+'Z','#255d45')+p('M'+u+' '+(v-h)+' L'+(u-b)+' '+(v-2)+' L'+u+' '+v+'Z','#568b56')+p('M'+u+' '+(v-h)+' L'+(u-b*.72)+' '+(v-h*.37)+' Q'+u+' '+(v-h*.27)+' '+(u+b*.72)+' '+(v-h*.37)+'Z','#72a269')}
if(t.res==='wood'){
a+=p('M-54 15 Q-20 -17 14 -5 T54 -13 L55 49 H-55Z','#456d48')+p('M-53 34 Q-12 5 10 24 T54 18 V53 H-53Z','#365e40');
let trees=[];for(let n=0;n<27;n++){let u=(rnd()-.5)*100,v=(rnd()-.5)*90;trees.push([u,v,13+rnd()*14])}trees.sort((a,b)=>a[1]-b[1]);for(let q of trees)a+=pine(...q);
}
if(t.res==='wheat'){
a+=p('M-55 -13 L7 -53 L54 -24 L16 14Z','#dfb85b','#bf9244')+p('M-54 -3 L14 16 L53 -12 V48 L-4 57 L-55 27Z','#bc8a39')+p('M-55 21 L-11 38 L48 7 L52 21 L-6 55Z','#e7c980');
for(let n=-60;n<=70;n+=9){a+=p('M'+n+' -54 l-44 88','none','#f8df91',2.2);a+=p('M'+(n+3)+' -54 l-44 88','none','#a67b36',.8)}
for(let n=-65;n<=85;n+=10)a+=p('M'+n+' 12 l-39 49','none','#d4ad58',2);
a+=p('M-48 38 Q-15 25 8 34 T56 27','none','#ecd59e',5);
}
if(t.res==='ore'){
a+=p('M-55 35 L-28 -8 L-10 -1 L8 -31 L35 7 L55 32 V57 H-55Z','#677e7b');
function mountain(u,v,h,w){return ellipse(u+4,v+4,w*.7,6,'#354845',.27)+p('M'+(u-w)+' '+v+' L'+u+' '+(v-h)+' L'+(u+w)+' '+v+'Z','#687b80','#53696e')+p('M'+(u-w)+' '+v+' L'+u+' '+(v-h)+' L'+(u+3)+' '+v+'Z','#a0b0ac')+p('M'+u+' '+(v-h)+' L'+(u-w*.39)+' '+(v-h*.61)+' L'+(u-2)+' '+(v-h*.7)+' L'+(u+w*.16)+' '+(v-h*.52)+' L'+(u+w*.42)+' '+(v-h*.58)+'Z','#eee5d1')+p('M'+(u+3)+' '+v+' L'+u+' '+(v-h)+' L'+(u+w*.38)+' '+(v-h*.44)+'Z','#4f666b')}
a+=mountain(-26,12,40,25)+mountain(23,15,46,28)+mountain(-1,34,65,35);
}
if(t.res==='brick'){
a+=p('M-55 14 L-34 -11 L-5 -24 L18 -17 L44 -2 L55 22 V50 H-55Z','#9f5e43')+p('M-55 25 L-27 4 L-3 4 L10 -6 L43 1 L55 19 L32 28 L5 20 L-25 34Z','#d08a62')+p('M-55 40 L-25 24 L7 31 L33 17 L56 31 V50 H-55Z','#b96d4d');
for(let n=0;n<9;n++){let u=(rnd()-.5)*94,v=(rnd()-.5)*66; a+=p('M'+u+' '+v+' l10 -5 9 5 -4 8 -13 1Z','#bd7954','#8d533d',.8)+p('M'+u+' '+v+' l10 -5 9 5 -9 3Z','#e5ac7c')}
}
if(t.res==='sheep'){
a+=p('M-55 -5 Q-20 -27 13 -8 T55 -10 V53 H-55Z','#8ba85d')+p('M-54 32 Q-20 1 11 22 T55 10 V55 H-54Z','#78984f')+p('M-55 27 Q-13 12 14 29 T55 21','none','#a8be76',3);
for(let n=0;n<25;n++){let u=(rnd()-.5)*101,v=(rnd()-.5)*95;a+=p('M'+u+' '+v+' l-2 -4 m2 4 l3 -4','none','#b9ce83',1)}
for(let [u,v] of [[-25,-18],[22,-14],[-29,26],[28,24]]){a+=ellipse(u+2,v+5,9,3,'#526c3a',.35)+p('M'+(u-4)+' '+(v+3)+' v6 m7 -6 v6','none','#554d3c',1.5)+ellipse(u,v,8,5.5,'#f4eed7')+ellipse(u-2,v-2,5,3.8,'#fff7e5')+ellipse(u+7,v,3,3.3,'#5d584a')}
}
if(t.res==='desert'){
for(let n=0;n<6;n++){let v=-45+n*18;a+=p('M-60 '+v+' Q-22 '+(v-23)+' 8 '+v+' T60 '+(v-6)+' V'+(v+13)+' Q25 '+(v+20)+' 0 '+(v+8)+' T-60 '+(v+15)+'Z',n%2?'#d8b576':'#cfa56b');a+=p('M-60 '+v+' Q-22 '+(v-23)+' 8 '+v+' T60 '+(v-6),'none','#ead19b',2)}
}
return a+'</g>'}
function house(v,c,legal){let x=v.x,y=v.y;let a='<g transform="translate('+x+' '+y+')"><ellipse cx="3" cy="8" rx="'+(v.level===2?18:12)+'" ry="5" fill="#152522" opacity=".55"/>';function model(u,w,scale,tower){return '<g transform="translate('+u+' '+w+') scale('+scale+')"><path d="M-10 0 L0 -5 L12 0 L12 10 L0 16 L-10 10Z" fill="'+c+'" stroke="#252b29" stroke-width="1"/><path d="M0 -5 L12 0 L12 10 L0 16Z" fill="#000" opacity=".27"/><path d="M-13 0 L-4 -13 L7 -8 L15 1 L0 7Z" fill="'+c+'" stroke="#222e2b" stroke-width="1.2"/><path d="M-13 0 L-4 -13 L0 7Z" fill="#fff" opacity=".24"/><path d="M-4 -13 L7 -8 L15 1 L0 7Z" fill="#111" opacity=".23"/><path d="M-7 5 L-3 7 V13 L-7 11Z" fill="#303c38"/><path d="M5 5 L9 3 V7 L5 9Z" fill="#ffe2a0" stroke="#573d26" stroke-width=".6"/>'+(tower?'<path d="M3 -12 V-24 L9 -27 L15 -24 V-12 L9 -9Z" fill="'+c+'" stroke="#252b29"/><path d="M9 -27 L15 -24 V-12 L9 -9Z" fill="#000" opacity=".3"/><path d="M1 -24 L9 -33 L17 -24 L9 -20Z" fill="'+c+'" stroke="#252b29"/><path d="M9 -33 L17 -24 L9 -20Z" fill="#000" opacity=".25"/>':'')+'</g>'}if(v.level===2)a+=model(-6,-8,.9,true)+model(6,-2,.9,false);else a+=model(0,-5,.85,false);if(legal)a+='<ellipse cx="0" cy="4" rx="18" ry="13" fill="none" stroke="#fff1a3" stroke-width="2" stroke-dasharray="4 3"/>';return a+'</g>'}
function render(){if(!S)return;let me=S.me,p=S.players[me],my=S.turn===me,ph=S.phase,can=my&&ph==='build';let phases={lobby:'Лобби · '+S.players.length+'/4',setupsettle:'Начальная расстановка: поселение',setuproad:'Начальная расстановка: дорога',roll:'Бросок кубиков',build:'Торговля и строительство',discard:'Сброс ресурсов',robber:'Перемещение разбойника',steal:'Кража ресурса',end:'Партия завершена'};
$('phase').textContent=ph==='end'?'Победитель: '+S.players[S.winner].name:phases[ph];$('sub').textContent=ph==='lobby'?'Пригласите друзей по коду':my?'Ваш ход':'Ход: '+S.players[S.turn].name;drawDice();$('players').innerHTML=S.players.map((u,j)=>'<div class="player '+(S.turn===j&&ph!=='lobby'?'active':'')+'"><strong style="color:'+u.color+'">'+esc(u.name)+(j===me?' (вы)':'')+'</strong><br><small>'+(u.bot?'🤖 Компьютер':u.online?'🟢 В сети':'⚪ Не в сети')+'</small><p>★ '+u.points+' · 🃏 '+u.total+'</p><small>Дорога '+u.roads+' · Рыцари '+u.knights+'</small></div>').join('');$('roominfo').innerHTML='<p class="muted">Код комнаты</p><h2 style="letter-spacing:3px;margin:5px 0 10px">'+esc(S.code)+'</h2>';
$('score').textContent=p.points+' / 10 очков';$('hand').innerHTML=R.map(r=>'<div class="resource" style="background:'+F[r]+'"><span>'+I[r]+' '+N[r]+'</span><strong>'+p.hand[r]+'</strong></div>').join('');
$('devs').innerHTML=p.dev.concat(p.newdev).map((d,j)=>'<button class="alt" '+(j>=p.dev.length||d==='vp'||!my||S.played||!['roll','build'].includes(ph)?'disabled':'')+' onclick="playDev(\''+d+'\')">'+D[d]+(j>=p.dev.length?' · новая':'')+'</button>').join('');
$('primary').innerHTML=ph==='lobby'?(me===0?'<button '+(S.players.length<3?'disabled':'')+' onclick="act(\'start\')">Начать игру</button>'+(S.players.length<4?'<button class="alt" onclick="act(\'addbot\')">+ Бот</button>':'')+(S.players.at(-1).bot?'<button class="alt" onclick="act(\'removebot\')">− Бот</button>':''):'<small>Ожидание создателя</small>'):my&&ph==='roll'?'<span class="muted">Нажми на кубики над полем</span>':can?'<button onclick="act(\'end\')">Завершить ход</button>':'';
$('hint').textContent=ph==='lobby'?'Нужно 3–4 игрока. Пригласите друзей или добавьте ботов.':!my&&ph!=='discard'?'Ожидайте свой ход.':ph==='setupsettle'?'Нажмите на подсвеченную вершину гекса.':ph==='setuproad'?'Выберите ребро рядом с новым поселением.':ph==='robber'?'Выберите новый гекс для разбойника.':ph==='build'?'Выберите действие и место на карте.':ph==='discard'?'Игроки с избытком ресурсов должны сбросить карты.':'';
$('build').innerHTML=[['road','Дорога','🌲 🧱'],['settle','Поселение','🌲 🧱 🐑 🌾'],['city','Город','🌾×2 ⛰×3'],['dev','Карта развития','🐑 🌾 ⛰']].map(([m,t,c])=>'<button class="alt '+(mode===m?'chosen':'')+'" '+(!can?'disabled':'')+' onclick="'+(m==='dev'?'act(\'dev\')':'selectMode(\''+m+'\')')+'">'+t+'<br><small>'+c+'</small></button>').join('');
let special='';if(ph==='discard'&&S.discard[me])special='<p>Сбросьте '+S.discard[me]+' карт:</p><div class="trade">'+R.map(r=>'<label>'+I[r]+'<input id="dis_'+r+'" type="number" min="0" max="'+p.hand[r]+'" value="0"></label>').join('')+'</div><button onclick="discard()">Сбросить</button>';if(my&&ph==='steal')special='<p>У кого украсть?</p>'+S.targets.map(i=>'<button class="alt" onclick="act(\'steal\',{target:'+i+'})">'+esc(S.players[i].name)+'</button>').join('');if($('special').dataset.state!==special){$('special').innerHTML=special;$('special').dataset.state=special}
$('offers').innerHTML=S.offers.filter(o=>o.target===undefined||o.target===me||o.p===me).map(o=>{const fmt=x=>Object.entries(x).map(([r,n])=>n+' '+I[r]).join(' ');let out='<div class="offerbox"><strong>'+esc(S.players[o.p].name)+'</strong><div class="exchange">'+fmt(o.give)+' <span>⇄</span> '+fmt(o.want)+'</div>';if(o.p===me){out+='<button class="alt" onclick="act(\'canceloffer\')">Отменить</button>';S.players.forEach((u,j)=>{if(!u.bot)return;let a=o.replies?.[j];let status=a?.status||'wait';out+='<div class="reply '+status+'"><b>'+esc(u.name)+'</b><small>'+esc(a?.reason||'Думает…')+'</small>';if(a&&status!=='no'){let enough=Object.entries(a.give).every(([r,n])=>p.hand[r]>=n);out+='<div class="exchange">'+fmt(a.give)+' ⇄ '+fmt(a.want)+'</div><button '+(!enough?'disabled':'')+' onclick="act(\'acceptbot\',{id:\''+o.id+'\',bot:'+j+'})">'+(status==='counter'?'Принять встречное':'Заключить сделку')+'</button>';}out+='</div>'})}else{out+='<div class="row"><button onclick="act(\'accept\',{id:\''+o.id+'\'})">Принять</button>'+(o.target===me?'<button class="alt" onclick="act(\'decline\',{id:\''+o.id+'\'})">Отказать</button>':'')+'</div>';if(o.expires)out+='<small>Предложение действует ограниченное время</small>'}return out+'</div>'}).join('');$('log').innerHTML=S.log.slice().reverse().map(l=>'<div>'+esc(l)+'</div>').join('');$('chat').innerHTML=S.chat.map(c=>'<p><b>'+esc(c[0])+':</b> '+esc(c[1])+'</p>').join('');
let svg='<defs>'+pfHexDefs(99,114)+'<clipPath id="pfSeaClip"><polygon points="0,-57 49.36,-28.5 49.36,28.5 0,57 -49.36,28.5 -49.36,-28.5"/></clipPath>'+Object.entries({wood:['#6f9662','#426849'],brick:['#d69a72','#a35e45'],sheep:['#b0c57a','#77944e'],wheat:['#e8c46b','#c79b42'],ore:['#a8b5a8','#75878a'],desert:['#e8c994','#c6a16c']}).map(([r,c])=>'<linearGradient id="land-'+r+'" x1="0" y1="0" x2="1" y2="1"><stop stop-color="'+c[0]+'"/><stop offset="1" stop-color="'+c[1]+'"/></linearGradient>').join('')+'<pattern id="grain" width="7" height="7" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".65" fill="#fff"/><circle cx="4" cy="5" r=".65" fill="#29251a"/></pattern><pattern id="waves" width="70" height="32" patternUnits="userSpaceOnUse"><path d="M0 16 Q18 6 35 16 T70 16" fill="none" stroke="#aadce3" stroke-opacity=".055" stroke-width="1.5"/></pattern><filter id="islandshadow" x="-25%" y="-25%" width="150%" height="150%"><feGaussianBlur stdDeviation="9"/></filter><linearGradient id="cliff" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#b39a69"/><stop offset="1" stop-color="#4e4c40"/></linearGradient></defs><rect width="700" height="590" fill="url(#waves)"/>'; 
// Decorative sea tiles are outside the playable island: no changes to board or rules.
for(let q=-4;q<=4;q++)for(let r=-4;r<=4;r++){if(Math.max(Math.abs(q),Math.abs(r),Math.abs(q+r))<=2)continue;let x=350+Math.sqrt(3)*57*(q+r/2),y=295+85.5*r;if(x<-50||x>750||y<-57||y>647)continue;svg+='<g pointer-events="none" transform="translate('+x+' '+y+')" clip-path="url(#pfSeaClip)"><use href="#pfHex-sea"/></g>';}
let coast=S.es.filter(e=>e.count===1).map(e=>[S.vs[e.a],S.vs[e.b]]);let coastalPoints=[...new Map(coast.flat().map(v=>[v.x+','+v.y,v])).values()].sort((a,b)=>Math.atan2(a.y-295,a.x-350)-Math.atan2(b.y-295,b.x-350));let outline=coastalPoints.map(v=>v.x+','+v.y).join(' ');svg+='<polygon points="'+outline+'" fill="#0b2c38" transform="translate(0 17)" filter="url(#islandshadow)" opacity=".8"/><polygon points="'+outline+'" fill="#80c9bb" stroke="#a9d8bd" stroke-width="18" stroke-linejoin="round" opacity=".48"/><polygon points="'+outline+'" fill="#c6b58a" stroke="#e0c99a" stroke-width="7" stroke-linejoin="round"/>';coast.forEach(([a,b])=>{if((a.y+b.y)/2>295)svg+='<polygon points="'+a.x+','+a.y+' '+b.x+','+b.y+' '+b.x+','+(b.y+9)+' '+a.x+','+(a.y+9)+'" fill="url(#cliff)" stroke="#776f51" stroke-width=".6"/>'});
S.tiles.forEach((t,k)=>{let poly=t.v.map(v=>S.vs[v].x+','+S.vs[v].y).join(' ');svg+='<g class="clickable" onclick="mapClick(\'tile\','+k+')"><polygon class="land" points="'+poly+'" fill="url(#land-'+t.res+')"/><clipPath id="clip'+k+'"><polygon points="'+poly+'"/></clipPath><g clip-path="url(#clip'+k+')">'+terrain(t,k)+'<polygon points="'+poly+'" fill="url(#grain)" opacity=".09" pointer-events="none"/></g>';if(t.n)svg+='<circle cx="'+t.x+'" cy="'+(t.y+15)+'" r="15" fill="#fff3d4" stroke="#715b3d" stroke-width="1.6"/><text x="'+t.x+'" y="'+(t.y+21)+'" text-anchor="middle" font-size="17" font-weight="bold" fill="'+([6,8].includes(t.n)?'#a32b22':'#302516')+'">'+t.n+'</text>';if(S.robber===k)svg+='<circle cx="'+(t.x+23)+'" cy="'+(t.y-19)+'" r="11" fill="#20272c" stroke="white"/><text x="'+(t.x+23)+'" y="'+(t.y-15)+'" text-anchor="middle" fill="white" font-size="11">R</text>';svg+='</g>'});
S.ports.forEach(o=>{let a=S.vs[o.a],b=S.vs[o.b],x=(a.x+b.x)/2,y=(a.y+b.y)/2,dx=(x-350)*.17,dy=(y-295)*.17;svg+='<path d="M'+a.x+' '+a.y+' L'+(x+dx)+' '+(y+dy)+' L'+b.x+' '+b.y+'" stroke="#e9d8b0" stroke-width="2" fill="none"/><text x="'+(x+dx*1.35)+'" y="'+(y+dy*1.35+4)+'" fill="#fff1d0" text-anchor="middle" font-size="13">'+(o.res==='any'?'3:1':I[o.res]+'2:1')+'</text>'});
S.es.forEach((e,k)=>{let a=S.vs[e.a],b=S.vs[e.b],legal=my&&(ph==='setuproad'||can&&mode==='road')&&S.legalE.includes(k),line=(color,width,offset=0,extra='')=>'<line x1="'+a.x+'" y1="'+(a.y+offset)+'" x2="'+b.x+'" y2="'+(b.y+offset)+'" stroke="'+color+'" stroke-width="'+width+'" stroke-linecap="round" '+extra+'/>';if(e.p!==null){let c=S.players[e.p].color;svg+=line('#182a28',11,3)+line('#263330',10,1)+line(c,7,0)+line('#fff',1.7,-2,'opacity=".36"')}else if(legal){svg+=line('#382f20',7,1,'opacity=".7"')+line('#fff0ad',5,0,'stroke-dasharray="6 5"')+line('transparent',20,0,'class="edge" onclick="mapClick(\'e\','+k+')"')}});S.vs.forEach((v,k)=>{let legal=my&&((ph==='setupsettle'||can&&mode==='settle')&&S.legalV.includes(k)||can&&mode==='city'&&v.p===me&&v.level===1);if(v.p!==null){svg+='<g class="vertex" onclick="mapClick(\'v\','+k+')">'+house(v,S.players[v.p].color,legal)+'</g>'}else if(legal)svg+='<g class="vertex" onclick="mapClick(\'v\','+k+')"><circle cx="'+v.x+'" cy="'+v.y+'" r="9" fill="#332d21" opacity=".6"/><circle cx="'+v.x+'" cy="'+v.y+'" r="5.8" fill="#ffe5a0" stroke="#fff6d8" stroke-width="1.5"/><circle cx="'+v.x+'" cy="'+v.y+'" r="14" fill="transparent"/></g>'});$('map').innerHTML=svg;
}
function discard(){act('discard',{cards:Object.fromEntries(R.map(r=>[r,+$('dis_'+r).value]))})}
function playDev(card){act('play',{card,r:$('give').value,w:$('want').value})}
$('msg').addEventListener('keydown',e=>{if(e.key==='Enter')chat()});try{let old=JSON.parse(localStorage.getItem('catanSession'));if(old&&(!$('code').value||$('code').value===old.code)){session=old;req({...session,action:'state'}).then(()=>openGame()).catch(()=>leave())}}catch(e){}
</script></body></html>'''
class Handler(BaseHTTPRequestHandler):
 def send(self,status,data,ctype='application/json; charset=utf-8'):
  b=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 def do_GET(self):
  if self.path.split('?')[0]=='/':self.send(200,HTML.encode(),'text/html; charset=utf-8')
  elif self.path.split('?')[0] in ('/icon.svg','/favicon.ico'):self.send(200,ICON_SVG.encode(),'image/svg+xml')
  elif self.path.split('?')[0] in ('/icon-180.png','/icon-192.png','/icon-512.png'):
   size=int(self.path.split('?')[0].split('-')[1].split('.')[0]);self.send(200,icon_png(size),'image/png')
  elif self.path=='/manifest.webmanifest':
   self.send(200,{'name':'Catan Online — Остров поселенцев','short_name':'Catan','start_url':'/','display':'standalone','background_color':'#19383d','theme_color':'#19383d','icons':[{'src':'/icon-192.png','sizes':'192x192','type':'image/png'},{'src':'/icon-512.png','sizes':'512x512','type':'image/png','purpose':'any'}]},'application/manifest+json')
  elif self.path=='/health':self.send(200,b'ok','text/plain')
  else:self.send(404,{'error':'Not found'})
 def do_POST(self):
  try:
   ck(self.path=='/api');n=int(self.headers.get('Content-Length','0'));ck(0<n<=10000);d=json.loads(self.rfile.read(n));ck(isinstance(d,dict));a=d.get('action')
   with LOCK:
    if a in ('create','join','solo'):
     name=str(d.get('name','')).strip();ck(1<=len(name)<=24,'Введите ник')
     if a in ('create','solo'):
      ck(len(ROOMS)<300,'Сервер заполнен');code=secrets.token_hex(3).upper()
      while code in ROOMS:code=secrets.token_hex(3).upper()
      ROOMS[code]=board()
     else:code=str(d.get('code','')).upper();ck(code in ROOMS,'Комната не найдена')
     g=ROOMS[code];ck(g['phase']=='lobby' and len(g['players'])<4,'Комната закрыта или заполнена');p=player(name,len(g['players']));g['players'].append(p);out={'code':code,'token':p['token']}
     if a=='solo':
      count=3 if d.get('bots')==3 else 2
      for _ in range(count):bot_player(g)
      move(g,0,dict(action='start'))
    else:
     code=str(d.get('code','')).upper();ck(code in ROOMS,'Комната не найдена');g=ROOMS[code];i=next((j for j,p in enumerate(g['players']) if p['token']==d.get('token')),None);ck(i is not None,'Сессия не найдена');g['players'][i]['seen']=time.time()
     if a!='state':move(g,i,d)
     else:tick_bots(g)
     out=json.loads(json.dumps(view(g,i,code)))
   self.send(200,out)
  except (ValueError,TypeError,KeyError,IndexError) as e:self.send(400,{'error':str(e) or 'Недопустимое действие'})
if __name__=='__main__':
 ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8000'))),Handler).serve_forever()
