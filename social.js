'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
module.exports=function makeSocial({rooms,file,fail,now,auth,join,view}){
const profiles=new Map(),filename=path.join(path.dirname(file),'friends.json'),TTL=36000,INVITE_TTL=10*60*1000;
let invitations=[];
try{const d=JSON.parse(fs.readFileSync(filename,'utf8'));for(const p of d.profiles||[]){p.seen=0;profiles.set(p.id,p)}invitations=d.invitations||[]}catch(e){if(e.code!=='ENOENT')console.error('friends load',e.message)}
const secret=()=>crypto.randomBytes(24).toString('hex'),hash=x=>crypto.createHash('sha256').update(x).digest('hex');
function save(){try{fs.mkdirSync(path.dirname(filename),{recursive:true});fs.writeFileSync(filename+'.tmp',JSON.stringify({profiles:[...profiles.values()],invitations}),{mode:0o600});fs.renameSync(filename+'.tmp',filename)}catch(e){console.error('friends save',e.message)}}
function nameOf(n){return typeof n==='string'?(n.trim().slice(0,24)||'Игрок'):'Игрок'}
function get(b){const p=profiles.get(String(b.profileId||'').toUpperCase());if(!p||typeof b.profileToken!=='string'||p.hash!==hash(b.profileToken))fail('Профиль недоступен. Создайте новый профиль.',403);p.seen=now();return p}
function optional(b){return b.profileId&&b.profileToken?get(b):null}
function peer(id){const p=profiles.get(String(id||'').trim().toUpperCase());if(!p)fail('Игрок с таким ID не найден.',404);return p}
function online(p){return now()-p.seen<TTL}
function activeRoom(p){for(const r of rooms.values())if(r.members.some(m=>m&&!m.bot&&m.profileId===p.id))return r;return null}
function person(p){const r=activeRoom(p);return {id:p.id,name:p.name,online:online(p),activity:online(p)&&r?(r.started?'match':'lobby'):null}}
function clean(){invitations=invitations.filter(i=>{const r=rooms.get(i.code);return i.until>now()&&r&&!r.started&&r.members.some(m=>m&&!m.bot&&m.profileId===i.from)&&r.members.some(m=>m===null)})}
function state(p){clean();return {me:person(p),friends:p.friends.map(id=>profiles.get(id)).filter(Boolean).map(person).sort((a,b)=>Number(b.online)-Number(a.online)||a.name.localeCompare(b.name)),incoming:p.incoming.map(id=>profiles.get(id)).filter(Boolean).map(x=>({id:x.id,name:x.name})),outgoing:[...profiles.values()].filter(x=>x.incoming.includes(p.id)).map(x=>({id:x.id,name:x.name})),invites:invitations.filter(i=>i.to===p.id).map(i=>({id:i.id,code:i.code,from:profiles.get(i.from)?.name||'Друг'}))}}
function attach(p,b){if(!b.roomCode||!b.roomToken)return;try{const [r,i]=auth({code:b.roomCode,token:b.roomToken});const m=r.members[i];if(m.profileId&&m.profileId!==p.id)return;if(!m.profileId&&!activeRoom(p)){m.profileId=p.id}}catch(e){}}
function api(op,b){
if(op==='profile-create'){if(profiles.size>=5000)fail('Лимит профилей достигнут.',503);let id;do{id=crypto.randomBytes(4).toString('hex').toUpperCase()}while(profiles.has(id));const t=secret(),p={id,hash:hash(t),name:nameOf(b.name),seen:now(),friends:[],incoming:[]};profiles.set(id,p);save();return {...state(p),profileToken:t}}
const p=get(b);attach(p,b);
if(op==='friends-state')return state(p);
if(op==='profile-name'){p.name=nameOf(b.name);save();return state(p)}
if(op==='friend-request'){const q=peer(b.friendId);if(q===p)fail('Это ваш собственный ID.');if(p.friends.includes(q.id))fail('Вы уже друзья.');if(p.incoming.includes(q.id))fail('Этот игрок уже отправил вам заявку. Примите её.');if(!q.incoming.includes(p.id)){if(q.incoming.length>=100||p.friends.length>=100)fail('Лимит друзей или заявок достигнут.');q.incoming.push(p.id);save()}return state(p)}
if(op==='friend-reply'){const q=peer(b.friendId);if(!p.incoming.includes(q.id))fail('Заявка не найдена.',404);if(b.accept===true){if(p.friends.length>=100||q.friends.length>=100)fail('Лимит друзей достигнут.');if(!p.friends.includes(q.id))p.friends.push(q.id);if(!q.friends.includes(p.id))q.friends.push(p.id)}p.incoming=p.incoming.filter(x=>x!==q.id);save();return state(p)}
if(op==='friend-remove'){const q=peer(b.friendId);p.friends=p.friends.filter(x=>x!==q.id);q.friends=q.friends.filter(x=>x!==p.id);invitations=invitations.filter(i=>!(i.from===p.id&&i.to===q.id||i.from===q.id&&i.to===p.id));save();return state(p)}
if(op==='match-invite'){const q=peer(b.friendId);if(!p.friends.includes(q.id))fail('Сначала добавьте игрока в друзья.');if(!online(q))fail('Друг сейчас не в сети.');const [r,i]=auth({code:b.roomCode,token:b.roomToken});if(r.started||r.host!==i||r.members[i].profileId!==p.id||!r.members.includes(null))fail('Создайте незаполненную комнату и приглашайте до старта.');if(activeRoom(q))fail('Друг уже находится в комнате или матче.');clean();if(!invitations.some(x=>x.from===p.id&&x.to===q.id&&x.code===r.code)){invitations.push({id:secret(),from:p.id,to:q.id,code:r.code,until:now()+INVITE_TTL});save()}return state(p)}
if(op==='match-reply'){clean();let i=invitations.find(x=>x.id===b.inviteId&&x.to===p.id);if(!i)fail('Приглашение больше недоступно.',404);if(b.accept!==true){invitations=invitations.filter(x=>x!==i);save();return state(p)}if(activeRoom(p))fail('Сначала покиньте текущую комнату.');const j=join({code:i.code,name:p.name,profileId:p.id,profileToken:b.profileToken});invitations=invitations.filter(x=>x.to!==p.id);save();return {joined:j,...state(p)}}
fail('Неизвестный запрос.',404)
}
return {api,optional,activeRoom,save};
};