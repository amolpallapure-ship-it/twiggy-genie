import os,json,asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI,HTTPException,Request,Depends
from fastapi.responses import StreamingResponse,JSONResponse,FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field
from . import store as s,agent
from .mcp_server import mcp
mcp_app=mcp.streamable_http_app()
@asynccontextmanager
async def lifespan(app):
    s.init()
    async with mcp.session_manager.run(): yield
app=FastAPI(title="Twiggy Commerce",lifespan=lifespan)
@app.exception_handler(s.RuleError)
async def rule_error(request,exc): return JSONResponse({"detail":str(exc)},status_code=400)
def auth(request:Request):
    h=request.headers.get("authorization","")
    token=h[7:] if h.lower().startswith("bearer ") else ""
    u=s.authenticate(token)
    if not u: raise HTTPException(401,"Invalid or expired bearer token")
    return u,token
class Signup(BaseModel):
    email:str=Field(min_length=3,max_length=200,pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password:str=Field(min_length=8,max_length=128)
    profile:s.Profile=Field(default_factory=s.Profile)
class Login(BaseModel):
    email:str=Field(max_length=200); password:str=Field(max_length=128)
class Chat(BaseModel):
    message:str=Field(min_length=1,max_length=2000)
@app.get("/health")
def health(): return {"status":"ok","agent_mode":"llm" if agent.KEY else "offline"}
@app.post("/api/eval/token")
def eval_token(p:s.Profile):
    if os.getenv("ENABLE_EVAL_TOKEN","true").lower()!="true": raise HTTPException(404)
    return {"token":s.create(p)}
@app.post("/api/signup")
def signup(body:Signup): return {"token":s.create(body.profile,body.email,body.password)}
@app.post("/api/login")
def login(body:Login): return {"token":s.login(body.email,body.password)}
@app.get("/api/profile")
def profile(a=Depends(auth)): return s.get_profile(a[0])
@app.put("/api/profile")
def profile_edit(body:s.Profile,a=Depends(auth)): return s.change_profile(a[0],body)
@app.get("/api/restaurants")
def restaurants(cuisine:str|None=None,query:str|None=None,max_price:int|None=None,min_rating:float|None=None,max_eta:int|None=None,veg:bool|None=None,a=Depends(auth)):
    return s.search(a[0],cuisine,query,max_price,min_rating,max_eta,veg)
@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(restaurant_id:str,a=Depends(auth)): return s.menu(a[0],restaurant_id)
@app.get("/api/cart")
def cart(a=Depends(auth)): return s.view(a[0])
class Edit(BaseModel):
    dish_id:str; quantity:int=Field(ge=0,le=50)
@app.put("/api/cart")
def edit(body:Edit,a=Depends(auth)): return s.edit(a[0],body.dish_id,body.quantity,"set")
@app.delete("/api/cart")
def clear(a=Depends(auth)): return s.clear(a[0])
@app.get("/api/orders")
def orders(a=Depends(auth)): return s.history(a[0])
@app.get("/api/orders/{order_id}")
def track(order_id:str,a=Depends(auth)): return s.track(a[0],order_id)
@app.post("/api/orders/{order_id}/cancel")
def cancel(order_id:str,a=Depends(auth)): return s.cancel(a[0],order_id)
@app.get("/api/orders/events/live")
async def live(request:Request,a=Depends(auth)):
    async def gen():
        previous=None
        while not await request.is_disconnected():
            data=s.history(a[0])
            if data!=previous:
                yield "data: "+json.dumps(data)+"\n\n"; previous=data
            await asyncio.sleep(3)
    return StreamingResponse(gen(),media_type="text/event-stream")
@app.post("/api/chat")
async def chat(body:Chat,a=Depends(auth)):
    q=asyncio.Queue()
    async def emit(kind,data): await q.put({"type":kind,"data":data})
    async def job():
        try: await agent.run(a[1],a[0],body.message,emit)
        except Exception:
            import logging; logging.exception("Chat failed")
            await emit("message",{"text":"Genie could not complete the request. Please try again or check server configuration."})
        finally: await q.put(None)
    async def gen():
        task=asyncio.create_task(job())
        try:
            while True:
                event=await q.get()
                if event is None: break
                yield "data: "+json.dumps(event,ensure_ascii=False)+"\n\n"
        finally:
            if not task.done(): task.cancel()
    return StreamingResponse(gen(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
static=Path(__file__).resolve().parents[1]/"static"
@app.get("/")
def home(): return FileResponse(static/"index.html")
app.mount("/static",StaticFiles(directory=static),name="static")
# Root mount keeps exact /mcp endpoint (no trailing-slash redirect).
app.mount("/",mcp_app)
