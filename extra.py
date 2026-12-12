"""Additive SQLite migration and Telegram-only features."""
import time, sqlite3, json, html, math, os, threading, tempfile, urllib.request
from pathlib import Path
from collections import defaultdict, deque

def install(g):
 db,rows,write,send,b,ask,save,setting,api=[g[x] for x in ('db','rows','write','send','b','ask','save','setting','api')]
 owners=g['ADMINS']; oldinit=g['init']; oldcb=g['callback']; oldinput=g['input_state']; oldproduct=g['product']; oldhandle=g['handle']; oldmenu=g['menu']; oldinvoice=g['invoice']; oldcheckout=g['checkout']
 labels=g['LABELS']; labels.update({'search':'Поиск','favorites':'Избранное','fav':'Избранное товара','watch':'Следить за ценой','promo':'Промокод','review':'Отзыв','reviews':'Отзывы','queue':'Предзаказ','tickets':'Поддержка','ticketnew':'Новый тикет','staff':'Сотрудники','promos':'Промокоды','maintenance':'Техработы','appearance':'Тексты и кнопки','backup':'Резервная копия','report':'Отчёт','segments':'Умная рассылка'})
 def role(u):
  if u in owners:return 'owner'
  r=rows('SELECT role FROM staff WHERE user=?',u);return r[0]['role'] if r else ''
 def init():
  oldinit()
  with db() as c:c.executescript('''CREATE TABLE IF NOT EXISTS favorites(user INTEGER,product INTEGER,PRIMARY KEY(user,product)); CREATE TABLE IF NOT EXISTS pricewatch(user INTEGER,product INTEGER,PRIMARY KEY(user,product)); CREATE TABLE IF NOT EXISTS promos(code TEXT PRIMARY KEY,pct INTEGER,lim INTEGER,enabled INTEGER DEFAULT 1); CREATE TABLE IF NOT EXISTS promo_orders(order_id TEXT PRIMARY KEY,code TEXT,user INTEGER); CREATE TABLE IF NOT EXISTS reviews(order_id TEXT PRIMARY KEY,user INTEGER,product INTEGER,body TEXT,created INTEGER); CREATE TABLE IF NOT EXISTS queue(id INTEGER PRIMARY KEY,user INTEGER,product INTEGER,created INTEGER,status TEXT DEFAULT 'waiting'); CREATE UNIQUE INDEX IF NOT EXISTS queue_wait ON queue(user,product) WHERE status='waiting'; CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY,user INTEGER,status TEXT DEFAULT 'open',created INTEGER); CREATE TABLE IF NOT EXISTS ticket_messages(id INTEGER PRIMARY KEY,ticket INTEGER,sender INTEGER,body TEXT,created INTEGER); CREATE TABLE IF NOT EXISTS staff(user INTEGER PRIMARY KEY,role TEXT); CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY,body TEXT,segment TEXT,status TEXT DEFAULT 'pending',created INTEGER);''')
 def button(text,cb,icon=None):
  slot=icon or (cb if cb.startswith(('cat:','p:')) else cb.split(':')[0]);return b(setting('label:'+slot,text)[:60],cb,icon)
 def level(u):
  n=rows("SELECT coalesce(sum(total),0) n FROM orders WHERE user=? AND status='paid'",u)[0]['n'];return next(name for threshold,name in [(10000,'VIP'),(5000,'Diamond'),(2000,'Gold'),(500,'Silver'),(0,'Bronze')] if n>=threshold)
 def admin(u):
  r=role(u)
  if not r:return
  k=[]
  if r=='owner':k=[[button('Статистика','stats'),button('Категории','acats')],[button('Товары','aprods'),button('Склад','astock')],[button('Рассылки','segments'),button('Пользователи','users')],[button('Заказы','orders'),button('Журнал','audit')],[button('Эмодзи','emojis'),button('Баннер','banner')],[button('Промокоды','promos'),button('Сотрудники','staff')],[button('Техработы','maintenance'),button('Тексты и кнопки','appearance')],[button('Бэкап','backup'),button('Отчёт','report')]]
  if r=='manager':k=[[button('Статистика','stats'),button('Очередь','queueadmin')]]
  if r in ('owner','support'):k.append([button('Тикеты','ticketadmin')])
  if r=='owner':k.append([button('Очередь','queueadmin')])
  k.extend([[button('Отзывы','reviewadmin')],[button('Назад','home')]])
  return send(u,'⚡ SkleenyShop | ADMIN\nРоль: '+r,k)
 def menu(u):
  k=[[button('Каталог','catalog'),button('Профиль','profile')],[button('Поиск','search'),button('Избранное','favorites')],[button('Прочее','other')]]
  if role(u):k.append([button('Админ-панель','admin')])
  text=g['rich']('welcome','👋')+' '+html.escape(setting('welcome_text','Добро пожаловать в '+g['NAME']+'!'))
  if setting('maintenance','0')=='1':text+='\n⚠️ Технические работы: покупки временно отключены.'
  return send(u,text,k,rich_text=True,photo=setting('banner'))
 def listing(u,rs):return send(u,'Товары:',[[button(f"{r['title']} | {r['price']} ⭐",f"p:{r['id']}")] for r in rs[:40]]+[[button('Назад','home')]])
 def product(u,p):
  oldproduct(u,p)
  if not rows('SELECT id FROM products WHERE id=? AND active=1',p):return
  return send(u,'Дополнительно:',[[button('★ Избранное','fav:'+str(p)),button('🔔 Цена','watch:'+str(p))],[button('Отзывы','reviews:'+str(p))]]+([[button('В очередь','queue:'+str(p))]] if not g['available'](p) else []))
 def stats():
  out=['📊 Продажи (Stars, по дате создания оплаченного заказа)']
  for name,days in [('24 часа',1),('7 дней',7),('30 дней',30),('Всё время',0)]:
   r=rows("SELECT count(*) n,coalesce(sum(total),0) s,coalesce(sum(qty),0) q FROM orders WHERE status='paid' AND created>=?",int(time.time())-days*86400 if days else 0)[0];out.append(f"{name}: {r['n']} заказов / {r['q']} шт. / {r['s']} ⭐")
  out.append('Свободный склад: '+str(rows('SELECT count(*) n FROM stock WHERE order_id IS NULL')[0]['n']));return '\n'.join(out)
 def backup(u):
  # SQLite online backup, local only: inventory contains private codes.
  path=Path(g['DB']).resolve().parent/'backups';path.mkdir(exist_ok=True);os.chmod(path,0o700)
  dest=path/('shop-'+time.strftime('%Y%m%d-%H%M%S',time.gmtime())+'.db')
  with sqlite3.connect(g['DB']) as src,sqlite3.connect(dest) as dst:src.backup(dst)
  os.chmod(dest,0o600)
  for x in sorted(path.glob('shop-*.db'))[:-7]:x.unlink()
  send(u,'✅ Резервная копия сохранена на сервере: '+dest.name+' (содержит приватные данные; не отправляется в чат).')
 def callback(u,a):
  r=role(u); now=int(time.time())
  if a=='admin':return admin(u)
  if a=='search':return ask(u,a,'Введите название или ключевое слово:')
  if a=='favorites':return listing(u,rows('SELECT p.* FROM products p JOIN favorites f ON p.id=f.product WHERE f.user=? AND p.active=1',u))
  if a.startswith(('fav:','watch:')):
   action,p=a.split(':');p=int(p); table={'fav':'favorites','watch':'pricewatch'}[action]
   if not rows('SELECT id FROM products WHERE id=? AND active=1',p):return
   with db() as c:
    if c.execute(f'SELECT 1 FROM {table} WHERE user=? AND product=?',(u,p)).fetchone():c.execute(f'DELETE FROM {table} WHERE user=? AND product=?',(u,p));msg='Удалено'
    else:c.execute(f'INSERT INTO {table} VALUES(?,?)',(u,p));msg='Добавлено'
   return send(u,msg,[[button('Назад','p:'+str(p))]])
  if a=='profile':return send(u,'👤 Профиль\nУровень: '+level(u),[[button('Мои покупки','history'),button('Избранное','favorites')],[button('Промокод','promo'),button('Поддержка','tickets')],[button('Назад','home')]])
  if a=='promo':return ask(u,a,'Введите промокод (или - для сброса):')
  if a.startswith('buy:') and setting('maintenance','0')=='1':return send(u,'⚠️ Технические работы. Покупки временно отключены.')
  if a.startswith('get:'):
   oldcb(u,a)
   if rows("SELECT 1 FROM orders WHERE id=? AND user=? AND status='paid'",a[4:],u):return send(u,'Оцените покупку:',[[button('Оставить отзыв','review:'+a[4:])]])
   return
  if a.startswith('review:'):return ask(u,a,'Напишите отзыв (до 700 символов):')
  if a.startswith('reviews:'):
   return send(u,'Отзывы покупателей:\n'+'\n\n'.join(x['body'] for x in rows('SELECT body FROM reviews WHERE product=? ORDER BY created DESC LIMIT 5',int(a[8:])))[:3600])
  if a.startswith('queue:'):
   p=int(a[6:]);
   if not rows('SELECT id FROM products WHERE id=? AND active=1',p):return
   if g['available'](p):return product(u,p)
   write('INSERT OR IGNORE INTO queue(user,product,created) VALUES(?,?,?)',u,p,now);pos=rows("SELECT count(*) n FROM queue WHERE product=? AND status='waiting' AND id<=(SELECT id FROM queue WHERE user=? AND product=? AND status='waiting')",p,u,p)[0]['n'];return send(u,f'Вы в очереди: №{pos}. Без предоплаты; уведомление при поступлении.',[[button('Выйти из очереди','unqueue:'+str(p))]])
  if a.startswith('unqueue:'):write("UPDATE queue SET status='cancelled' WHERE user=? AND product=? AND status='waiting'",u,int(a[8:]));return send(u,'Очередь отменена')
  if a=='tickets':return send(u,'Поддержка',[[button('Новый тикет','ticketnew')]]+[[button(f"#{x['id']} • {x['status']}",'ticket:'+str(x['id']))] for x in rows('SELECT * FROM tickets WHERE user=? ORDER BY id DESC LIMIT 20',u)])
  if a=='ticketnew':return ask(u,a,'Опишите проблему. Не отправляйте пароли и платёжные секреты.')
  if a.startswith('ticket:'):
   tid=int(a[7:]);t=rows('SELECT * FROM tickets WHERE id=?',tid)
   if not t or (t[0]['user']!=u and r not in ('owner','support')):return
   return send(u,f'Тикет #{tid}\n'+'\n'.join(str(x['sender'])+': '+x['body'] for x in rows('SELECT * FROM ticket_messages WHERE ticket=? ORDER BY id DESC LIMIT 8',tid))[:3500],[[button('Ответить','reply:'+str(tid)),button('Закрыть','close:'+str(tid))]] if t[0]['status']=='open' else None)
  if a.startswith(('reply:','close:')):
   act,tid=a.split(':');t=rows('SELECT * FROM tickets WHERE id=?',int(tid))
   if not t or (t[0]['user']!=u and r not in ('owner','support')):return
   if act=='reply' and t[0]['status']=='open':return ask(u,a,'Введите ответ:')
   if act=='close':write("UPDATE tickets SET status='closed' WHERE id=?",int(tid));return send(u,'Тикет закрыт')
  if a=='ticketadmin' and r in ('owner','support'):return send(u,'Открытые тикеты',[[button('#'+str(x['id']),'ticket:'+str(x['id']))] for x in rows("SELECT * FROM tickets WHERE status='open' ORDER BY id LIMIT 40")])
  if a=='reviewadmin' and r:return send(u,'Последние отзывы:\n'+'\n'.join(x['body'] for x in rows('SELECT body FROM reviews ORDER BY created DESC LIMIT 5'))[:3500])
  if a=='stats' and r in ('owner','manager'):return send(u,stats(),[[button('Назад','admin')]])
  if a=='queueadmin' and r in ('owner','manager'):return send(u,'Очередь:\n'+'\n'.join(f"#{x['id']} товар {x['product']} / {x['user']}" for x in rows("SELECT * FROM queue WHERE status='waiting' LIMIT 50")))
  if r=='owner':
   if a=='maintenance':save('maintenance','0' if setting('maintenance','0')=='1' else '1');return send(u,'Техработы: '+setting('maintenance'))
   if a=='backup':return backup(u)
   if a=='report':return send(u,stats())
   if a=='staff':return ask(u,a,'ID | manager / support / remove\n'+ '\n'.join(f"{x['user']} {x['role']}" for x in rows('SELECT * FROM staff')))
   if a=='promos':return ask(u,a,'КОД | процент 1–99 | лимит (или КОД | off)\n'+ '\n'.join(f"{x['code']} {x['pct']}% / {x['lim']} active={x['enabled']}" for x in rows('SELECT * FROM promos LIMIT 30')))
   if a=='appearance':return send(u,'Оформление',[[button('Приветствие','welcomeedit'),button('Текст кнопки','labeledit')],[button('Эмодзи','emojis'),button('Баннер','banner')]])
   if a=='welcomeedit':return ask(u,a,'Введите приветственный текст (до 800 символов)')
   if a=='labeledit':return ask(u,a,'Ключ | текст\n'+', '.join(labels))
   if a in ('segments','broadcast'):return ask(u,'segments','Группа all / buyers / new / VIP / Bronze / Silver / Gold / Diamond | текст рассылки')
   if a=='segmentyes':
    raw=setting('segmentdraft:'+str(u));
    if not raw:return
    seg,body=json.loads(raw);write('DELETE FROM settings WHERE key=?','segmentdraft:'+str(u));write('INSERT INTO jobs(body,segment,created) VALUES(?,?,?)',body,seg,now);return send(u,'Рассылка поставлена в очередь.')
  return oldcb(u,a)
 def input_state(u,a,t):
  now=int(time.time());r=role(u)
  if a=='search':
   needle=t.strip().casefold();return listing(u,[x for x in rows('SELECT * FROM products WHERE active=1') if needle and needle in (x['title']+' '+x['description']).casefold()])
  if a=='promo':
   code=t.strip().upper();
   if code!='-' and not rows('SELECT 1 FROM promos WHERE code=? AND enabled=1',code):raise ValueError('Промокод недоступен')
   save('userpromo:'+str(u),'' if code=='-' else code);return send(u,'Промокод сохранён для следующего счёта.')
  if a.startswith('review:'):
   oid=a[7:];order=rows("SELECT * FROM orders WHERE id=? AND user=? AND status='paid'",oid,u)
   if not order:raise ValueError('Только для оплаченных покупок')
   if not t.strip():raise ValueError('Пустой отзыв')
   write('INSERT OR IGNORE INTO reviews VALUES(?,?,?,?,?)',oid,u,order[0]['product'],t[:700],now);return send(u,'Отзыв сохранён (один на заказ).')
  if a=='ticketnew' or a.startswith('reply:'):
   if not t.strip():raise ValueError('Введите текст')
   if a=='ticketnew':tid=write('INSERT INTO tickets(user,created) VALUES(?,?)',u,now)
   else:tid=int(a[6:])
   ticket=rows("SELECT * FROM tickets WHERE id=? AND status='open'",tid)
   if not ticket or (ticket[0]['user']!=u and r not in ('owner','support')):return
   write('INSERT INTO ticket_messages(ticket,sender,body,created) VALUES(?,?,?,?)',tid,u,t[:1000],now)
   dest=(owners|{x['user'] for x in rows("SELECT user FROM staff WHERE role='support'")}) if u==ticket[0]['user'] else {ticket[0]['user']}
   for v in dest:
    try:send(v,f'Новое сообщение в тикете #{tid}',[[button('Открыть','ticket:'+str(tid))]])
    except Exception:pass
   return send(u,'Сообщение сохранено.')
  if r=='owner':
   if a=='staff':
    uid,rr=map(str.strip,t.split('|',1));uid=int(uid)
    if uid in owners:raise ValueError('Владельца нельзя изменить')
    if rr=='remove':write('DELETE FROM staff WHERE user=?',uid)
    elif rr in ('manager','support'):write('INSERT OR REPLACE INTO staff VALUES(?,?)',uid,rr)
    else:raise ValueError('Неизвестная роль')
   elif a=='promos':
    v=[x.strip() for x in t.split('|')];code=v[0].upper()
    if len(v)==2 and v[1]=='off':write('UPDATE promos SET enabled=0 WHERE code=?',code)
    else:
     pct,lim=int(v[1]),int(v[2]);
     if not 1<=pct<=99 or lim<1 or not 1<=len(code)<=40:raise ValueError('Неверные параметры')
     write('INSERT INTO promos VALUES(?,?,?,1) ON CONFLICT(code) DO UPDATE SET pct=excluded.pct,lim=excluded.lim,enabled=1',code,pct,lim)
   elif a=='welcomeedit':save('welcome_text',t[:800])
   elif a=='labeledit':
    slot,txt=map(str.strip,t.split('|',1));
    if slot not in labels or not txt:raise ValueError('Неизвестный ключ или пустой текст')
    save('label:'+slot,txt[:60])
   elif a=='segments':
    seg,body=map(str.strip,t.split('|',1));
    if seg not in ('all','buyers','new','VIP','Bronze','Silver','Gold','Diamond') or not body or len(body)>3500:raise ValueError('Неверная группа или текст')
    save('segmentdraft:'+str(u),json.dumps([seg,body]));return send(u,'Предпросмотр ('+seg+'):\n'+body,[[button('Отправить','segmentyes'),button('Отмена','admin')]])
   elif a in ('editprod','astock'):
    p=int(t.split('|')[0].strip()) if a=='editprod' else int(t.splitlines()[0]);old=rows('SELECT price FROM products WHERE id=?',p);oldinput(u,a,t)
    if a=='editprod' and old:
     new=rows('SELECT price FROM products WHERE id=?',p)[0]['price']
     if new<old[0]['price']:
      for x in rows('SELECT user FROM pricewatch WHERE product=?',p):
       try:send(x['user'],f'Цена снижена: {old[0]["price"]} → {new} ⭐',[[button('Товар','p:'+str(p))]])
       except Exception:pass
    if a=='astock':
     for x in rows("SELECT * FROM queue WHERE product=? AND status='waiting' ORDER BY id LIMIT ?",p,g['available'](p)):
      try:send(x['user'],'Товар поступил! Это уведомление, не резерв.',[[button('Купить','p:'+str(p))]]);write("UPDATE queue SET status='notified' WHERE id=?",x['id'])
      except Exception:pass
    return
   else:return oldinput(u,a,t)
   write('INSERT INTO audit(admin,action,created) VALUES(?,?,?)',u,a,now);return send(u,'✅ Сохранено')
  return oldinput(u,a,t)
 def invoice(u,p,qty):
  if setting('maintenance','0')=='1':raise ValueError('Технические работы')
  if not 1<=qty<=100:raise ValueError('Количество 1–100')
  import uuid
  oid=uuid.uuid4().hex;now=int(time.time());code=setting('userpromo:'+str(u),'')
  with db() as c:
   c.execute('BEGIN IMMEDIATE');g['expire'](c,now)
   prod=c.execute('SELECT * FROM products WHERE id=? AND active=1',(p,)).fetchone();items=c.execute('SELECT id FROM stock WHERE product=? AND order_id IS NULL LIMIT ?',(p,qty)).fetchall()
   if not prod or len(items)!=qty:raise ValueError('Недостаточно товара')
   total=prod['price']*qty
   if code:
    pr=c.execute('SELECT * FROM promos WHERE code=? AND enabled=1',(code,)).fetchone();used=c.execute("SELECT count(*) FROM promo_orders po JOIN orders o ON po.order_id=o.id WHERE po.code=? AND o.status IN ('pending','approved','paid')",(code,)).fetchone()[0]
    if not pr or used>=pr['lim']:raise ValueError('Промокод исчерпан. Сбросьте его в профиле.')
    total=max(1,(total*(100-pr['pct'])+99)//100);c.execute('INSERT INTO promo_orders VALUES(?,?,?)',(oid,code,u))
   c.execute('INSERT INTO orders VALUES(?,?,?,?,?,?,?,?)',(oid,u,p,qty,total,'pending',None,now));c.executemany('UPDATE stock SET order_id=? WHERE id=?',[(oid,x['id']) for x in items])
  try:api('sendInvoice',chat_id=u,title=prod['title'][:32],description=f'{qty} шт. — {prod["title"]}'[:255],payload=oid,currency='XTR',provider_token='',prices=[{'label':prod['title'][:32],'amount':total}])
  except Exception:raise
  if code:save('userpromo:'+str(u),'')
 def checkout(q):
  if setting('maintenance','0')=='1':return api('answerPreCheckoutQuery',pre_checkout_query_id=q['id'],ok=False,error_message='Технические работы')
  return oldcheckout(q)
 hits=defaultdict(deque)
 def handle(up):
  if 'pre_checkout_query' in up or 'successful_payment' in up.get('message',{}):return oldhandle(up)
  u=(up.get('callback_query') or up.get('message') or {}).get('from',{}).get('id');now=time.monotonic()
  if u:
   d=hits[u]
   while d and d[0]<now-5:d.popleft()
   if len(d)>=8:
    if 'callback_query' in up:api('answerCallbackQuery',callback_query_id=up['callback_query']['id'],text='Слишком быстро')
    return
   d.append(now)
   if len(hits)>10000:
    for uid in list(hits):
     if not hits[uid] or hits[uid][-1]<now-60:hits.pop(uid,None)
  return oldhandle(up)
 def worker():
  while True:
   try:
    day=time.strftime('%Y-%m-%d',time.gmtime())
    if setting('report_day')!=day:
     for u in owners:
      try:send(u,'Ежедневный отчёт (UTC)\n'+stats())
      except Exception:pass
     save('report_day',day)
    if setting('backup_day')!=day:
     backup(min(owners));save('backup_day',day)
    for job in rows("SELECT * FROM jobs WHERE status='pending' ORDER BY id LIMIT 1"):
     write("UPDATE jobs SET status='running' WHERE id=?",job['id']);ok=bad=0
     for x in rows('SELECT id FROM users WHERE blocked=0'):
      u=x['id'];seg=job['segment'];buyer=bool(rows("SELECT 1 FROM orders WHERE user=? AND status='paid' LIMIT 1",u))
      if not (seg=='all' or seg=='buyers' and buyer or seg=='new' and not buyer or seg==level(u)):continue
      try:send(u,job['body']);ok+=1
      except Exception:bad+=1
      time.sleep(.1)
     write("UPDATE jobs SET status='done' WHERE id=?",job['id'])
     for u in owners:
      try:send(u,f'Рассылка #{job["id"]}: {ok} отправлено, {bad} ошибок')
      except Exception:pass
   except Exception as e:print('Worker error',type(e).__name__,flush=True)
   time.sleep(15)
 def start_worker():threading.Thread(target=worker,daemon=True).start()
 g.update(init=init,b=button,admin=admin,menu=menu,product=product,callback=callback,input_state=input_state,invoice=invoice,checkout=checkout,handle=handle,start_worker=start_worker)
