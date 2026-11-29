"""Test-owned malformed worker; never selected by a ROS request."""
import json,sys,time
request=sys.stdin.buffer.readline()
mode=sys.argv[1]
if mode=="exit": raise SystemExit(3)
if mode=="timeout": time.sleep(2)
elif mode=="malformed": print("not JSON",flush=True)
elif mode=="oversize": print("x"*17000,flush=True)
else:
    value=json.loads(request);print(json.dumps(dict(schema_version=1,request_id="r999999",episode_id=value["episode_id"],sim_time=value["sim_time"],status="ok",decision="PLAN",reason="fault",data={})),flush=True)
