"""Live HTTP chat confirmation and multi-turn checks, offline or live model."""
import os,json,httpx
BASE=os.getenv("TEST_URL","http://127.0.0.1:8000")
with httpx.Client(trust_env=False,timeout=150) as h:
    token=h.post(BASE+"/api/eval/token",json={"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":1500}).json()["token"]
    headers={"Authorization":"Bearer "+token}
    def chat(text):
        r=h.post(BASE+"/api/chat",headers=headers,json={"message":text});r.raise_for_status()
        return [json.loads(x[6:]) for x in r.text.splitlines() if x.startswith("data: ")]
    assert not h.get(BASE+"/api/orders",headers=headers).json()
    e=chat("a vegetarian dinner under 700")
    assert any(x["type"]=="preview" for x in e)
    initial=h.get(BASE+"/api/cart",headers=headers).json()
    assert len(initial["items"])==1
    assert not h.get(BASE+"/api/orders",headers=headers).json()
    e=chat("make it two")
    c=h.get(BASE+"/api/cart",headers=headers).json()
    assert c["items"][0]["quantity"]==2
    assert not h.get(BASE+"/api/orders",headers=headers).json()
    assert any(x["type"]=="preview" for x in e)
    chat("yes")
    assert len(h.get(BASE+"/api/orders",headers=headers).json())==1
    chat("yes")
    assert len(h.get(BASE+"/api/orders",headers=headers).json())==1
    print("PASS: user chat, same MCP tools, multi-turn quantity, preview, explicit approval, duplicate approval blocked")
