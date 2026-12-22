"""Transactional commerce service. All prices are integer rupees."""
import os, json, sqlite3, secrets, hashlib, hmac, time, math
from pathlib import Path
from contextlib import contextmanager
from pydantic import BaseModel, Field, field_validator
from typing import Literal

ROOT=Path(__file__).resolve().parents[1]
DB=os.getenv("TWIGGY_DB",str(ROOT/"twiggy.db"))
CITIES={"Bengaluru":(12.9716,77.5946),"Mumbai":(19.076,72.8777),"Delhi":(28.6139,77.209),"Hyderabad":(17.385,78.4867),"Pune":(18.5204,73.8567),"Chennai":(13.0827,80.2707)}
ALLERGENS={"peanut","tree_nut","dairy","gluten","soy","egg","shellfish"}
class Profile(BaseModel):
    diet:Literal["veg","jain","eggetarian","nonveg"]="veg"
    allergens:list[str]=Field(default_factory=list,max_length=20)
    city:str="Hyderabad"
    budget:int=Field(default=500,ge=1,le=100000)
    address:str=Field(default="",max_length=250)
    lat:float|None=Field(default=None,ge=-90,le=90)
    lng:float|None=Field(default=None,ge=-180,le=180)
    @field_validator("allergens")
    @classmethod
    def normalize(cls,v):
        aliases={"peanuts":"peanut","nuts":"tree_nut","tree nuts":"tree_nut","milk":"dairy","eggs":"egg","prawns":"shellfish","wheat":"gluten"}
        result=[aliases.get(x.lower().strip(),x.lower().strip()) for x in v]
        if any(x not in ALLERGENS for x in result): raise ValueError("Unknown allergen")
        return sorted(set(result))
    @field_validator("city")
    @classmethod
    def city_check(cls,v):
        for c in CITIES:
            if c.lower()==v.lower(): return c
        raise ValueError("Unsupported city")
class RuleError(Exception): pass
def fail(msg): raise RuleError(msg)
def uid(): return secrets.token_urlsafe(24)
def digest(s): return hashlib.sha256(s.encode()).hexdigest()
def now(): return time.time()
@contextmanager
def db():
    c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON"); c.execute("BEGIN IMMEDIATE")
    try: yield c; c.commit()
    except: c.rollback(); raise
    finally: c.close()
def init():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE,password TEXT,profile TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY,user_id TEXT REFERENCES users(id),expires REAL);
        CREATE TABLE IF NOT EXISTS restaurants(id TEXT PRIMARY KEY,city TEXT,body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS dishes(id TEXT PRIMARY KEY,restaurant_id TEXT REFERENCES restaurants(id),body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS carts(user_id TEXT PRIMARY KEY REFERENCES users(id),items TEXT NOT NULL, constraints TEXT NOT NULL,revision INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS confirmations(hash TEXT PRIMARY KEY,user_id TEXT REFERENCES users(id),revision INTEGER,expires REAL,used INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS high_value_reviews(user_id TEXT PRIMARY KEY REFERENCES users(id),revision INTEGER,expires REAL);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,user_id TEXT REFERENCES users(id),body TEXT NOT NULL,created REAL,cancelled INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS idx_rest_city ON restaurants(city);
        CREATE INDEX IF NOT EXISTS idx_dish_rest ON dishes(restaurant_id);
        CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);
        """)
        for r in json.loads((ROOT/"data/restaurants.json").read_text()):
            c.execute("INSERT OR IGNORE INTO restaurants VALUES(?,?,?)",(r["id"],r["city"],json.dumps(r)))
        for d in json.loads((ROOT/"data/dishes.json").read_text()):
            c.execute("INSERT OR IGNORE INTO dishes VALUES(?,?,?)",(d["id"],d["restaurant_id"],json.dumps(d)))
def password_hash(p,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+":"+hashlib.scrypt(p.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
def issue(c,u):
    token=uid()+uid(); c.execute("INSERT INTO tokens VALUES(?,?,?)",(digest(token),u,now()+86400)); return token
def create(profile,email=None,password=None):
    with db() as c:
        u=uid()
        try: c.execute("INSERT INTO users VALUES(?,?,?,?)",(u,email.lower().strip() if email else None,password_hash(password) if password else None,profile.model_dump_json()))
        except sqlite3.IntegrityError: fail("Email already registered")
        c.execute("INSERT INTO carts VALUES(?,?,?,0)",(u,"{}","{}"))
        return issue(c,u)
def login(email,p):
    with db() as c:
        r=c.execute("SELECT * FROM users WHERE email=?",(email.lower().strip(),)).fetchone()
        if not r or not r["password"] or not hmac.compare_digest(password_hash(p,r["password"].split(":")[0]),r["password"]): fail("Invalid credentials")
        return issue(c,r["id"])
def authenticate(token):
    if not token: return None
    with db() as c:
        r=c.execute("SELECT user_id FROM tokens WHERE hash=? AND expires>?",(digest(token),now())).fetchone()
        return r["user_id"] if r else None
def profile(c,u): return Profile.model_validate_json(c.execute("SELECT profile FROM users WHERE id=?",(u,)).fetchone()[0])
def get_profile(u):
    with db() as c: return profile(c,u).model_dump()
def change_profile(u,p):
    with db() as c:
        c.execute("UPDATE users SET profile=? WHERE id=?",(p.model_dump_json(),u))
        c.execute("UPDATE carts SET items='{}',constraints='{}',revision=revision+1 WHERE user_id=?",(u,))
    return p.model_dump()
def item(c,table,i):
    r=c.execute("SELECT body FROM "+table+" WHERE id=?",(i,)).fetchone()
    if not r: fail("Unknown "+table+" ID")
    return json.loads(r[0])
def distance(p,r):
    lat,lng=CITIES[p.city] if p.lat is None or p.lng is None else (p.lat,p.lng)
    a,b=math.radians(lat),math.radians(r["lat"])
    x=math.sin((b-a)/2)**2+math.cos(a)*math.cos(b)*math.sin(math.radians(r["lng"]-lng)/2)**2
    return 6371*2*math.asin(min(1,math.sqrt(x)))
def eta(p,r,d): return d["prep_minutes"]+math.ceil(distance(p,r)*1.3/25*60)+3
def allowed(p,d,extra=None):
    extra=extra or {}
    diets=[p.diet]+([extra["diet"]] if extra.get("diet") else [])
    for diet in diets:
        if diet in ("veg","jain") and d["veg_type"]!="veg": return False
        if diet=="jain" and not d["jain_friendly"]: return False
        if diet=="eggetarian" and d["veg_type"]=="nonveg": return False
    return not set(d["allergens"]) & (set(p.allergens)|set(extra.get("allergens",[])))
def state(c,u):
    row=c.execute("SELECT * FROM carts WHERE user_id=?",(u,)).fetchone()
    return json.loads(row["items"]),json.loads(row["constraints"]),row["revision"]
def limit(p,k): return min(p.budget,k.get("budget") or p.budget)
def public_dish(p,r,d):
    return {**d,"restaurant_name":r["name"],"eta_minutes":eta(p,r,d)}
def matches(p,r,d,k,query="",max_price=None,max_eta=None,min_spice=None,max_spice=None):
    return allowed(p,d,k) and (not query or query.lower() in d["name"].lower()) and d["price"]<=min(limit(p,k),max_price or limit(p,k)) and eta(p,r,d)<=min(k.get("max_eta") or 10000,max_eta or 10000) and d["spice_level"]>=(min_spice or k.get("min_spice") or 1) and d["spice_level"]<=(max_spice or k.get("max_spice") or 5)
def search(u,cuisine=None,query=None,max_price=None,min_rating=None,max_eta=None,veg=None,limit_results=12):
    with db() as c:
        p=profile(c,u); _,k,_=state(c,u); out=[]
        for row in c.execute("SELECT body FROM restaurants WHERE city=?",(p.city,)):
            r=json.loads(row[0])
            if not r["is_open"] or (cuisine and cuisine.lower() not in r["cuisine"].lower()) or r["rating"]<(min_rating or 0): continue
            ds=[json.loads(x[0]) for x in c.execute("SELECT body FROM dishes WHERE restaurant_id=?",(r["id"],))]
            ds=[d for d in ds if (veg is not True or d["veg_type"]=="veg") and matches(p,r,d,k,query or "",max_price,max_eta)]
            if ds: out.append({**{key:r[key] for key in ("id","name","city","cuisine","rating","is_open","price_band")},"min_price":min(d["price"] for d in ds),"eta_minutes":min(eta(p,r,d) for d in ds),"matching_dishes":len(ds)})
        return sorted(out,key=lambda r:(-r["rating"],r["eta_minutes"]))[:limit_results]
def menu(u,restaurant_id,query=None,max_price=None,max_eta=None,min_spice=None,max_spice=None,veg=None):
    with db() as c:
        p=profile(c,u); _,k,_=state(c,u); r=item(c,"restaurants",restaurant_id)
        if r["city"]!=p.city: fail("Restaurant outside your city")
        ds=[json.loads(x[0]) for x in c.execute("SELECT body FROM dishes WHERE restaurant_id=?",(restaurant_id,))]
        if max_spice is not None and max_spice < k.get("min_spice",1): k={**k,"min_spice":1}
        if min_spice is not None and min_spice > k.get("max_spice",5): k={**k,"max_spice":5}
        return {"restaurant":{key:r[key] for key in ("id","name","city","cuisine","rating","is_open")},"dishes":[public_dish(p,r,d) for d in ds if r["is_open"] and (veg is not True or d["veg_type"]=="veg") and matches(p,r,d,k,query or "",max_price,max_eta,min_spice,max_spice)]}
def catalogue_candidates(c,u,query=None,cuisine=None,restaurant_name=None,category=None,quantity=1,budget=None,max_eta=None,min_spice=None,max_spice=None,diet=None,allergens=None,limit_results=5):
    """Search dish records directly, respecting the full existing cart and effective profile."""
    p=profile(c,u); items,k,_=state(c,u)
    k=dict(k)
    if budget is not None: k["budget"]=min(limit(p,k),budget)
    if max_eta is not None: k["max_eta"]=min(k.get("max_eta") or max_eta,max_eta)
    if min_spice is not None: k["min_spice"]=max(k.get("min_spice",1),min_spice)
    if max_spice is not None: k["max_spice"]=min(k.get("max_spice",5),max_spice)
    if diet is not None:
        ranks={"nonveg":0,"eggetarian":1,"veg":2,"jain":3}
        k["diet"]=max((k.get("diet","nonveg"),diet),key=ranks.get)
    if allergens is not None: k["allergens"]=sorted(set(k.get("allergens",[]))|set(allergens))
    remaining=limit(p,k)-sum(item(c,"dishes",i)["price"]*q for i,q in items.items())
    if remaining<quantity: return [],items,k
    out=[]
    sweets=("gulab jamun","rasmalai","fruit custard","chocolate brownie","peanut chikki")
    for row in c.execute("SELECT body FROM restaurants WHERE city=?",(p.city,)):
        r=json.loads(row[0])
        if not r["is_open"] or (cuisine and cuisine.lower() not in r["cuisine"].lower()) or (restaurant_name and restaurant_name.casefold()!=r["name"].casefold()): continue
        for raw in c.execute("SELECT body FROM dishes WHERE restaurant_id=?",(r["id"],)):
            d=json.loads(raw[0])
            if category=="dessert" and not any(x in d["name"].lower() for x in sweets): continue
            if items.get(d["id"],0)+quantity>50: continue
            if matches(p,r,d,k,query or "",remaining//quantity):
                proposed={**items,d["id"]:items.get(d["id"],0)+quantity}
                try: cart_snapshot(c,u,proposed,k)
                except RuleError: continue
                out.append(public_dish(p,r,d))
    out.sort(key=lambda d:(-d["rating"],d["eta_minutes"],d["price"],d["id"]))
    return out[:limit_results],items,k
def find_dishes(u,**kwargs):
    with db() as c:
        return catalogue_candidates(c,u,**kwargs)[0]
def add_best_match(u,**kwargs):
    with db() as c:
        candidates,items,k=catalogue_candidates(c,u,**kwargs)
        if not candidates: fail("No matching safe dish fits all current requirements. Cart unchanged.")
        d=candidates[0];items[d["id"]]=items.get(d["id"],0)+kwargs.get("quantity",1)
        snap=cart_snapshot(c,u,items,k)
        c.execute("UPDATE carts SET items=?,constraints=?,revision=revision+1 WHERE user_id=?",(json.dumps(items),json.dumps(k),u))
        snap["revision"]+=1
        return snap
def cart_snapshot(c,u,items=None,k=None):
    p=profile(c,u); old,oldk,rev=state(c,u); items=old if items is None else items; k=oldk if k is None else k
    lines=[]
    for i,q in items.items():
        d=item(c,"dishes",i); r=item(c,"restaurants",d["restaurant_id"])
        if not r["is_open"]: fail("Restaurant is closed")
        if r["city"]!=p.city: fail("Restaurant outside your city")
        if not allowed(p,d,k): fail("Diet or allergen restriction: "+d["name"])
        if not matches(p,r,d,k): fail("Dish violates active price, ETA or spice constraint")
        lines.append({**public_dish(p,r,d),"quantity":q,"line_total":d["price"]*q})
    total=sum(x["line_total"] for x in lines)
    if total>limit(p,k): fail(f"Budget exceeded: ₹{total} > ₹{limit(p,k)}"+("; high-value order requires extra approval" if total>2000 else ""))
    return {"items":lines,"total":total,"budget":limit(p,k),"eta_minutes":max((x["eta_minutes"] for x in lines),default=0),"revision":rev,"constraints":k,"address":p.address or p.city}
def view(u):
    with db() as c: return cart_snapshot(c,u)
def edit(u,dish_id,quantity,mode="add"):
    with db() as c:
        items,k,_=state(c,u)
        if mode=="add": quantity+=items.get(dish_id,0)
        if not 0<=quantity<=50: fail("Quantity must be between 0 and 50")
        if quantity: items[dish_id]=quantity
        else: items.pop(dish_id,None)
        snap=cart_snapshot(c,u,items,k)
        c.execute("UPDATE carts SET items=?,revision=revision+1 WHERE user_id=?",(json.dumps(items),u))
        snap["revision"]+=1; return snap
def constrain(u,**kwargs):
    with db() as c:
        items,k,_=state(c,u)
        for key,value in kwargs.items():
            if value is not None:
                if key=="budget": k[key]=min(k.get(key,value),value)
                elif key=="allergens": k[key]=sorted(set(k.get(key,[]))|set(value))
                elif key=="diet":
                    ranks={"nonveg":0,"eggetarian":1,"veg":2,"jain":3}; k[key]=max((k.get(key,"nonveg"),value),key=ranks.get)
                else: k[key]=value
        snap=cart_snapshot(c,u,items,k)
        c.execute("UPDATE carts SET constraints=?,revision=revision+1 WHERE user_id=?",(json.dumps(k),u))
        snap["revision"]+=1; return snap
def swap(u,old_dish_id,new_dish_id,max_spice=None):
    with db() as c:
        items,k,_=state(c,u)
        if old_dish_id not in items: fail("Original dish is not in cart")
        q=items.pop(old_dish_id); items[new_dish_id]=items.get(new_dish_id,0)+q
        if items[new_dish_id]>50: fail("Quantity exceeds 50")
        if max_spice is not None:
            k["max_spice"]=max_spice
            if k.get("min_spice",1)>max_spice: k.pop("min_spice",None)
        snap=cart_snapshot(c,u,items,k)
        c.execute("UPDATE carts SET items=?,constraints=?,revision=revision+1 WHERE user_id=?",(json.dumps(items),json.dumps(k),u))
        snap["revision"]+=1
        return snap
def replace_milder(u,old_dish_id,cuisine=None,budget=None):
    """Select a lower-spice replacement and commit the validated cart atomically."""
    with db() as c:
        p=profile(c,u); items,k,rev=state(c,u)
        if old_dish_id not in items: fail("Original dish is not in cart")
        old=item(c,"dishes",old_dish_id)
        old_rest=item(c,"restaurants",old["restaurant_id"])
        if old["spice_level"]<=1: fail("This dish is already at the lowest spice level.")
        # Only the spice preference changes. Preserve all profile and other cart restrictions.
        k["max_spice"]=min(old["spice_level"]-1,k.get("max_spice",5))
        k.pop("min_spice",None)
        if budget is not None: k["budget"]=min(limit(p,k),budget)
        cuisine=cuisine or old_rest["cuisine"]
        q=items.pop(old_dish_id)
        candidates=[]
        for row in c.execute("SELECT body FROM restaurants WHERE city=?",(p.city,)):
            r=json.loads(row[0])
            if not r["is_open"] or cuisine.lower() not in r["cuisine"].lower(): continue
            for raw in c.execute("SELECT body FROM dishes WHERE restaurant_id=?",(r["id"],)):
                d=json.loads(raw[0])
                if d["id"]!=old_dish_id and matches(p,r,d,k):
                    candidates.append(public_dish(p,r,d))
        candidates.sort(key=lambda d:(-d["rating"],d["eta_minutes"],d["price"],d["id"]))
        for d in candidates:
            proposed={**items,d["id"]:items.get(d["id"],0)+q}
            if proposed[d["id"]]>50: continue
            try: snap=cart_snapshot(c,u,proposed,k)
            except RuleError: continue
            c.execute("UPDATE carts SET items=?,constraints=?,revision=revision+1 WHERE user_id=?",(json.dumps(proposed),json.dumps(k),u))
            snap["revision"]=rev+1
            return snap
        fail("No less-spicy dish fits your cuisine, safety, ETA and budget constraints. Your cart was unchanged.")
def clear(u):
    with db() as c:
        c.execute("UPDATE carts SET items='{}',constraints='{}',revision=revision+1 WHERE user_id=?",(u,))
        return cart_snapshot(c,u)
def preview(u,high_value_approved=False):
    with db() as c:
        snap=cart_snapshot(c,u)
        if not snap["items"]: fail("Cart is empty")
        if snap["total"]>2000:
            if not high_value_approved:
                c.execute("INSERT OR REPLACE INTO high_value_reviews VALUES(?,?,?)",(u,snap["revision"],now()+300))
                return {**snap,"needs_high_value_approval":True,"confirmation_id":None}
            review=c.execute("SELECT * FROM high_value_reviews WHERE user_id=?",(u,)).fetchone()
            if not review or review["revision"]!=snap["revision"] or review["expires"]<=now(): fail("High-value cart needs a fresh first preview and separate approval")
            c.execute("DELETE FROM high_value_reviews WHERE user_id=?",(u,))
        code=uid()
        c.execute("INSERT INTO confirmations(hash,user_id,revision,expires) VALUES(?,?,?,?)",(digest(code),u,snap["revision"],now()+300))
        return {**snap,"confirmation_id":code,"expires_in_seconds":300,"needs_high_value_approval":False}
def place(u,confirmation_id):
    with db() as c:
        snap=cart_snapshot(c,u)
        r=c.execute("SELECT * FROM confirmations WHERE hash=? AND user_id=?",(digest(confirmation_id),u)).fetchone()
        if not r or r["used"] or r["expires"]<=now() or r["revision"]!=snap["revision"] or not snap["items"]: fail("Invalid, expired or stale confirmation ID")
        order={"order_id":uid(),"status":"PLACED","items":snap["items"],"total":snap["total"],"eta_minutes":snap["eta_minutes"],"address":snap["address"]}
        c.execute("UPDATE confirmations SET used=1 WHERE hash=?",(digest(confirmation_id),))
        c.execute("INSERT INTO orders VALUES(?,?,?,?,0)",(order["order_id"],u,json.dumps(order),now()))
        c.execute("UPDATE carts SET items='{}',constraints='{}',revision=revision+1 WHERE user_id=?",(u,))
        return order
STATUSES=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
def order_data(row):
    o=json.loads(row["body"]); o["status"]="CANCELLED" if row["cancelled"] else STATUSES[min(4,int(max(0,now()-row["created"])/15))]
    return o
def track(u,i):
    with db() as c:
        r=c.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(i,u)).fetchone()
        if not r: fail("Order not found")
        return order_data(r)
def cancel(u,i):
    with db() as c:
        r=c.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(i,u)).fetchone()
        if not r: fail("Order not found")
        o=order_data(r)
        if o["status"] not in ("PLACED","ACCEPTED"): fail("Order can no longer be cancelled")
        c.execute("UPDATE orders SET cancelled=1 WHERE id=?",(i,)); o["status"]="CANCELLED"; return o
def history(u):
    with db() as c: return [order_data(r) for r in c.execute("SELECT * FROM orders WHERE user_id=? ORDER BY created DESC LIMIT 20",(u,))]
