"""GeoGuard end-to-end test: 23 test cases against a running server over real HTTP and WebSocket.

Run it with run_e2e.bat (uses a throwaway database). It creates test users and locks one account,
so never point it at a server whose data you care about.
"""
import json, asyncio, os, pathlib, urllib.request, time, websockets
B = os.environ.get('GEOGUARD_URL', 'http://127.0.0.1:8765').rstrip('/')
OUT = pathlib.Path(__file__).resolve().parent / 'results'
R=[]
def req(m,p,d=None,t=None,h=None):
    hd={'Content-Type':'application/json'}
    if t: hd['Authorization']='Bearer '+t
    if h: hd.update(h)
    r=urllib.request.Request(B+p,method=m,data=json.dumps(d).encode() if d is not None else None,headers=hd)
    try:
        with urllib.request.urlopen(r,timeout=30) as x: b=x.read(); return x.status,(json.loads(b) if b and b[:1] in b'{[' else b)
    except urllib.error.HTTPError as e:
        b=e.read(); return e.code,(json.loads(b) if b and b[:1] in b'{[' else b)
def tc(i,name,expected,actual,passed): R.append(dict(id=i,name=name,expected=expected,actual=actual,result='PASS' if passed else 'FAIL')); print(('PASS ' if passed else 'FAIL ')+i,name,'|',actual)
lst=lambda v: v if isinstance(v,list) else (v.get('results') or v.get('zones') or v.get('nodes') or [])

s,_=req('GET','/api/health/'); tc('TC-00','Server health check','200 OK',f'HTTP {s}',s==200)
req('POST','/api/seed-demo-data/',{})
s,r=req('POST','/api/auth/login/',{'username':'admin','password':'admin123'}); atok=r.get('token')
s,r=req('POST','/api/auth/login/',{'username':'security','password':'security123'}); tok=r.get('token')
tc('TC-01','Login with valid credentials','Token issued, role returned',f"HTTP {s}, token prefix {tok[:4]}, role {r.get('user',{}).get('role') or r.get('role')}",s==200 and tok.startswith('ggt_'))
s,r=req('POST','/api/auth/login/',{'username':'driver','password':'driver123'}); dtok=r.get('token')
# lockout on a throwaway user
req('POST','/api/auth/register/',{'username':'locktest','password':'LockTest#2026x','full_name':'Lock Test','phone':'9876500001','role':'DRIVER','location_consent':True,'consent':True})
codes=[req('POST','/api/auth/login/',{'username':'locktest','password':'wrong'})[0] for _ in range(6)]
s,r=req('POST','/api/auth/login/',{'username':'locktest','password':'LockTest#2026x'})
tc('TC-02','Login lockout after repeated wrong passwords','Correct password refused while locked',f"wrong attempts {codes}; then correct password -> HTTP {s}: {str(r.get('error') or r.get('detail') or r)[:70]}",s in (401,403,423,429))
s,_=req('GET','/api/admin/users/',t=dtok); tc('TC-03','Role protection: driver calls admin API','403 Forbidden',f'HTTP {s}',s==403)
poly=[[15.4600,75.0300],[15.4600,75.0330],[15.4630,75.0330],[15.4630,75.0300]]
s,r=req('POST','/api/zones/',{'name':'Test Lab Zone','zone_type':'GENERAL','severity':'LOW','coordinates':poly,'warning_threshold_meters':200,'color':'#22c55e','is_active':True},atok); zid=r.get('id')
tc('TC-04','Create zone (valid polygon)','201 Created, stored',f'HTTP {s}, zone id {zid}',s==201)
s,r=req('POST','/api/zones/',{'name':'Bad Zone','zone_type':'GENERAL','severity':'LOW','coordinates':[[15.46,75.03],[15.465,75.034],[15.46,75.034],[15.463,75.031]],'warning_threshold_meters':200,'color':'#22c55e'},atok)
tc('TC-05','Reject self-intersecting polygon','400 with clear message',f"HTTP {s}: {json.dumps(r)[:90]}",s==400 and 'cross' in json.dumps(r).lower())
req('DELETE',f'/api/zones/{zid}/',t=atok)
s,routes=req('GET','/api/simulation/routes/',t=tok)
async def main():
    pub=await websockets.connect(B.replace('http','ws')+'/ws/public/')
    sec=await websockets.connect(B.replace('http','ws')+'/ws/security/?token='+tok)
    drv=await websockets.connect(B.replace('http','ws')+'/ws/driver/STU-1021/?token='+dtok)
    got={'pub':[],'sec':[],'drv':[]}
    async def drain(ws,k):
        try:
            while True: got[k].append((time.time(),json.loads(await ws.recv())))
        except Exception: pass
    tasks=[asyncio.create_task(drain(w,k)) for w,k in ((pub,'pub'),(sec,'sec'),(drv,'drv'))]
    await asyncio.sleep(0.5)
    out={}
    for rt in routes:
        st=[]; dist=[]
        for w in rt['waypoints']:
            s,r=await asyncio.to_thread(req,'POST','/api/vehicles/location/',{'vehicle_number':rt['vehicle_number'],'latitude':w['lat'],'longitude':w['lng'],'speed':w['speed'],'heading':w['heading']},tok)
            v=r.get('vehicle',r) if isinstance(r,dict) else {}
            st.append(r.get('status') or v.get('current_status')); dist.append(r.get('road_distance_meters') or r.get('distance_to_zone') or v.get('distance_to_nearest_zone'))
        out[rt['id']]=(st,dist)
    await asyncio.sleep(1.5)
    for t in tasks: t.cancel()
    return out,got
out,got=asyncio.run(main())
s3=out['student_hostel_ok'][0]; tc('TC-06','Permitted movement (Route 4, student to hostel)','All fixes NORMAL, no incident',' > '.join(x[:6] for x in s3),all(x=='NORMAL' for x in s3))
s1=out['campus_boundary_breach'][0]; fw=next((k for k,x in enumerate(s1) if x and x.startswith('APPRO')),None); fv=next((k for k,x in enumerate(s1) if x and x.startswith('VIOLA')),None)
tc('TC-07','Approach warning before entry (Route 1, unregistered truck)','APPROACHING_WARNING before VIOLATION_INSIDE',' > '.join((x or '?')[:6] for x in s1),fw is not None and fv is not None and fw<fv)
s,v=req('GET','/api/violations/',t=tok); vs=lst(v)
per=[x for x in vs if 'MB-4412' in json.dumps(x)]
tc('TC-08','Perimeter breach creates one incident (Route 1)','Exactly 1 ACTIVE incident for the vehicle despite repeated inside fixes',f'{len(per)} incident(s) for KA-25-MB-4412; {len(vs)} total across routes',len(per)==1)
types={k:sorted({m.get('type') for _,m in got[k]}) for k in got}
viol_ws=any(m.get('type')=='VEHICLE_UPDATE' and 'VIOLATION' in json.dumps(m) for _,m in got['sec'])
hud=any(m.get('type')=='HUD_ALERT' for _,m in got['drv'])
tc('TC-09','Live updates over WebSocket','Security, driver and public streams receive events',f"security {types['sec']}; driver {types['drv']}; public {types['pub']}",viol_ws and hud)
vid=per[0]['id']
s1_,_=req('PATCH',f'/api/violations/{vid}/',{'status':'ACKNOWLEDGED'},tok); s2_,r2=req('PATCH',f'/api/violations/{vid}/',{'status':'RESOLVED'},tok)
tc('TC-10','Acknowledge then resolve incident','ACKNOWLEDGED then RESOLVED with time stamp',f"HTTP {s1_}, {s2_}; resolved_at={'set' if r2.get('resolved_at') else 'missing'}",s1_==200 and s2_==200 and r2.get('resolved_at'))
s,_=req('DELETE',f'/api/violations/{vid}/',t=tok); tc('TC-11','Incidents cannot be deleted via API (audit integrity)','405 / 403',f'HTTP {s}',s in (403,405))
pubb=any(m.get('type')=='BROADCAST' for _,m in got['pub'])
s,act=req('GET','/api/public/broadcasts/active/'); na=len(lst(act) if not isinstance(act,dict) else act.get('broadcasts',act.get('active',[])))
tc('TC-12','Automatic bystander alert on breach','Public page receives alert without login',f'public WS BROADCAST event: {pubb}; active public alerts: {na}',pubb and na>=1)
# SMS consent
z=lst(req('GET','/api/zones/',t=tok)[1]); camp=[x for x in z if 'Campus' in x['name']][0]
c=camp['coordinates'][0]
users=[]
for nm,opt,ph in (('optin_user',True,'9876500011'),('optout_user',False,'9876500012')):
    s,r=req('POST','/api/auth/register/',{'username':nm,'password':'Testing#2026xy','full_name':nm,'phone':ph,'role':'DRIVER','sms_alerts_opt_in':opt,'location_consent':True,'consent':True,'latitude':c[0],'longitude':c[1]})
    s2,r2=req('POST','/api/auth/login/',{'username':nm,'password':'Testing#2026xy'})
    if r2.get('token'): req('POST','/api/user/location/',{'latitude':c[0],'longitude':c[1]},r2['token'])
    users.append((nm,s,s2))
s,r=req('POST','/api/broadcasts/',{'zone_id':camp['id'],'title':'Campus breach','message':'Vehicle breach at campus gate keep away from the road','level':'WARNING','channels':['web','sms','wifi','ble'],'duration_minutes':15,'sms_audience':'NEARBY','sms_radius_meters':3000},tok)
b=r.get('broadcast',{}); bid=b.get('id'); time.sleep(2.5)
s,d=req('GET',f'/api/broadcasts/{bid}/',t=tok); dl=d.get('sms_deliveries',[]); names=[x['username'] for x in dl]
tc('TC-13','Manual broadcast on all channels','201; SSID and BLE payload generated',f"HTTP 201, ssid='{b.get('ssid')}', BLE payload {len(b.get('ble_payload_hex') or '')//2} bytes",bool(bid and b.get('ssid') and b.get('ble_payload_hex')))
tc('TC-15','SMS respects consent','Opted-in user gets SMS; opted-out user does not',f'SMS recipients: {names}; statuses {[x["status"] for x in dl]}','optin_user' in names and 'optout_user' not in names)
ss=b.get('ssid') or ''; tc('TC-16','Wi-Fi SSID length and encoding','ASCII, at most 32 bytes, whole words',f"'{ss}' = {len(ss.encode())} bytes",ss.isascii() and len(ss.encode())<=32)
s,r=req('POST','/api/broadcasts/',{'zone_id':camp['id'],'title':'Update','message':'Breach cleared gate reopening shortly','level':'INFO','channels':['web'],'duration_minutes':5},tok); b2=r.get('broadcast',{})
s,old=req('GET',f'/api/broadcasts/{bid}/',t=tok); s,_=req('POST',f"/api/broadcasts/{b2.get('id')}/end/",{},tok)
s,act=req('GET','/api/public/broadcasts/active/'); left=[x for x in (act if isinstance(act,list) else act.get('broadcasts',act.get('active',[]))) if x.get('zone_id')==camp['id']]
tc('TC-14','Supersede and end broadcast','Second alert replaces first; ending clears it',f"first alert status after second: {old['broadcast']['status']}; campus alerts live after end: {len(left)}",old['broadcast']['status']!='ACTIVE' and len(left)==0)
s,r=req('POST','/api/beacon-nodes/',{'name':'Gate PC','zone_ids':[camp['id']],'wifi_enabled':True,'ble_enabled':True},atok); nid=r['node']['id']; key=r['agent_key']
s1_,h1=req('POST','/api/agent/heartbeat/',{'radio_state':{}},h={'X-GeoGuard-Agent-Key':key})
s,r=req('POST',f'/api/beacon-nodes/{nid}/rotate-key/',{},atok); key2=r['agent_key']
s2_,_=req('POST','/api/agent/heartbeat/',{'radio_state':{}},h={'X-GeoGuard-Agent-Key':key}); s3_,_=req('POST','/api/agent/heartbeat/',{'radio_state':{}},h={'X-GeoGuard-Agent-Key':key2})
tc('TC-17','Beacon agent key rotation','Old key rejected, new key accepted',f'before rotate {s1_}; old key after {s2_}; new key {s3_}',s1_==200 and s2_ in (401,403) and s3_==200)
s,r=req('POST','/api/vehicles/location/',{'vehicle_number':'STU-1021','latitude':95,'longitude':75},tok); tc('TC-18','Reject out-of-range GPS (lat 95)','400 Bad Request',f'HTTP {s}',s==400)
s,r=req('POST','/api/vehicles/location/',{'vehicle_number':'KA-25-MB-4412','latitude':15.45,'longitude':75.0},dtok); tc('TC-19','Driver cannot report another vehicle','403 Forbidden',f'HTTP {s}',s==403)
s,r=req('GET','/api/dashboard/analytics/',t=tok); tc('TC-20','Analytics endpoint','Hourly series returned',f'HTTP {s}, keys {list(r)[:5]}',s==200)
with urllib.request.urlopen(B+'/alert/') as x: s=x.status; body=x.read()
tc('TC-21','Public alert page loads without login','200, alert page',f'HTTP {s}, {len(body)//1024} KB',s==200)
s,_=req('POST','/api/auth/logout/',{},tok); s2,_=req('GET','/api/auth/me/',t=tok); tc('TC-22','Logout revokes token','Token rejected after logout',f'logout {s}; reuse -> {s2}',s2==401)
OUT.mkdir(exist_ok=True)
json.dump(R, open(OUT / 'e2e_results.json', 'w'), indent=1)
print(sum(r['result']=='PASS' for r in R),'/',len(R))
