"""Integration test using a fake OpenAI-compatible provider, not a live LLM."""
import json,os,subprocess,sys,tempfile,time,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import httpx
ROOT=Path(__file__).resolve().parents[1]
requests=[]
class Provider(BaseHTTPRequestHandler):
    def do_POST(self):
        req=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        requests.append(req)
        if "chicken biryani" in req["messages"][-1]["content"].lower():
            status=503; data={"error":"simulated outage"}
        elif "something spicy" in req["messages"][-1]["content"].lower() or "jain food" in req["messages"][-1]["content"].lower():
            status=200;data={"choices":[{"message":{"role":"assistant","content":"I could not find a suitable option. Would you like to change your request?"}}],"usage":{"prompt_tokens":100,"completion_tokens":20}}
        else:
            status=200;data={"choices":[{"message":{"content":None,"tool_calls":[{"id":"fake-1","type":"function","function":{"name":"add_best_match","arguments":json.dumps({"query":"masala dosa","diet":"veg","budget":300,"max_eta":30,"min_spice":4})}}]}}],"usage":{"prompt_tokens":100,"completion_tokens":20}}
        self.send_response(status);self.send_header("Content-Type","application/json");self.end_headers();self.wfile.write(json.dumps(data).encode())
    def log_message(self,*args):pass
def run():
    with tempfile.TemporaryDirectory() as tmp:
        fake=ThreadingHTTPServer(("127.0.0.1",0),Provider)
        threading.Thread(target=fake.serve_forever,daemon=True).start()
        env={k:v for k,v in os.environ.items() if not k.lower().endswith("_proxy")}
        env.update(TWIGGY_DB=tmp+"/test.db",LLM_API_KEY="mock-only",LLM_BASE_URL=f"http://127.0.0.1:{fake.server_port}/v1",MCP_URL="http://127.0.0.1:8011/mcp",PUBLIC_URL="http://127.0.0.1:8011")
        proc=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8011"],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            with httpx.Client(trust_env=False,timeout=60) as h:
                base="http://127.0.0.1:8011"
                for _ in range(50):
                    try:
                        if h.get(base+"/health").status_code==200:break
                    except httpx.RequestError: pass
                    time.sleep(.2)
                else: raise RuntimeError("Server not ready")
                def check(city,diet,allergens,text,mode):
                    token=h.post(base+"/api/eval/token",json={"city":city,"diet":diet,"allergens":allergens,"budget":500}).json()["token"]
                    headers={"Authorization":"Bearer "+token}
                    response=h.post(base+"/api/chat",headers=headers,json={"message":text}); response.raise_for_status()
                    e=[json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
                    metrics=next(x["data"] for x in e if x["type"]=="metrics")
                    assert metrics["mode"]==mode,metrics
                    assert any(x["type"]=="preview" for x in e),e
                    assert not h.get(base+"/api/orders",headers=headers).json()
                    cart=h.get(base+"/api/cart",headers=headers).json()
                    assert cart["items"] and cart["total"]<=500
                    return cart
                cart=check("Bengaluru","veg",["peanut"],"Order a spicy masala dosa under 300 in 30 minutes","hybrid_llm")
                assert cart["total"]<=300 and cart["eta_minutes"]<=30 and cart["items"][0]["spice_level"]>=4
                assert len(requests)==1,requests
                cart=check("Mumbai","nonveg",[],"Chicken biryani for two","hybrid_fallback")
                assert len(requests)==3 and cart["items"][0]["quantity"]==2
                cart=check("Bengaluru","veg",["peanut"],"order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian","hybrid_recovery")
                assert cart["total"]<=300 and cart["eta_minutes"]<=30 and cart["items"][0]["spice_level"]>=4
                assert "peanut" not in cart["items"][0]["allergens"]
                for city in ("Chennai","Bengaluru"):
                    cart=check(city,"jain",["gluten"],"jain food, gluten free","hybrid_recovery")
                    assert cart["items"][0]["jain_friendly"] and "gluten" not in cart["items"][0]["allergens"]
                assert len(requests)==6
                print("PASS: real HTTP MCP + mock provider one-call matching, transient retry, transparent fallback, no-match recovery in all three reported cases, no unauthorized order")
        finally: proc.terminate();proc.wait();fake.shutdown()
if __name__=="__main__":run()
