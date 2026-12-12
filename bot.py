import os, json, sqlite3, urllib.request, urllib.error, time, uuid, html
from contextlib import contextmanager
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent / ".env", override=False)
TOKEN=os.environ.get('BOT_TOKEN',''); ADMINS={int(x) for x in os.getenv('ADMIN_IDS','').split(',') if x.strip()}; NAME=os.getenv('SHOP_NAME','SkleenyShop'); DB=os.getenv('DB_PATH','shop.db'); SUPPORT=os.getenv('SUPPORT','@support'); EMOJI=json.loads(os.getenv('EMOJI_IDS','{}'))
@contextmanager
def db():
 c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row
 try:
  yield c; c.commit()
 except: c.rollback(); raise
 finally: c.close()
def init():
 with db() as c: c.executescript('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT,blocked INTEGER DEFAULT 0); CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY,name TEXT); CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY,cat INTEGER,title TEXT,description TEXT,price INTEGER,active INTEGER DEFAULT 1); CREATE TABLE IF NOT EXISTS stock(id INTEGER PRIMARY KEY,product INTEGER,code TEXT,order_id TEXT); CREATE UNIQUE INDEX IF NOT EXISTS unique_stock ON stock(product,code); CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,user INTEGER,product INTEGER,qty INTEGER,total INTEGER,status TEXT,charge TEXT UNIQUE,created INTEGER); CREATE TABLE IF NOT EXISTS state(user INTEGER PRIMARY KEY,action TEXT); CREATE TABLE IF NOT EXISTS subscriptions(user INTEGER,product INTEGER,PRIMARY KEY(user,product)); CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT); CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,admin INTEGER,action TEXT,created INTEGER);''')
def rows(q,*args):
 with db() as c: return c.execute(q,args).fetchall()
def write(q,*args):
 with db() as c: return c.execute(q,args).lastrowid
def api(method,**data):
 req=urllib.request.Request('https://api.telegram.org/bot'+TOKEN+'/'+method,json.dumps(data).encode(),{'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=65) as r: return json.load(r)['result']
# All buttons use stable appearance slots; category/product slots are independent.
LABELS = {'catalog':'Каталог','profile':'Профиль','settings':'Прочее','buy':'Купить','home':'Назад / отмена','admin':'Админ-панель','stats':'Статистика','acats':'Категории','aprods':'Товары','astock':'Склад','broadcast':'Рассылка','users':'Пользователи','orders':'Заказы','audit':'Журнал','emojis':'Эмодзи','banner':'Баннер','history':'Мои покупки','other':'Поддержка','newcat':'Создать категорию','renamecat':'Переименовать','newprod':'Создать товар','editprod':'Редактировать','toggleprod':'Скрыть / показать','block':'Блокировка','broadcast_yes':'Отправить всем','sub':'Уведомить','get':'Получить заказ','price':'Цена','stock':'Наличие','sold':'Продано','welcome':'Приветствие','epack':'Наборы эмодзи'}
def setting(key,default=None):
 r=rows('SELECT value FROM settings WHERE key=?',key)
 return r[0]['value'] if r else default
def save(key,value):write('INSERT OR REPLACE INTO settings VALUES(?,?)',key,str(value))
def emoji_id(slot):return setting('emoji:'+slot,EMOJI.get(slot))
def b(text,cb,icon=None):
 slot=icon or (cb if cb.startswith(('cat:','p:')) else cb.split(':')[0]); d={'text':text,'callback_data':cb}
 if emoji_id(slot):d['icon_custom_emoji_id']=str(emoji_id(slot))
 return d
def rich(slot,fallback):
 eid=emoji_id(slot)
 return f'<tg-emoji emoji-id="{html.escape(str(eid),quote=True)}">{html.escape(fallback)}</tg-emoji>' if eid else html.escape(fallback)
def send(u,text,k=None,rich_text=False,photo=None):
 d={'chat_id':u,'caption' if photo else 'text':text}
 if photo:d['photo']=photo
 if rich_text:d['parse_mode']='HTML'
 if k:d['reply_markup']={'inline_keyboard':k}
 method='sendPhoto' if photo else 'sendMessage'
 try:return api(method,**d)
 except urllib.error.HTTPError as e:
  if e.code!=400:raise
  import re
  changed=False
  if k:
   for row in k:
    for x in row:
     if x.pop('icon_custom_emoji_id',None):changed=True
  if rich_text:
   key='caption' if photo else 'text'; d[key]=re.sub(r'<tg-emoji[^>]*>(.*?)</tg-emoji>',r'\1',d[key]);changed=True
  if changed:return api(method,**d)
  raise

def emoji_menu(u,page=0):
 slots=list(LABELS.items())+[(f"cat:{r['id']}", 'Категория: '+r['name']) for r in rows('SELECT * FROM categories')]+[(f"p:{r['id']}", 'Товар: '+r['title']) for r in rows('SELECT * FROM products')]
 page=max(0,min(page,(len(slots)-1)//12)); k=[[b(label[:60],'es:'+slot,slot)] for slot,label in slots[page*12:page*12+12]]
 nav=[]
 if page:nav.append(b('‹','empage:'+str(page-1)))
 if (page+1)*12<len(slots):nav.append(b('›','empage:'+str(page+1)))
 if nav:k.append(nav)
 k.extend([[b('News Emoji','epnews'),b('Другой пак','epimport')],[b('Назад','admin')]])
 return send(u,'💎 Оформление: выберите элемент. Страница '+str(page+1),k)
def pack_load(name):
 import re
 name=name.strip().rstrip('/').split('/')[-1]
 if not re.fullmatch(r'[A-Za-z0-9_]{1,64}',name):raise ValueError('Нужна ссылка t.me/addemoji/… или короткое имя пака')
 data=api('getStickerSet',name=name)
 if data.get('sticker_type')!='custom_emoji':raise ValueError('Это не набор кастомных эмодзи')
 items=[{'id':str(x['custom_emoji_id']),'emoji':x.get('emoji') or '✨'} for x in data['stickers'] if x.get('custom_emoji_id')]
 if not items:raise ValueError('Пустой набор')
 save('pack:'+name,json.dumps(items,ensure_ascii=False));return name

def pack_page(u,page=0):
 name=setting('packuser:'+str(u),'NewsEmoji'); items=json.loads(setting('pack:'+name,'[]')); slot=setting('target:'+str(u))
 if not items:return send(u,'Сначала импортируйте пак.',[[b('Назад','emojis')]])
 page=max(0,min(page,(len(items)-1)//20)); k=[]
 for i in range(page*20,min(len(items),(page+1)*20),4):
  k.append([{'text':str(j+1)+' '+items[j]['emoji'],'callback_data':'epick:'+str(j),'icon_custom_emoji_id':items[j]['id']} for j in range(i,min(i+4,len(items),(page+1)*20))])
 nav=[]
 if page:nav.append(b('‹','epp:'+str(page-1)))
 if (page+1)*20<len(items):nav.append(b('›','epp:'+str(page+1)))
 if nav:k.append(nav)
 k.append([b('Назад','emojis')]);return send(u,f'{name} • {len(items)} эмодзи\n'+('Выберите эмодзи для '+slot if slot else 'Сначала выберите элемент оформления для назначения.'),k)
def menu(u):
 k=[[b('Каталог','catalog','catalog'),b('Профиль','profile','profile')],[b('Прочее','other','settings')]]
 if u in ADMINS:k.append([b('Админ-панель','admin')])
 text=rich('welcome','👋')+' Добро пожаловать в '+html.escape(NAME)+'!\nВыберите действие:'
 r=rows('SELECT value FROM settings WHERE key=?','banner')
 if r:
  try:return send(u,text,k,rich_text=True,photo=r[0]['value'])
  except urllib.error.HTTPError:pass
 send(u,text,k,rich_text=True)
def admin(u):
 if u not in ADMINS:return
 send(u,'🛡 Панель управления',[[b('Статистика','stats'),b('Категории','acats')],[b('Товары','aprods'),b('Склад','astock')],[b('Рассылка','broadcast'),b('Пользователи','users')],[b('Заказы','orders'),b('Журнал','audit')],[b('Эмодзи','emojis'),b('Баннер','banner')],[b('Назад','home')]])
def ask(u,action,prompt):
 write('INSERT OR REPLACE INTO state VALUES(?,?)',u,action);send(u,prompt,[[b('Отмена','home')]])
def available(p):return rows('SELECT count(*) n FROM stock WHERE product=? AND order_id IS NULL',p)[0]['n']
def product(u,p):
 r=rows('SELECT * FROM products WHERE id=? AND active=1',p)
 if not r:return send(u,'Товар недоступен')
 r=r[0]; n=available(p); sold=rows("SELECT coalesce(sum(qty),0) n FROM orders WHERE product=? AND status='paid'",p)[0]['n']
 send(u,f"{html.escape(r['title'])}\n\n{html.escape(r['description'])}\n\n{rich('price','⭐')} Цена: {r['price']} Stars\n{rich('stock','📦')} В наличии: {n}\n{rich('sold','📈')} Продано: {sold}",[[b('Купить' if n else 'Уведомить о поступлении',f'buy:{p}' if n else f'sub:{p}','buy')],[b('Назад','catalog')]],rich_text=True)
def invoice(u,p,qty):
 if not 1<=qty<=100:raise ValueError('Количество от 1 до 100')
 oid=uuid.uuid4().hex; now=int(time.time())
 with db() as c:
  c.execute('BEGIN IMMEDIATE'); expire(c,now)
  r=c.execute('SELECT * FROM products WHERE id=? AND active=1',(p,)).fetchone()
  if not r:raise ValueError('Товар недоступен')
  items=c.execute('SELECT id FROM stock WHERE product=? AND order_id IS NULL LIMIT ?',(p,qty)).fetchall()
  if len(items)!=qty:raise ValueError('Недостаточно товара')
  c.execute('INSERT INTO orders VALUES(?,?,?,?,?,?,?,?)',(oid,u,p,qty,r['price']*qty,'pending',None,now))
  c.executemany('UPDATE stock SET order_id=? WHERE id=?',[(oid,i['id']) for i in items])
 api('sendInvoice',chat_id=u,title=r['title'][:32],description=f"{qty} шт. — {r['title']}"[:255],payload=oid,currency='XTR',provider_token='',prices=[{'label':r['title'][:32],'amount':r['price']*qty}])
def expire(c,now):
 c.execute("UPDATE stock SET order_id=NULL WHERE order_id IN (SELECT id FROM orders WHERE status='pending' AND created<?)",(now-1800,));c.execute("UPDATE orders SET status='expired' WHERE status='pending' AND created<?",(now-1800,))
def checkout(q):
 with db() as c:
  c.execute('BEGIN IMMEDIATE');expire(c,int(time.time()));r=c.execute('SELECT * FROM orders WHERE id=?',(q['invoice_payload'],)).fetchone();ok=bool(r and r['user']==q['from']['id'] and r['total']==q['total_amount'] and q['currency']=='XTR' and r['status'] in ('pending','approved'))
  if ok:c.execute("UPDATE orders SET status='approved' WHERE id=?",(r['id'],))
 api('answerPreCheckoutQuery',pre_checkout_query_id=q['id'],ok=ok,**({} if ok else {'error_message':'Счёт истёк или недействителен. Создайте новый.'}))
def delivery(u,oid):
 r=rows("SELECT id FROM orders WHERE id=? AND user=? AND status='paid'",oid,u)
 if not r:return send(u,'Заказ не найден')
 codes=rows('SELECT code FROM stock WHERE order_id=?',oid)
 for x in codes:send(u,'📦 Заказ '+oid[:8]+'\n'+x['code'])
def paid(u,p):
 oid=p['invoice_payload']
 with db() as c:
  c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone()
  if not r or r['user']!=u or r['total']!=p['total_amount'] or p['currency']!='XTR' or r['status'] not in ('approved','paid'):raise ValueError('Несоответствие платежа; требуется ручная проверка')
  if r['status']=='paid' and r['charge']!=p['telegram_payment_charge_id']:raise ValueError('Повторный платёж; требуется проверка')
  c.execute("UPDATE orders SET status='paid',charge=? WHERE id=?",(p['telegram_payment_charge_id'],oid))
 delivery(u,oid)
def callback(u,a):
 if a=='home':write('DELETE FROM state WHERE user=?',u);return menu(u)
 if a=='catalog':return send(u,'Каталог товаров\nВыберите категорию:',[[b(r['name'],f"cat:{r['id']}")] for r in rows('SELECT * FROM categories')]+[[b('Назад','home')]])
 if a.startswith('cat:'):return send(u,'Выберите товар',[[b(f"{r['title']} | {r['price']} ⭐",f"p:{r['id']}")] for r in rows('SELECT * FROM products WHERE cat=? AND active=1',int(a.split(':')[1]))]+[[b('Назад','catalog')]])
 if a.startswith('p:'):return product(u,int(a[2:]))
 if a.startswith('buy:'):return ask(u,a,'Введите количество (1–100):')
 if a.startswith('sub:'):write('INSERT OR IGNORE INTO subscriptions VALUES(?,?)',u,int(a[4:]));return send(u,'Уведомление включено')
 if a=='profile':return send(u,'👤 Твой профиль',[[b('Мои покупки','history')],[b('Поддержка','other')],[b('Назад','home')]])
 if a=='history':return send(u,'Мои покупки',[[b(f"#{r['id'][:8]} | {r['total']} ⭐",'get:'+r['id'])] for r in rows("SELECT * FROM orders WHERE user=? AND status='paid' ORDER BY created DESC LIMIT 30",u)]+[[b('Назад','profile')]])
 if a.startswith('get:'):return delivery(u,a[4:])
 if a=='other':return send(u,'Поддержка: '+SUPPORT+'\nFAQ: выберите товар, количество и оплатите счёт Stars. Покупки находятся в профиле.',[[b('Назад','home')]])
 if u not in ADMINS:return
 if a=='admin':write('DELETE FROM state WHERE user=?',u);return admin(u)
 if a=='emojis':
  write('DELETE FROM state WHERE user=?',u);write('DELETE FROM settings WHERE key=?','target:'+str(u));return emoji_menu(u)
 if a.startswith('empage:'):return emoji_menu(u,int(a.split(':')[1]))
 if a.startswith('es:'):
  slot=a[3:];save('target:'+str(u),slot)
  write('INSERT OR REPLACE INTO state VALUES(?,?)',u,'emoji:'+slot)
  return send(u,'Отправьте один кастомный эмодзи или выберите из пака.',[[b('News Emoji','epnews'),b('Другой пак','epimport')],[b('Сбросить','ereset')],[b('Назад','emojis')]])
 if a=='ereset':
  slot=setting('target:'+str(u));write('DELETE FROM settings WHERE key=?','emoji:'+str(slot));write('DELETE FROM state WHERE user=?',u);return emoji_menu(u)
 if a=='epnews':
  if not setting('pack:NewsEmoji'):pack_load('NewsEmoji')
  save('packuser:'+str(u),'NewsEmoji');return pack_page(u)
 if a=='epimport':return ask(u,'epimport','Отправьте ссылку t.me/addemoji/…')
 if a.startswith('epp:'):return pack_page(u,int(a.split(':')[1]))
 if a.startswith('epick:'):
  slot=setting('target:'+str(u));items=json.loads(setting('pack:'+setting('packuser:'+str(u),'NewsEmoji'),'[]'));i=int(a.split(':')[1])
  if not slot or not 0<=i<len(items):return emoji_menu(u)
  save('emoji:'+slot,items[i]['id']);write('DELETE FROM state WHERE user=?',u);write('DELETE FROM settings WHERE key=?','target:'+str(u));return emoji_menu(u)
 if a=='banner':return ask(u,a,'Пришлите фотографию приветственного баннера.')
 if a=='stats':
  r=rows("SELECT count(*) n,coalesce(sum(total),0) s FROM orders WHERE status='paid'")[0];return send(u,f"Пользователи: {rows('SELECT count(*) n FROM users')[0]['n']}\nЗаказов: {r['n']}\nВыручка: {r['s']} ⭐\nОстатки: {rows('SELECT count(*) n FROM stock WHERE order_id IS NULL')[0]['n']}",[[b('Назад','admin')]])
 if a=='acats':return send(u,'Категории\n'+'\n'.join(f"{r['id']}: {r['name']}" for r in rows('SELECT * FROM categories')),[[b('Создать','newcat'),b('Переименовать','renamecat')],[b('Назад','admin')]])
 if a=='aprods':return send(u,'Товары\n'+'\n'.join(f"{r['id']}: {r['title']} | {r['price']} ⭐ | active={r['active']}" for r in rows('SELECT * FROM products')[:60]),[[b('Создать','newprod'),b('Редактировать','editprod')],[b('Скрыть/показать','toggleprod'),b('Назад','admin')]])
 prompts={'newcat':'Название категории','renamecat':'ID | Новое название','newprod':'ID категории | Название | Цена Stars | Описание','editprod':'ID товара | Название | Цена Stars | Описание','toggleprod':'ID товара','astock':'ID товара на первой строке, затем по одному легальному коду активации на строку','broadcast':'Введите текст рассылки. Затем потребуется подтверждение.','block':'ID пользователя | 1 блокировка или 0 разблокировка'}
 if a in prompts:return ask(u,a,prompts[a])
 if a=='users':return send(u,'Пользователи\n'+'\n'.join(f"{r['id']} {r['name']} blocked={r['blocked']}" for r in rows('SELECT * FROM users LIMIT 50')),[[b('Блокировка','block'),b('Назад','admin')]])
 if a=='orders':return send(u,'Последние заказы\n'+'\n'.join(f"{r['id'][:8]} | {r['user']} | {r['total']} ⭐ | {r['status']}" for r in rows('SELECT * FROM orders ORDER BY created DESC LIMIT 30')))
 if a=='audit':return send(u,'Журнал\n'+'\n'.join(f"{r['admin']} | {r['action']}" for r in rows('SELECT * FROM audit ORDER BY id DESC LIMIT 30')))
 if a=='broadcast_yes':
  r=rows('SELECT value FROM settings WHERE key=?','draft:'+str(u))
  if not r:return
  write('DELETE FROM settings WHERE key=?','draft:'+str(u));ok=bad=0
  for x in rows('SELECT id FROM users WHERE blocked=0'):
   try:send(x['id'],r[0]['value']);ok+=1
   except Exception:bad+=1
   time.sleep(.06)
  return send(u,f'Рассылка: доставлено {ok}, ошибок {bad}')
def input_state(u,a,t):
 if a.startswith('buy:'):return invoice(u,int(a[4:]),int(t))
 if u not in ADMINS:return
 v=[x.strip() for x in t.split('|',3)]
 if a=='epimport':
  name=pack_load(t);save('packuser:'+str(u),name);return pack_page(u)
 if a=='newcat':write('INSERT INTO categories(name) VALUES(?)',t[:100])
 elif a=='renamecat':write('UPDATE categories SET name=? WHERE id=?',v[1],int(v[0]))
 elif a in ('newprod','editprod'):
  if len(v)!=4 or not 1<=int(v[2])<=100000:raise ValueError('Проверьте формат и цену')
  if a=='newprod':
   if not rows('SELECT id FROM categories WHERE id=?',int(v[0])):raise ValueError('Категория не найдена')
   write('INSERT INTO products(cat,title,price,description) VALUES(?,?,?,?)',int(v[0]),v[1],int(v[2]),v[3])
  else:write('UPDATE products SET title=?,price=?,description=? WHERE id=?',v[1],int(v[2]),v[3],int(v[0]))
 elif a=='toggleprod':write('UPDATE products SET active=1-active WHERE id=?',int(t))
 elif a=='block':write('UPDATE users SET blocked=? WHERE id=?',int(v[1])==1,int(v[0]))
 elif a=='astock':
  p,*codes=t.splitlines();p=int(p)
  if not rows('SELECT id FROM products WHERE id=?',p):raise ValueError('Товар не найден')
  with db() as c:c.executemany('INSERT OR IGNORE INTO stock(product,code) VALUES(?,?)',[(p,x.strip()) for x in codes if x.strip() and len(x)<3000])
  for r in rows('SELECT user FROM subscriptions WHERE product=?',p):
   try:send(r['user'],'📦 Товар снова в наличии!',[[b('Купить сейчас',f'p:{p}')]]);write('DELETE FROM subscriptions WHERE user=? AND product=?',r['user'],p)
   except Exception:pass
 elif a=='broadcast':
  write('INSERT OR REPLACE INTO settings VALUES(?,?)','draft:'+str(u),t);return send(u,'Предпросмотр:\n'+t,[[b('Отправить всем','broadcast_yes'),b('Отмена','admin')]])
 write('INSERT INTO audit(admin,action,created) VALUES(?,?,?)',u,a,int(time.time()));send(u,'✅ Сохранено');admin(u)
def handle(update):
 if 'pre_checkout_query' in update:return checkout(update['pre_checkout_query'])
 q=update.get('callback_query');m=update.get('message'); f=(q or m or {}).get('from',{});u=f.get('id')
 if not u:return
 if (q or {}).get('message',m or {}).get('chat',{}).get('type')!='private':return
 write('INSERT OR IGNORE INTO users(id,name) VALUES(?,?)',u,f.get('username',''))
 if q:api('answerCallbackQuery',callback_query_id=q['id'])
 if m and 'successful_payment' in m:return paid(u,m['successful_payment'])
 if rows('SELECT blocked FROM users WHERE id=?',u)[0]['blocked']:return
 if q:
  if not q['data'].startswith(('es:','ep','ereset')):write('DELETE FROM state WHERE user=?',u)
  return callback(u,q['data'])
 t=m.get('text','')
 if t.startswith('/'):
  write('DELETE FROM state WHERE user=?',u);return callback(u,{'/start':'home','/products':'catalog','/profile':'profile','/admin':'admin','/paysupport':'other'}.get(t.split()[0],'home'))
 s=rows('SELECT action FROM state WHERE user=?',u)
 if s:
  a=s[0]['action']
  if u in ADMINS and a.startswith('emoji:'):
   e=next((e for e in m.get('entities',[]) if e['type']=='custom_emoji'),None)
   if not e:return send(u,'Нужен кастомный эмодзи, попробуйте снова.')
   write('INSERT OR REPLACE INTO settings VALUES(?,?)',a,e['custom_emoji_id']);write('DELETE FROM settings WHERE key=?','target:'+str(u));send(u,'✅ Эмодзи сохранён');emoji_menu(u)
  elif u in ADMINS and a=='banner':
   if not m.get('photo'):return send(u,'Пришлите фото.')
   write('INSERT OR REPLACE INTO settings VALUES(?,?)','banner',m['photo'][-1]['file_id']);send(u,'✅ Баннер сохранён');admin(u)
  else:input_state(u,a,t)
  write('DELETE FROM state WHERE user=?',u)
 else:menu(u)
def main():
 if not TOKEN or not ADMINS:raise SystemExit('Set BOT_TOKEN and ADMIN_IDS')
 Path(DB).expanduser().parent.mkdir(parents=True, exist_ok=True)
 init();start_worker();offset=0
 api('setMyCommands',commands=[{'command':a,'description':b} for a,b in [('start','Главное меню'),('products','Каталог'),('profile','Профиль'),('paysupport','Помощь с оплатой')]])
 while True:
  try:
   for update in api('getUpdates',offset=offset,timeout=30,allowed_updates=['message','callback_query','pre_checkout_query']):
    try:handle(update)
    except Exception as e:
     print('Update error:',type(e).__name__,flush=True)
     m=update.get('message') or update.get('callback_query',{}).get('message',{})
     if m.get('chat',{}).get('id'):
      try:send(m['chat']['id'],str(e) if isinstance(e,ValueError) else 'Ошибка. Обратитесь в поддержку.')
      except Exception:pass
    offset=update['update_id']+1
   with db() as c:expire(c,int(time.time()))
  except Exception as e:print('Polling error:',type(e).__name__,flush=True);time.sleep(3)
from extra import install
install(globals())
if __name__=='__main__':main()
