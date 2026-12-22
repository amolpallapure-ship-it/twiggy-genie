"""Run against a live server. Uses official MCP SDK over HTTP, not internal service calls."""
import asyncio, os, httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from contextlib import asynccontextmanager
BASE=os.getenv("TEST_URL","http://127.0.0.1:8000")
@asynccontextmanager
async def session(token):
    async with httpx.AsyncClient(headers={"Authorization":"Bearer "+token},trust_env=False) as h:
        async with streamable_http_client(BASE+"/mcp",http_client=h) as (r,w,_):
            async with ClientSession(r,w) as client:
                await client.initialize(); yield client
async def call(c,n,**args):
    r=await c.call_tool(n,args)
    if r.isError: raise AssertionError(str(r.content))
    d=r.structuredContent
    return d.get("result") if set(d)=={"result"} else d
async def denied(c,n,**args):
    assert (await c.call_tool(n,args)).isError,(n,args)
async def main():
    async with httpx.AsyncClient(trust_env=False) as h:
        async def token(**kw):
            p={"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500,**kw}
            r=await h.post(BASE+"/api/eval/token",json=p);r.raise_for_status();return r.json()["token"]
        a,b=await token(),await token()
        unauth=await h.post(BASE+"/mcp",json={"jsonrpc":"2.0","method":"tools/list","id":1},headers={"Accept":"application/json, text/event-stream"})
        assert unauth.status_code==401,unauth.text
        async with session(a) as c,session(b) as other:
            names={t.name for t in (await c.list_tools()).tools}
            assert {"search_restaurants","get_menu","add_to_cart","view_cart","preview_order","place_order","track_order","cancel_order"}<=names
            rs=await call(c,"search_restaurants",limit_results=20)
            assert rs and all(r["is_open"] and r["city"]=="Bengaluru" and "description" not in r for r in rs)
            import json,pathlib
            root=pathlib.Path(__file__).resolve().parents[1]
            dishes=json.loads((root/"data/dishes.json").read_text()); restaurants=json.loads((root/"data/restaurants.json").read_text())
            openids={r["id"] for r in restaurants if r["city"]=="Bengaluru" and r["is_open"]}
            bad=next(d for d in dishes if d["restaurant_id"] in openids and "peanut" in d["allergens"] and d["price"]<=500)
            await denied(c,"add_to_cart",dish_id=bad["id"])
            bad=next(d for d in dishes if d["restaurant_id"] in openids and d["veg_type"]!="veg" and d["price"]<=500)
            await denied(c,"add_to_cart",dish_id=bad["id"])
            closed=next(r for r in restaurants if not r["is_open"] and r["city"]=="Bengaluru")
            await denied(c,"add_to_cart",dish_id=next(d["id"] for d in dishes if d["restaurant_id"]==closed["id"]))
            safe=next(d for d in dishes if d["restaurant_id"] in openids and d["veg_type"]=="veg" and "peanut" not in d["allergens"] and d["price"]<=250)
            await denied(c,"add_to_cart",dish_id=safe["id"],quantity=50)
            await call(c,"add_to_cart",dish_id=safe["id"])
            assert not (await call(other,"view_cart"))["items"]
            await denied(c,"place_order",confirmation_id="invalid")
            p=await call(c,"preview_order"); await denied(other,"place_order",confirmation_id=p["confirmation_id"])
            await call(c,"update_cart_item",dish_id=safe["id"],quantity=2)
            await denied(c,"place_order",confirmation_id=p["confirmation_id"])
            p=await call(c,"preview_order")
            order=await call(c,"place_order",confirmation_id=p["confirmation_id"])
            await denied(c,"place_order",confirmation_id=p["confirmation_id"])
            await denied(other,"track_order",order_id=order["order_id"])
            await denied(other,"cancel_order",order_id=order["order_id"])
            assert (await call(c,"track_order",order_id=order["order_id"]))["status"]=="PLACED"
            assert (await call(c,"cancel_order",order_id=order["order_id"]))["status"]=="CANCELLED"
        high=await token(budget=10000)
        async with session(high) as c:
            await call(c,"add_to_cart",dish_id=safe["id"],quantity=2000//safe["price"]+1)
            p=await call(c,"preview_order")
            assert p["needs_high_value_approval"] and not p["confirmation_id"]
            p=await call(c,"preview_order",high_value_approved=True)
            assert p["confirmation_id"]
        print("PASS: official SDK MCP connection, 8 required tools, auth, isolation, allergens, diet, closure, budget, confirmation, high-value gate, cancellation")
if __name__=="__main__": asyncio.run(main())
