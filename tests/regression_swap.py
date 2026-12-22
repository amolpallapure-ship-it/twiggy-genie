"""Reproduce the live user test with the real MCP client and offline fallback."""
import os,json,httpx
BASE=os.getenv("TEST_URL","http://127.0.0.1:8000")
with httpx.Client(trust_env=False,timeout=150) as h:
    token=h.post(BASE+"/api/eval/token",json={"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500}).json()["token"]
    headers={"Authorization":"Bearer "+token}
    def chat(text):
        r=h.post(BASE+"/api/chat",headers=headers,json={"message":text});r.raise_for_status()
        return [json.loads(x[6:]) for x in r.text.splitlines() if x.startswith("data: ")]
    def cart(): return h.get(BASE+"/api/cart",headers=headers).json()
    chat("order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian")
    old=cart(); assert len(old["items"])==1 and old["items"][0]["spice_level"]>=4
    chat("make it two"); assert cart()==old
    e=chat("yes please"); assert any("clarify" in x["data"]["text"] for x in e if x["type"]=="message")
    assert not h.get(BASE+"/api/orders",headers=headers).json()
    e=chat("Replace the dosa with a less spicy South Indian dish. Keep the total under ₹300.")
    new=cart(); print("replacement:",new)
    assert len(new["items"])==1 and new["items"][0]["id"]!=old["items"][0]["id"]
    assert new["items"][0]["spice_level"]<old["items"][0]["spice_level"]
    assert new["total"]<=300 and new["eta_minutes"]<=30
    assert new["items"][0]["veg_type"]=="veg" and "peanut" not in new["items"][0]["allergens"]
    assert any(x["type"]=="preview" for x in e)
    assert not h.get(BASE+"/api/orders",headers=headers).json()
    chat("yes");assert len(h.get(BASE+"/api/orders",headers=headers).json())==1
    print("PASS: failed budget edit, contextual yes, atomically milder swap, restrictions, fresh confirmation")
