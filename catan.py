import os,json,random,math,time,secrets,threading,urllib.request,urllib.parse,zipfile,io,re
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
HTML=r'''<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Catan Online — Остров поселенцев</title><style>
*{box-sizing:border-box}body{margin:0;background:#101b25;color:#efe9d9;font:15px system-ui,Arial,sans-serif}button,input,select{font:inherit}button{cursor:pointer;border:0;border-radius:8px;padding:10px 14px;background:#d9a64d;color:#20170a;font-weight:700}button:hover{filter:brightness(1.13)}button:disabled{opacity:.42;cursor:not-allowed}.alt{background:#304350;color:#f5eee1}input,select{background:#14232e;color:#fff;border:1px solid #485762;border-radius:8px;padding:9px;min-width:0}header{display:flex;align-items:center;justify-content:space-between;padding:18px 24px;background:#182a36;border-bottom:1px solid #3c4b50;gap:12px}h1,h2,h3,p{margin:0}h1{font:700 29px Georgia,serif;color:#f2ca78;letter-spacing:1px}small,.muted{color:#acbdc4}.menu{max-width:650px;margin:9vh auto;padding:32px;background:#1a2e3b;border:1px solid #4b6269;border-radius:20px;box-shadow:0 12px 40px #0005}.menu h2{font:700 42px Georgia,serif;color:#f5d389;margin:10px 0}.menu p{line-height:1.6;margin:12px 0}.menu input{width:100%;margin:7px 0}.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.layout{display:grid;grid-template-columns:205px minmax(0,1fr) 280px;gap:12px;padding:12px;max-width:1600px;margin:auto}.panel{background:#1b2c37;border:1px solid #344b57;border-radius:13px;padding:13px;min-width:0}.panel h3{margin:3px 0 12px;color:#e3c485}.board{background:radial-gradient(ellipse,#307c91,#17445e 68%,#153347);border-radius:14px;overflow:hidden}.board svg{width:100%;display:block;max-height:68vh;min-height:290px}.status{background:#253d48;padding:12px;border-radius:10px;display:flex;justify-content:space-between;gap:8px;margin-bottom:10px}.player{border:1px solid #3f515d;border-radius:9px;padding:10px;margin-bottom:8px}.player.active{border-color:#e8bc66;background:#33404a}.cards{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0}.resource{display:grid;place-items:center;min-width:54px;padding:8px 7px;border-radius:8px;color:#fff;flex:1}.resource strong{font-size:21px}.actions{display:grid;grid-template-columns:1fr 1fr;gap:7px}.actions button{font-size:13px;padding:9px 5px}.chosen{outline:2px solid #fff}.log{height:130px;overflow:auto;font-size:12px;color:#b8c5c6;line-height:1.6}.trade{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin:8px 0}.trade input{width:100%}.error{color:#ffb1a3;min-height:22px;padding:6px 0}.dice{font-size:25px;white-space:nowrap}.hint{font-size:13px;line-height:1.5;margin:8px 0;color:#d6d4bb}.land{stroke:#d9ba78;stroke-width:2}.edge{cursor:pointer;stroke-linecap:round}.vertex,.clickable{cursor:pointer}.chat{max-height:100px;overflow:auto;font-size:12px}.hide{display:none!important}@media(max-width:1100px){.layout{grid-template-columns:170px minmax(0,1fr)}.right{grid-column:1/-1}}@media(max-width:650px){header{padding:10px}h1{font-size:20px}.layout{display:flex;flex-direction:column;padding:7px}.left{order:2}.right{order:3}.board svg{min-height:270px;max-height:none}.menu{margin:20px 10px;padding:20px}.menu h2{font-size:34px}}

.solo{margin-top:20px;padding:14px;background:#142831;border:1px solid #536a64;border-radius:12px}.solo small{display:block;letter-spacing:1.5px;margin-bottom:8px}.board{background:radial-gradient(ellipse at 42% 32%,#367d88,#153d50 66%,#0a2638);border:1px solid #597c81;box-shadow:inset 0 0 50px #06141c88,0 8px 20px #0005}.land{stroke:#d9bd82;stroke-width:1.8;stroke-linejoin:round}.player{box-shadow:inset 0 1px #ffffff0a}.resource{border:1px solid #ffffff2a;box-shadow:inset 0 1px #ffffff40,0 3px 4px #0004}.menu{background:radial-gradient(ellipse at 10% 0%,#304b48,#172d3a 75%)}button{box-shadow:0 2px 3px #0004}header{background:linear-gradient(100deg,#152b37,#233b40)}.edge{filter:drop-shadow(0 2px 1px #172027)}.vertex{filter:drop-shadow(0 2px 1px #101b25)} 

body{background:radial-gradient(ellipse at 40% -10%,#2b4240,#101d28 65%);color:#f3e8cd}.layout{grid-template-columns:190px minmax(0,1fr) 302px;gap:14px}.panel{background:linear-gradient(145deg,#293d43,#152932);border-color:#526465;box-shadow:0 6px 16px #0003}.board{position:relative;background:radial-gradient(ellipse at 49% 45%,#69b2a1 0%,#2a7f87 34%,#164e6b 66%,#102b44 100%);border:1px solid #6b9292;box-shadow:inset 0 0 60px #06141c80,0 12px 30px #0006}.board svg{max-height:73vh}.land{stroke:#d9bd82;stroke-width:1.6}.status{border:1px solid #56706d;background:linear-gradient(120deg,#304b4d,#203742)}.menu{border-color:#9c895c;background:radial-gradient(ellipse at 20% 5%,#4b5c45,#18303b 65%)}.offerbox{padding:10px;margin:9px 0;background:#11262c;border:1px solid #607c71;border-radius:10px}.exchange{font-size:19px;font-weight:bold;margin:7px 0}.exchange span{color:#e5ba68}.reply{padding:9px 7px;margin-top:8px;border-left:3px solid #84949b;background:#ffffff06;border-radius:4px}.reply small{display:block;margin:4px 0}.reply.yes{border-color:#74b784}.reply.counter{border-color:#e9b65b}.reply.no{border-color:#d27664}.reply button{font-size:12px;padding:7px}.tradelegend{display:flex;justify-content:space-between;font-size:11px;color:#a8b9b9}.vertex:hover{filter:drop-shadow(0 0 6px #fff3b0)}@media(max-width:1100px){.layout{grid-template-columns:170px minmax(0,1fr)}}@media(max-width:650px){.layout{display:flex}.board svg{max-height:none}}

.arttag{position:absolute;left:12px;top:10px;font-size:10px;letter-spacing:1.6px;text-transform:uppercase;color:#b8d7ce;pointer-events:none;z-index:1}.board{background:radial-gradient(ellipse at 48% 46%,#63aca2 0%,#247687 40%,#143b5b 79%,#0d2b45);border-color:#82a29a}.land{stroke:#d9bd82;stroke-width:1.5}.vertex{filter:drop-shadow(0 2px 2px #101b25)}
</style><script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.169.0/build/three.module.js","three/addons/":"https://cdn.jsdelivr.net/npm/three@0.169.0/examples/jsm/"}}</script></head><body><header><div><h1>CATAN · ONLINE</h1><small>Остров поселенцев · неофициальная игра</small></div><div class="row"><button class="alt" onclick="document.getElementById('rules').showModal()">Правила</button><button class="alt hide" id="leave" onclick="leave()">Выйти</button></div></header>
<div id="menu" class="menu"><small>МНОГОПОЛЬЗОВАТЕЛЬСКАЯ СТРАТЕГИЯ</small><h2>Остров ждёт.</h2><p>Осваивайте землю, торгуйте ресурсами и стройте города. Соберите друзей и первым наберите 10 победных очков.</p><input id="nick" placeholder="Ваш ник" maxlength="24"><button onclick="enter(true)" style="width:100%">Создать комнату с друзьями</button><div class="solo"><small>ОДИНОЧНАЯ ИГРА</small><div class="row"><select id="botcount" style="flex:1"><option value="2">2 бота · 3 игрока</option><option value="3" selected>3 бота · 4 игрока</option></select><button onclick="enter('solo')">⚔ Играть с ботами</button></div></div><p class="muted">Уже есть приглашение?</p><div class="row"><input id="code" placeholder="Код комнаты" maxlength="6" style="flex:1"><button class="alt" onclick="enter(false)">Войти</button></div><div class="error" id="menuerr"></div></div>
<div id="game" class="layout hide"><aside class="panel left"><h3>Игроки</h3><div id="players"></div><div id="roominfo"></div><button class="alt" onclick="invite()">Пригласить друзей</button></aside><main><div class="status"><div><strong id="phase"></strong><p id="sub" class="muted"></p></div><div id="dice" class="dice"></div></div><div class="board"><div class="arttag" id="arttag">Остров · объёмная графика</div><svg id="map" viewBox="0 0 700 590"></svg></div><div class="panel" style="margin-top:10px"><div class="row" style="justify-content:space-between"><strong>Ваши ресурсы</strong><small id="score"></small></div><div id="hand" class="cards"></div><div id="devs" class="row"></div></div></main><aside class="panel right"><h3>Управление</h3><div id="primary" class="row"></div><p class="hint" id="hint"></p><div id="build" class="actions"></div><div class="error" id="err"></div><div id="special"></div><h3>Торговля</h3><div class="trade"><select id="give"></select><select id="want"></select><input id="x" type="number" value="1" min="1" max="19"><input id="y" type="number" value="1" min="1" max="19"></div><div class="row"><button class="alt" onclick="trade('bank')">Банк / порт</button><button class="alt" onclick="trade('offer')">Предложить</button></div><div id="offers"></div><div class="tradelegend"><span>Отдаю →</span><span>← Получаю</span></div><h3 style="margin-top:16px">Журнал партии</h3><div id="log" class="log"></div><h3 style="margin-top:12px">Чат комнаты</h3><div class="chat" id="chat"></div><div class="row"><input id="msg" placeholder="Сообщение" maxlength="250" style="flex:1;width:90px"><button class="alt" onclick="chat()">➤</button></div></aside></div>
<dialog id="rules" style="background:#223541;color:#fff;border:1px solid #a68a54;border-radius:15px;max-width:570px;padding:22px"><h2>Правила игры</h2><p style="line-height:1.7;margin:15px 0">3–4 игрока. Сначала каждый размещает два поселения и две дороги в обратном порядке. Поселения не могут находиться на соседних вершинах. На втором поселении выдаются соседние ресурсы. Каждый ход бросьте два кубика: подходящие гексы производят ресурсы для поселений (1) и городов (2). При 7 игроки с более чем 7 картами сбрасывают половину, активный игрок перемещает разбойника и крадёт карту у соседа. Разбойник блокирует добычу. Торгуйте с банком (4:1), портами (3:1 или 2:1) и соперниками. Дорога: дерево + глина. Поселение: дерево, глина, шерсть, зерно. Город: 2 зерна + 3 руды. Карта развития: шерсть, зерно, руда. Самая длинная дорога (от 5) и крупнейшая армия (от 3 рыцарей) дают по 2 очка. Победа — 10 очков в свой ход. Комнаты временные: перезапуск сервера сбрасывает партию.</p><button onclick="document.getElementById('rules').close()">Закрыть</button></dialog>
<script>
const $=id=>document.getElementById(id),R=['wood','brick','sheep','wheat','ore'],N={wood:'Дерево',brick:'Глина',sheep:'Шерсть',wheat:'Зерно',ore:'Руда',desert:'Пустыня'},I={wood:'🌲',brick:'🧱',sheep:'🐑',wheat:'🌾',ore:'⛰',desert:'🏜'},F={wood:'#386c42',brick:'#aa563b',sheep:'#83a950',wheat:'#d3a643',ore:'#7d8b8d',desert:'#cbb47b'},D={knight:'Рыцарь',vp:'Победное очко',roads:'Две дороги',plenty:'Изобилие',monopoly:'Монополия'};let session=null,S=null,mode='',busy=false,timer=null;
function esc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
for(let id of ['give','want'])$(id).innerHTML=R.map(r=>'<option value="'+r+'">'+N[r]+'</option>').join('');$('want').selectedIndex=1;$('code').value=new URLSearchParams(location.search).get('room')||'';$('nick').value=localStorage.getItem('catanNick')||'';
async function req(data){let res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});let j=await res.json();if(!res.ok)throw Error(j.error||'Ошибка сервера');return j}
async function enter(create){try{let name=$('nick').value.trim();if(!name)throw Error('Введите ник');let j=await req({action:create==='solo'?'solo':create?'create':'join',bots:+$('botcount').value,name,code:$('code').value.trim().toUpperCase()});session={code:j.code,token:j.token};localStorage.setItem('catanSession',JSON.stringify(session));localStorage.setItem('catanNick',name);openGame()}catch(e){$('menuerr').textContent=e.message}}
function openGame(){$('menu').classList.add('hide');$('game').classList.remove('hide');$('leave').classList.remove('hide');poll();clearInterval(timer);timer=setInterval(poll,1300)}
function leave(){clearInterval(timer);session=null;S=null;mode='';localStorage.removeItem('catanSession');$('menu').classList.remove('hide');$('game').classList.add('hide');$('leave').classList.add('hide')}
async function poll(){if(!session||busy)return;busy=true;try{let s=await req({...session,action:'state'});if(session){S=s;render()}}catch(e){$('err').textContent=e.message}finally{busy=false}}
async function act(action,extra={}){if(!session||busy)return;busy=true;try{S=await req({...session,action,...extra});$('err').textContent='';render()}catch(e){$('err').textContent=e.message}finally{busy=false}}
function invite(){let u=location.origin+'/?room='+session.code;if(navigator.clipboard)navigator.clipboard.writeText(u).then(()=>{$('err').textContent='Ссылка скопирована'}).catch(()=>prompt('Ссылка для друзей',u));else prompt('Ссылка для друзей',u)}
function trade(a){act(a,{give:$('give').value,want:$('want').value,x:+$('x').value,y:+$('y').value})}
function chat(){let text=$('msg').value.trim();if(text){act('chat',{text});$('msg').value=''}}
function selectMode(m){mode=m;render()}
function mapClick(type,id){if(!S||S.turn!==S.me)return;if(S.phase==='setupsettle'&&type==='v')act('settle',{v:id});else if(S.phase==='setuproad'&&type==='e')act('road',{e:id});else if(S.phase==='robber'&&type==='tile')act('robber',{tile:id});else if(S.phase==='build'){if(type==='e'&&mode==='road')act('road',{e:id});if(type==='v'&&['settle','city'].includes(mode))act(mode,{v:id})}}
function terrain(t,k){let art=window.CATAN_ART?.[t.res];if(art)return '<image href="'+art+'" x="'+(t.x-48)+'" y="'+(t.y-52)+'" width="96" height="96" pointer-events="none"/>';let x=t.x,y=t.y;let a='<g pointer-events="none" transform="translate('+x+' '+y+')">';let seed=k*193+27;function rnd(){seed=(seed*1664525+1013904223)>>>0;return seed/4294967296} 
function tree(u,v,z){return '<ellipse cx="'+(u+3)+'" cy="'+(v+2)+'" rx="'+(z*.65)+'" ry="'+(z*.25)+'" fill="#152e27" opacity=".45"/><path d="M'+u+' '+(v-z*1.35)+' l-'+(z*.56)+' '+(z*.92)+' h'+(z*.23)+' l-'+(z*.48)+' '+(z*.65)+' h'+(z*1.62)+' l-'+(z*.48)+' -'+(z*.65)+' h'+(z*.23)+'Z" fill="#123d2e" stroke="#234a32" stroke-width=".5"/><path d="M'+u+' '+(v-z*1.35)+' l-'+(z*.56)+' '+(z*.92)+' h'+(z*.23)+' l-'+(z*.48)+' '+(z*.65)+' h'+(z*.81)+'Z" fill="#78a457" opacity=".8"/><rect x="'+(u-1.5)+'" y="'+v+'" width="3" height="4" fill="#6c4a2d"/>'}
if(t.res==='wood'){for(let i=0;i<19;i++){let u=(rnd()-.5)*68,v=(rnd()-.5)*62;if(Math.abs(u)<16&&Math.abs(v)<16)continue;a+=tree(u,v,8+rnd()*5)}}
if(t.res==='brick'){for(let i=0;i<7;i++){let u=-35+(i%3)*25+rnd()*6,v=-29+Math.floor(i/3)*22;a+='<path d="M'+u+' '+v+' l13 -9 14 7 -3 13 -23 2Z" fill="#8c3d2e" stroke="#c27b50"/><path d="M'+u+' '+v+' l13 -9 14 7 -13 4Z" fill="#e2a36f"/><path d="M'+(u+3)+' '+(v+5)+' l17 -4" stroke="#f6c49b" opacity=".55"/>'}}
if(t.res==='ore'){for(let i=0;i<5;i++){let u=-32+i*15,v=-3+(i%2)*12,z=22+rnd()*13;a+='<path d="M'+(u-z*.66)+' '+(v+z*.55)+' L'+u+' '+(v-z)+' '+(u+z*.8)+' '+(v+z*.55)+'Z" fill="#46535e" stroke="#b3b0a4" stroke-width=".6"/><path d="M'+u+' '+(v-z)+' L'+(u-z*.66)+' '+(v+z*.55)+' '+u+' '+(v+z*.55)+'Z" fill="#8d9ba4"/><path d="M'+u+' '+(v-z)+' l-'+(z*.24)+' '+(z*.55)+' '+(z*.24)+' -'+(z*.09)+' '+(z*.16)+' '+(z*.12)+' '+(z*.14)+' -'+(z*.1)+'Z" fill="#ecede1"/>'}}
if(t.res==='wheat'){for(let i=0;i<12;i++){let u=-44+i*8;a+='<path d="M'+u+' -32 Q'+(u+12)+' 0 '+(u-4)+' 34" stroke="#80512c" stroke-width="2.4" opacity=".45" fill="none"/>';for(let j=0;j<4;j++){let v=-23+j*16;a+='<path d="M'+(u+3)+' '+v+' v9 m0 -5 l-3 -3 m3 1 l3 -4" stroke="#fbe19a" stroke-width="1.5" fill="none"/>'}}}
if(t.res==='sheep'){for(let i=0;i<12;i++){let u=(rnd()-.5)*80,v=(rnd()-.5)*70;a+='<path d="M'+u+' '+v+' l-2 -4 m2 4 l3 -5" stroke="#d4e5a0" opacity=".65"/>'}for(let [u,v] of [[-25,-18],[21,-16],[-24,22],[25,23]])a+='<ellipse cx="'+(u+2)+'" cy="'+(v+5)+'" rx="8" ry="3" fill="#466839" opacity=".55"/><ellipse cx="'+u+'" cy="'+v+'" rx="8" ry="5.5" fill="#f3eddb" stroke="#d1c9a9"/><circle cx="'+(u+8)+'" cy="'+(v-1)+'" r="3" fill="#554a43"/><path d="M'+(u-4)+' '+(v+4)+' v4 m7 -4 v4" stroke="#5d503b"/>'}
if(t.res==='desert'){for(let i=0;i<5;i++){let v=-29+i*14;a+='<path d="M-45 '+v+' Q-17 '+(v-17)+' 3 '+v+' T45 '+v+'" stroke="#b47e45" stroke-width="4" opacity=".33" fill="none"/><path d="M-45 '+(v-2)+' Q-17 '+(v-19)+' 3 '+(v-2)+' T45 '+(v-2)+'" stroke="#f3d9a3" opacity=".5" fill="none"/>'}}
return a+'</g>'}
function house(v,c,legal){let art=window.CATAN_ART?.[(v.level===2?'city':'house')+c];if(art){let size=v.level===2?54:43;return '<g><ellipse cx="'+v.x+'" cy="'+(v.y+3)+'" rx="'+(size*.29)+'" ry="'+(size*.13)+'" fill="'+c+'" stroke="'+(legal?'#fff5b4':'#203633')+'" stroke-width="'+(legal?3:1.5)+'"/><image href="'+art+'" x="'+(v.x-size/2)+'" y="'+(v.y-size*.75)+'" width="'+size+'" height="'+size+'" pointer-events="none"/><circle cx="'+v.x+'" cy="'+v.y+'" r="13" fill="transparent"/></g>'}let x=v.x,y=v.y;let a='<g transform="translate('+x+' '+y+')"><ellipse cx="3" cy="8" rx="'+(v.level===2?18:12)+'" ry="5" fill="#152522" opacity=".55"/>';function model(u,w,scale,tower){return '<g transform="translate('+u+' '+w+') scale('+scale+')"><path d="M-10 0 L0 -5 L12 0 L12 10 L0 16 L-10 10Z" fill="'+c+'" stroke="#252b29" stroke-width="1"/><path d="M0 -5 L12 0 L12 10 L0 16Z" fill="#000" opacity=".27"/><path d="M-13 0 L-4 -13 L7 -8 L15 1 L0 7Z" fill="'+c+'" stroke="#222e2b" stroke-width="1.2"/><path d="M-13 0 L-4 -13 L0 7Z" fill="#fff" opacity=".24"/><path d="M-4 -13 L7 -8 L15 1 L0 7Z" fill="#111" opacity=".23"/><path d="M-7 5 L-3 7 V13 L-7 11Z" fill="#303c38"/><path d="M5 5 L9 3 V7 L5 9Z" fill="#ffe2a0" stroke="#573d26" stroke-width=".6"/>'+(tower?'<path d="M3 -12 V-24 L9 -27 L15 -24 V-12 L9 -9Z" fill="'+c+'" stroke="#252b29"/><path d="M9 -27 L15 -24 V-12 L9 -9Z" fill="#000" opacity=".3"/><path d="M1 -24 L9 -33 L17 -24 L9 -20Z" fill="'+c+'" stroke="#252b29"/><path d="M9 -33 L17 -24 L9 -20Z" fill="#000" opacity=".25"/>':'')+'</g>'}if(v.level===2)a+=model(-6,-8,.9,true)+model(6,-2,.9,false);else a+=model(0,-5,.85,false);if(legal)a+='<ellipse cx="0" cy="4" rx="18" ry="13" fill="none" stroke="#fff1a3" stroke-width="2" stroke-dasharray="4 3"/>';return a+'</g>'}
function render(){if(!S)return;let me=S.me,p=S.players[me],my=S.turn===me,ph=S.phase,can=my&&ph==='build';let phases={lobby:'Лобби · '+S.players.length+'/4',setupsettle:'Начальная расстановка: поселение',setuproad:'Начальная расстановка: дорога',roll:'Бросок кубиков',build:'Торговля и строительство',discard:'Сброс ресурсов',robber:'Перемещение разбойника',steal:'Кража ресурса',end:'Партия завершена'};
$('phase').textContent=ph==='end'?'Победитель: '+S.players[S.winner].name:phases[ph];$('sub').textContent=ph==='lobby'?'Пригласите друзей по коду':my?'Ваш ход':'Ход: '+S.players[S.turn].name;$('dice').textContent=S.dice.map(x=>'⚀⚁⚂⚃⚄⚅'[x-1]).join(' ') +(S.dice.length?' = '+S.dice.reduce((a,b)=>a+b,0):'');$('players').innerHTML=S.players.map((u,j)=>'<div class="player '+(S.turn===j&&ph!=='lobby'?'active':'')+'"><strong style="color:'+u.color+'">'+esc(u.name)+(j===me?' (вы)':'')+'</strong><br><small>'+(u.bot?'🤖 Компьютер':u.online?'🟢 В сети':'⚪ Не в сети')+'</small><p>★ '+u.points+' · 🃏 '+u.total+'</p><small>Дорога '+u.roads+' · Рыцари '+u.knights+'</small></div>').join('');$('roominfo').innerHTML='<p class="muted">Код комнаты</p><h2 style="letter-spacing:3px;margin:5px 0 10px">'+esc(S.code)+'</h2>';
$('score').textContent=p.points+' / 10 очков';$('hand').innerHTML=R.map(r=>'<div class="resource" style="background:'+F[r]+'"><span>'+I[r]+' '+N[r]+'</span><strong>'+p.hand[r]+'</strong></div>').join('');
$('devs').innerHTML=p.dev.concat(p.newdev).map((d,j)=>'<button class="alt" '+(j>=p.dev.length||d==='vp'||!my||S.played||!['roll','build'].includes(ph)?'disabled':'')+' onclick="playDev(\''+d+'\')">'+D[d]+(j>=p.dev.length?' · новая':'')+'</button>').join('');
$('primary').innerHTML=ph==='lobby'?(me===0?'<button '+(S.players.length<3?'disabled':'')+' onclick="act(\'start\')">Начать игру</button>'+(S.players.length<4?'<button class="alt" onclick="act(\'addbot\')">+ Бот</button>':'')+(S.players.at(-1).bot?'<button class="alt" onclick="act(\'removebot\')">− Бот</button>':''):'<small>Ожидание создателя</small>'):my&&ph==='roll'?'<button onclick="act(\'roll\')">🎲 Бросить кубики</button>':can?'<button onclick="act(\'end\')">Завершить ход</button>':'';
$('hint').textContent=ph==='lobby'?'Нужно 3–4 игрока. Пригласите друзей или добавьте ботов.':!my&&ph!=='discard'?'Ожидайте свой ход.':ph==='setupsettle'?'Нажмите на подсвеченную вершину гекса.':ph==='setuproad'?'Выберите ребро рядом с новым поселением.':ph==='robber'?'Выберите новый гекс для разбойника.':ph==='build'?'Выберите действие и место на карте.':ph==='discard'?'Игроки с избытком ресурсов должны сбросить карты.':'';
$('build').innerHTML=[['road','Дорога','🌲 🧱'],['settle','Поселение','🌲 🧱 🐑 🌾'],['city','Город','🌾×2 ⛰×3'],['dev','Карта развития','🐑 🌾 ⛰']].map(([m,t,c])=>'<button class="alt '+(mode===m?'chosen':'')+'" '+(!can?'disabled':'')+' onclick="'+(m==='dev'?'act(\'dev\')':'selectMode(\''+m+'\')')+'">'+t+'<br><small>'+c+'</small></button>').join('');
let special='';if(ph==='discard'&&S.discard[me])special='<p>Сбросьте '+S.discard[me]+' карт:</p><div class="trade">'+R.map(r=>'<label>'+I[r]+'<input id="dis_'+r+'" type="number" min="0" max="'+p.hand[r]+'" value="0"></label>').join('')+'</div><button onclick="discard()">Сбросить</button>';if(my&&ph==='steal')special='<p>У кого украсть?</p>'+S.targets.map(i=>'<button class="alt" onclick="act(\'steal\',{target:'+i+'})">'+esc(S.players[i].name)+'</button>').join('');if($('special').dataset.state!==special){$('special').innerHTML=special;$('special').dataset.state=special}
$('offers').innerHTML=S.offers.filter(o=>o.target===undefined||o.target===me||o.p===me).map(o=>{const fmt=x=>Object.entries(x).map(([r,n])=>n+' '+I[r]).join(' ');let out='<div class="offerbox"><strong>'+esc(S.players[o.p].name)+'</strong><div class="exchange">'+fmt(o.give)+' <span>⇄</span> '+fmt(o.want)+'</div>';if(o.p===me){out+='<button class="alt" onclick="act(\'canceloffer\')">Отменить</button>';S.players.forEach((u,j)=>{if(!u.bot)return;let a=o.replies?.[j];let status=a?.status||'wait';out+='<div class="reply '+status+'"><b>'+esc(u.name)+'</b><small>'+esc(a?.reason||'Думает…')+'</small>';if(a&&status!=='no'){let enough=Object.entries(a.give).every(([r,n])=>p.hand[r]>=n);out+='<div class="exchange">'+fmt(a.give)+' ⇄ '+fmt(a.want)+'</div><button '+(!enough?'disabled':'')+' onclick="act(\'acceptbot\',{id:\''+o.id+'\',bot:'+j+'})">'+(status==='counter'?'Принять встречное':'Заключить сделку')+'</button>';}out+='</div>'})}else{out+='<div class="row"><button onclick="act(\'accept\',{id:\''+o.id+'\'})">Принять</button>'+(o.target===me?'<button class="alt" onclick="act(\'decline\',{id:\''+o.id+'\'})">Отказать</button>':'')+'</div>';if(o.expires)out+='<small>Предложение действует ограниченное время</small>'}return out+'</div>'}).join('');$('log').innerHTML=S.log.slice().reverse().map(l=>'<div>'+esc(l)+'</div>').join('');$('chat').innerHTML=S.chat.map(c=>'<p><b>'+esc(c[0])+':</b> '+esc(c[1])+'</p>').join('');
let svg='<defs>'+Object.entries({wood:['#70945a','#234b37'],brick:['#d99361','#853b32'],sheep:['#b8cd7d','#648944'],wheat:['#f4d276','#ac752f'],ore:['#b8c2c2','#687783'],desert:['#e9d0a1','#b99359']}).map(([r,c])=>'<linearGradient id="land-'+r+'" x1="0" y1="0" x2="1" y2="1"><stop stop-color="'+c[0]+'"/><stop offset="1" stop-color="'+c[1]+'"/></linearGradient>').join('')+'<pattern id="grain" width="7" height="7" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".65" fill="#fff"/><circle cx="4" cy="5" r=".65" fill="#29251a"/></pattern><pattern id="waves" width="70" height="32" patternUnits="userSpaceOnUse"><path d="M0 16 Q18 6 35 16 T70 16" fill="none" stroke="#aadce3" stroke-opacity=".12" stroke-width="1.5"/></pattern><filter id="islandshadow" x="-25%" y="-25%" width="150%" height="150%"><feGaussianBlur stdDeviation="9"/></filter><linearGradient id="cliff" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#b39a69"/><stop offset="1" stop-color="#4e4c40"/></linearGradient></defs><rect width="700" height="590" fill="url(#waves)"/>'; 
let coast=S.es.filter(e=>e.count===1).map(e=>[S.vs[e.a],S.vs[e.b]]);let coastalPoints=[...new Map(coast.flat().map(v=>[v.x+','+v.y,v])).values()].sort((a,b)=>Math.atan2(a.y-295,a.x-350)-Math.atan2(b.y-295,b.x-350));let outline=coastalPoints.map(v=>v.x+','+v.y).join(' ');svg+='<polygon points="'+outline+'" fill="#0b2c38" transform="translate(0 17)" filter="url(#islandshadow)" opacity=".8"/><polygon points="'+outline+'" fill="#80c9bb" stroke="#a9d8bd" stroke-width="18" stroke-linejoin="round" opacity=".48"/><polygon points="'+outline+'" fill="#c6b58a" stroke="#e0c99a" stroke-width="7" stroke-linejoin="round"/>';coast.forEach(([a,b])=>{if((a.y+b.y)/2>295)svg+='<polygon points="'+a.x+','+a.y+' '+b.x+','+b.y+' '+b.x+','+(b.y+9)+' '+a.x+','+(a.y+9)+'" fill="url(#cliff)" stroke="#776f51" stroke-width=".6"/>'});
S.tiles.forEach((t,k)=>{let poly=t.v.map(v=>S.vs[v].x+','+S.vs[v].y).join(' ');svg+='<g class="clickable" onclick="mapClick(\'tile\','+k+')"><polygon class="land" points="'+poly+'" fill="url(#land-'+t.res+')"/><clipPath id="clip'+k+'"><polygon points="'+poly+'"/></clipPath><g clip-path="url(#clip'+k+')">'+terrain(t,k)+'<polygon points="'+poly+'" fill="url(#grain)" opacity=".20" pointer-events="none"/></g>';if(t.n)svg+='<circle cx="'+t.x+'" cy="'+(t.y+15)+'" r="16" fill="#f8ebca" stroke="#805d32" stroke-width="2"/><text x="'+t.x+'" y="'+(t.y+21)+'" text-anchor="middle" font-size="17" font-weight="bold" fill="'+([6,8].includes(t.n)?'#a32b22':'#302516')+'">'+t.n+'</text>';if(S.robber===k)svg+='<circle cx="'+(t.x+23)+'" cy="'+(t.y-19)+'" r="11" fill="#20272c" stroke="white"/><text x="'+(t.x+23)+'" y="'+(t.y-15)+'" text-anchor="middle" fill="white" font-size="11">R</text>';svg+='</g>'});
S.ports.forEach(o=>{let a=S.vs[o.a],b=S.vs[o.b],x=(a.x+b.x)/2,y=(a.y+b.y)/2,dx=(x-350)*.17,dy=(y-295)*.17;svg+='<path d="M'+a.x+' '+a.y+' L'+(x+dx)+' '+(y+dy)+' L'+b.x+' '+b.y+'" stroke="#e9d8b0" stroke-width="2" fill="none"/><text x="'+(x+dx*1.35)+'" y="'+(y+dy*1.35+4)+'" fill="#fff1d0" text-anchor="middle" font-size="13">'+(o.res==='any'?'3:1':I[o.res]+'2:1')+'</text>'});
S.es.forEach((e,k)=>{let a=S.vs[e.a],b=S.vs[e.b],legal=my&&(ph==='setuproad'||can&&mode==='road')&&S.legalE.includes(k),line=(color,width,offset=0,extra='')=>'<line x1="'+a.x+'" y1="'+(a.y+offset)+'" x2="'+b.x+'" y2="'+(b.y+offset)+'" stroke="'+color+'" stroke-width="'+width+'" stroke-linecap="round" '+extra+'/>';if(e.p!==null){let c=S.players[e.p].color;svg+=line('#182a28',11,3)+line('#263330',10,1)+line(c,7,0)+line('#fff',1.7,-2,'opacity=".36"')}else if(legal){svg+=line('#382f20',7,1,'opacity=".7"')+line('#fff0ad',5,0,'stroke-dasharray="6 5"')+line('transparent',20,0,'class="edge" onclick="mapClick(\'e\','+k+')"')}});S.vs.forEach((v,k)=>{let legal=my&&((ph==='setupsettle'||can&&mode==='settle')&&S.legalV.includes(k)||can&&mode==='city'&&v.p===me&&v.level===1);if(v.p!==null){svg+='<g class="vertex" onclick="mapClick(\'v\','+k+')">'+house(v,S.players[v.p].color,legal)+'</g>'}else if(legal)svg+='<g class="vertex" onclick="mapClick(\'v\','+k+')"><circle cx="'+v.x+'" cy="'+v.y+'" r="9" fill="#332d21" opacity=".6"/><circle cx="'+v.x+'" cy="'+v.y+'" r="5.8" fill="#ffe5a0" stroke="#fff6d8" stroke-width="1.5"/><circle cx="'+v.x+'" cy="'+v.y+'" r="14" fill="transparent"/></g>'});$('map').innerHTML=svg;
}
function discard(){act('discard',{cards:Object.fromEntries(R.map(r=>[r,+$('dis_'+r).value]))})}
function playDev(card){act('play',{card,r:$('give').value,w:$('want').value})}
$('msg').addEventListener('keydown',e=>{if(e.key==='Enter')chat()});try{let old=JSON.parse(localStorage.getItem('catanSession'));if(old&&(!$('code').value||$('code').value===old.code)){session=old;req({...session,action:'state'}).then(()=>openGame()).catch(()=>leave())}}catch(e){}
</script><script type="module">
import * as T from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
const art=window.CATAN_ART={};
const renderer=new T.WebGLRenderer({alpha:true,antialias:true,preserveDrawingBuffer:true});
renderer.setSize(256,256);renderer.setClearColor(0,0);renderer.outputColorSpace=T.SRGBColorSpace;renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.25;
const scene=new T.Scene();scene.add(new T.HemisphereLight(0xffefd7,0x829aa1,2.1));let sun=new T.DirectionalLight(0xffe6bf,3.0);sun.position.set(-4,8,5);scene.add(sun);let rim=new T.DirectionalLight(0xc9e6ff,1.1);rim.position.set(6,4,-4);scene.add(rim);
const cam=new T.OrthographicCamera(-1.6,1.6,1.6,-1.6,.01,100);
const mats={};function mat(c){return mats[c]||(mats[c]=new T.MeshStandardMaterial({color:c,roughness:.88,flatShading:true}))}
function mesh(g,geo,c,x,y,z,rx=0,ry=0,rz=0){let m=new T.Mesh(geo,mat(c));m.position.set(x,y,z);m.rotation.set(rx,ry,rz);g.add(m);return m}
function box(g,c,x,y,z,w,h,d,ry=0){return mesh(g,new T.BoxGeometry(w,h,d),c,x,y,z,0,ry)}
function cone(g,c,x,y,z,r,h,n=7,ry=0){return mesh(g,new T.ConeGeometry(r,h,n),c,x,y,z,0,ry)}
function cyl(g,c,x,y,z,r,h,n=10,r2=r){return mesh(g,new T.CylinderGeometry(r2,r,h,n),c,x,y,z)}
function rock(g,c,x,y,z,r,h){let m=mesh(g,new T.IcosahedronGeometry(r,0),c,x,y,z,.2,.3,.2);m.scale.y=h/r;return m}
function tree(g,x,z,k=1){cyl(g,'#674829',x,.18*k,z,.05*k,.35*k,6);cone(g,'#1c5a37',x,.51*k,z,.24*k,.65*k,7,.2);cone(g,'#347b42',x,.76*k,z,.19*k,.55*k,7,.5);cone(g,'#6d9d4c',x,.98*k,z,.13*k,.44*k,7,.1)}
function broad(g,x,z,k=1){cyl(g,'#694726',x,.23*k,z,.05*k,.46*k,6);rock(g,'#3b793b',x,.55*k,z,.27*k,.29*k);rock(g,'#6a9c49',x-.10*k,.65*k,z-.06*k,.22*k,.24*k);rock(g,'#8ab451',x+.12*k,.60*k,z+.08*k,.18*k,.19*k)}
function patch(g,c,r=.99){cyl(g,'#795d3d',0,.015,0,r,.12,18);cyl(g,c,0,.09,0,r*.98,.09,18)}
function seeded(n){return ()=>{n=(n*1664525+1013904223)>>>0;return n/4294967296}}
function terrain3D(kind){
 let g=new T.Group(),r=seeded(kind.length*930+kind.charCodeAt(0)),colors={wood:'#567841',brick:'#aa6840',sheep:'#83a950',wheat:'#b9994a',ore:'#778270',desert:'#d8ba79'};patch(g,colors[kind]);
 if(kind==='wood'){
  for(let i=0;i<17;i++){let a=i*2.399,rad=.24+.69*Math.sqrt(i/17),x=Math.cos(a)*rad,z=Math.sin(a)*rad;if(i%4===0)broad(g,x,z,.75+r()*.4);else tree(g,x,z,.68+r()*.45)}
  for(let i=0;i<4;i++)rock(g,'#69745b',-.7+r()*1.4,.15,-.7+r()*1.4,.1,.07)
 }
 if(kind==='wheat'){
  for(let j=0;j<7;j++){let x=-.74+j*.245,z0=Math.sqrt(Math.max(0,.84*.84-x*x));box(g,'#80562e',x,.15,0,.055,.025,z0*1.9);
   for(let z=-z0+.06;z<z0;z+=.15){let xx=x+(r()-.5)*.11,h=.14+r()*.15;cyl(g,'#b68a38',xx,.15+h/2,z,.015,h,5);let ear=mesh(g,new T.SphereGeometry(.045,5,4),'#f8d46e',xx,.15+h,z,0,0,(r()-.5)*.45);ear.scale.y=1.9}
  }
  box(g,'#7c5030',.7,.28,.05,.22,.28,.20);cone(g,'#b16b3a',.7,.49,.05,.18,.18,4,Math.PI/4)
 }
 if(kind==='ore'){
  for(let [x,z,r0,h] of [[-.48,-.3,.44,1.0],[.15,-.32,.56,1.35],[.48,.24,.37,.78],[-.32,.41,.38,.63]]){cone(g,'#68747b',x,.12+h/2,z,r0,h,6,.22);cone(g,'#dadfd5',x,.12+h*.82,z,r0*.32,h*.36,6,.22);rock(g,'#92948a',x+.2,.22,z+.20,.17,.13)}
  for(let i=0;i<5;i++)rock(g,'#b1aa8d',(r()-.5)*1.5,.15,(r()-.5)*1.5,.11,.08)
 }
 if(kind==='brick'){
  for(let i=0;i<9;i++){let a=i*2.4,rad=.3+.45*r();rock(g,i%2?'#b66d45':'#87482f',Math.cos(a)*rad,.25+(.2*r()),Math.sin(a)*rad,.28+.13*r(),.20+.22*r())}
  for(let j=0;j<3;j++)for(let i=0;i<3;i++)box(g,'#d58b63',-.45+i*.14,.16+j*.07,.45,.13,.065,.09)
 }
 if(kind==='sheep'){
  for(let i=0;i<25;i++){let a=i*2.4,rad=.85*Math.sqrt(i/25);cone(g,'#a8bd65',Math.cos(a)*rad,.15,Math.sin(a)*rad,.035,.15,4)}
  for(let [x,z] of [[-.48,-.36],[.48,-.3],[-.30,.42],[.4,.40]]){let o=new T.Group();o.position.set(x,.12,z);o.rotation.y=r()*6;let body=mesh(o,new T.IcosahedronGeometry(.16,1),'#f5efdc',0,.19,0);body.scale.set(1.25,1,1);rock(o,'#493c32',.17,.23,0,.075,.08);for(let dx of [-.08,.08])for(let dz of [-.07,.07])box(o,'#55483b',dx,.07,dz,.036,.14,.036);g.add(o)}
  broad(g,0,-.7,.55)
 }
 if(kind==='desert'){
  for(let i=0;i<5;i++){let d=mesh(g,new T.SphereGeometry(.32,12,6),'#dca95e',-.6+i*.29,.14,Math.sin(i*1.7)*.35);d.scale.set(1,.27,.68)}
  rock(g,'#a38251',-.55,.16,.42,.13,.08);rock(g,'#b18d59',.56,.14,-.38,.1,.08)
 }
 return g
}
function building3D(c,city){
 let g=new T.Group();cyl(g,'#594e3f',0,.02,0,.66,.08,12);cyl(g,c,0,.085,0,.63,.07,12);
 function home(x,z,s,roof){
  let q=new T.Group();q.position.set(x,.12,z);q.scale.setScalar(s);box(q,'#e1caa3',0,.34,0,.66,.67,.59);box(q,'#796048',0,.06,0,.70,.13,.63);
  let rt=mesh(q,new T.CylinderGeometry(0,.54,.49,4,1),roof,0,.86,0,0,Math.PI/4);rt.scale.z=.93;
  box(q,'#755947',-.22,.34,.302,.048,.61,.025);box(q,'#755947',.22,.34,.302,.048,.61,.025);box(q,'#6c4a31',0,.2,.307,.14,.36,.025);box(q,'#415760',.18,.46,.307,.14,.16,.025);box(q,'#d9b175',.18,.46,.323,.022,.16,.015);box(q,'#644b3c',.19,.88,-.14,.11,.40,.12);g.add(q)
 }
 if(!city)home(0,0,1.16,c);
 else{home(-.28,.19,.82,c);home(.31,.16,.72,c);box(g,'#c9b894',0,.53,-.24,.44,.89,.45);box(g,'#8b8068',0,.93,-.24,.51,.12,.51);cone(g,c,0,1.18,-.24,.38,.55,4,Math.PI/4);box(g,'#5d655b',0,.66,.001,.12,.23,.015);for(let x of [-.43,.43])box(g,'#b3a185',x,.26,-.32,.16,.43,.65)}
 return g
}
function snap(g){let bounds=new T.Box3().setFromObject(g),size=bounds.getSize(new T.Vector3()),center=bounds.getCenter(new T.Vector3());let extent=Math.max(size.x,size.z,size.y)*1.28;cam.left=-extent/2;cam.right=extent/2;cam.top=extent/2;cam.bottom=-extent/2;cam.position.copy(center).add(new T.Vector3(3.0,5.2,5.8));cam.lookAt(center);cam.updateProjectionMatrix();scene.add(g);renderer.render(scene,cam);let uri=renderer.domElement.toDataURL('image/png');scene.remove(g);return uri}
function repaint(label){document.getElementById('arttag').textContent=label;if(typeof render==='function'&&typeof S!=='undefined'&&S)render()}
for(let kind of ['wood','brick','sheep','wheat','ore','desert'])art[kind]=snap(terrain3D(kind));
const colors=['#e95848','#4db3ff','#f4bd45','#f4f4ed'];for(let c of colors){art['house'+c]=snap(building3D(c,false));art['city'+c]=snap(building3D(c,true))}
repaint('Миниатюры · 3D');
async function officialModels(){
 let manifest=await fetch('/models').then(r=>r.json());for(let i=0;i<4&&manifest.status==='loading';i++){await new Promise(r=>setTimeout(r,3500));manifest=await fetch('/models').then(r=>r.json())}if(manifest.status!=='ready')return;
 const loader=new GLTFLoader();let used=0;async function get(name){return (await loader.loadAsync('/models/'+encodeURIComponent(name))).scene}
 for(let [type,rx] of [['wood',/^(grass[-_ ]?forest|forest)\.glb$/],['ore',/^(stone[-_ ]?mountain|mountain)\.glb$/]]){
  let n=manifest.names.find(v=>rx.test(v));if(n)try{art[type]=snap(await get(n));used++}catch(e){console.warn('Optional terrain',e)}
 }
 for(let [type,rx] of [['house',/^building[-_ ]?house\.glb$/],['city',/^building[-_ ]?(castle|tower|city)\.glb$/]]){
  let n=manifest.names.find(v=>rx.test(v));if(n)try{let model=await get(n);for(let c of colors){let clone=model.clone(true);let bb=new T.Box3().setFromObject(clone),sz=bb.getSize(new T.Vector3()),ct=bb.getCenter(new T.Vector3());let scale=1.4/Math.max(sz.x,sz.z,sz.y);clone.scale.setScalar(scale);clone.position.set(-ct.x*scale,-bb.min.y*scale+.12,-ct.z*scale);let g=new T.Group();cyl(g,c,0,.05,0,.72,.10,18);g.add(clone);art[type+c]=snap(g)}used++}catch(e){console.warn('Optional buildings',e)}
 }
 if(used)repaint('Миниатюры · 3D / Kenney CC0')
}
officialModels().catch(e=>console.warn('Optional model pack',e));
</script></body></html>'''
MODEL_ASSETS={}
MODEL_STATUS='loading'
def load_models():
 global MODEL_STATUS
 for url in ['https://kenney.nl/media/pages/assets/hexagon-kit/fd3b63101b-1706007730/kenney_hexagon-kit.zip','https://opengameart.org/sites/default/files/kenney_hexagon-kit.zip']:
  try:
   with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'CatanIsland/1.0'}),timeout=15) as response:data=response.read(12*1024*1024)
   z=zipfile.ZipFile(io.BytesIO(data))
   for name in z.namelist():
    if name.lower().endswith('.glb'):
     key=os.path.basename(name).lower()
     if re.fullmatch(r'[a-z0-9 _.-]+\.glb',key) and z.getinfo(name).file_size<3000000:MODEL_ASSETS[key]=z.read(name)
   if MODEL_ASSETS:
    MODEL_STATUS='ready';print('Kenney CC0 model pack ready:',len(MODEL_ASSETS),flush=True);return
  except Exception as e:print('Optional model pack:',str(e),flush=True)
 MODEL_STATUS='fallback'
class Handler(BaseHTTPRequestHandler):
 def send(self,status,data,ctype='application/json; charset=utf-8'):
  b=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 def do_GET(self):
  if self.path.split('?')[0]=='/':self.send(200,HTML.encode(),'text/html; charset=utf-8')
  elif self.path=='/health':self.send(200,b'ok','text/plain')
  elif self.path=='/models':self.send(200,{'status':MODEL_STATUS,'names':sorted(MODEL_ASSETS)})
  elif self.path.startswith('/models/'):
   key=urllib.parse.unquote(self.path[len('/models/'):])
   if key in MODEL_ASSETS:self.send(200,MODEL_ASSETS[key],'model/gltf-binary')
   else:self.send(404,{'error':'Model unavailable'})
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
 threading.Thread(target=load_models,daemon=True).start()
 ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8000'))),Handler).serve_forever()
