#!/usr/bin/env python3
"""Owner-run upgrade for the reviewed Studio OpenAI pilot. No model inference.
Requires separately approved hosted metering migration and policy.
Never modifies Factory/CRM credentials, DB password, roles or production.
"""
import argparse
import getpass
import hashlib
import http.client
import ipaddress
import json
import os
from pathlib import Path
import pwd
import re
import socket
import ssl
import stat
import subprocess
import tempfile

SOURCE="5042fac3d784d2597e1cb54bcf971fe437afca3e"
OLD="96605ab94363d6946566015057431a06226952fa"
MODEL="gpt-5.4-mini-2026-03-17"
HOST="api.openai.com"
BLOBS={
 "app/private-generation-worker.js":"4455f4d5d82538cc725eb6601268ff3e008c4969",
 "app/private-generation-queue.js":"85a0d47fda6e41ff14c895dff0580b4c1b40cdcc",
 "app/editorial.js":"89d7b3356fa593817d5f362764277400abeaf2b0",
 "app/server.js":"4b4013062992b9ba03860f3b44f6e993e6048fe1",
 "src/integrations/providers/studio-generation.js":"22eabe5dc07cd21c32b41087b6360dca3df1f71e",
 "ops/systemd/dark-channel-studio-worker.service":"dc6497a6408ddf70b24c17539048ed73b293a6c9",
 "ops/systemd/dark-channel-studio-worker.timer":"31a4846ec84acd0258dca626b8ba9145d7315b4f",
}
ROOT=Path("/opt/dark-channel-studio-worker")
ETC=Path("/etc/dark-channel-studio-worker")
STATE=Path("/var/lib/dark-channel-studio-worker")
NAME="dark-channel-studio-worker"
DROP=Path("/etc/systemd/system")/(NAME+".service.d")
TIMER=NAME+".timer"
SERVICE=NAME+".service"
USER="dark-studio-worker"
NODE=ROOT/"bin/node"
ENV={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8","HOME":"/nonexistent"}

def require(ok,msg):
    if not ok: raise RuntimeError(msg)

def run(args,**kw):
    return subprocess.run([str(x) for x in args],check=True,**kw)

def show(unit,prop):
    return subprocess.check_output(["/usr/bin/systemctl","show",unit,"-p",prop,"--value"],text=True).strip()

def digest(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()

def load_bundle(file):
    b=json.loads(Path(file).read_text())
    require(b["source_repository"]=="leandrosilveiradepaula/dark-channel-studio"
            and b["source_sha"]==SOURCE and b["source_pr"]==13 and b["ci_run"]==46972118449,
            "wrong review source")
    require(b["blobs"]==BLOBS and set(b["files"])==set(BLOBS),"bundle inventory mismatch")
    for k,v in b["files"].items():
        require(digest(v.encode())==BLOBS[k],"source blob mismatch: "+k)
    return b["files"]

def safe_file(p,uid=0,mode=None):
    s=p.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_uid==uid and
        not s.st_mode&0o022 and (mode is None or stat.S_IMODE(s.st_mode)==mode),
        "unsafe file: "+str(p))
    return s

def replace(p,data,mode,uid=0,gid=0):
    require(not p.is_symlink(),"symlink target")
    fd,tmp=tempfile.mkstemp(prefix=".studio-",dir=p.parent)
    try:
        os.fchmod(fd,mode);os.fchown(fd,uid,gid)
        with os.fdopen(fd,"wb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
        d=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(d)
        finally:os.close(d)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def symlink_current(target):
    p=ROOT/".current-openai"
    require(not p.exists() and not p.is_symlink(),"pending current switch")
    p.symlink_to(target)
    os.replace(p,ROOT/"current")

def db_ready():
    user=pwd.getpwnam(USER)
    require(user.pw_uid!=0 and user.pw_shell=="/usr/sbin/nologin","unexpected worker identity")
    safe_file(ETC/"pgpass",user.pw_uid,0o600)
    safe_file(ETC/"pg_service.conf",0,0o640)
    sql="""select session_user=current_user and session_user='dark_studio_worker'
      and has_function_privilege(current_user,'studio_private_generation.claim()','EXECUTE')
      and has_function_privilege(current_user,'studio_private_generation.reserve_openai_call(uuid,uuid,integer,text,text)','EXECUTE')
      and has_function_privilege(current_user,'studio_private_generation.settle_openai_call(uuid,uuid,uuid,jsonb)','EXECUTE')
      and not has_table_privilege(current_user,'studio_private_generation.openai_usage','SELECT,INSERT,UPDATE,DELETE')
      and not has_table_privilege(current_user,'studio_private_generation.openai_policy','SELECT,INSERT,UPDATE,DELETE')
      and not has_table_privilege(current_user,'public.studio_documents','SELECT,INSERT,UPDATE,DELETE');"""
    args=["/usr/sbin/runuser","-u",USER,"--","/usr/bin/psql","-X","-w","-q","-t","-A",
          "-v","ON_ERROR_STOP=1","-d","service=dark-studio-worker sslmode=verify-full connect_timeout=10"]
    p=subprocess.run(args,input=sql,text=True,capture_output=True,timeout=25,
      env={**ENV,"PGSERVICEFILE":str(ETC/"pg_service.conf"),"PGPASSFILE":str(ETC/"pgpass")})
    require(p.returncode==0 and p.stdout.strip()=="t","paid migration or worker ACL not verified")
    print("STUDIO_DB_METERING_ACL=PASS")

def api_check(key):
    ctx=ssl.create_default_context()
    ips=sorted({ipaddress.ip_address(x[4][0]) for x in socket.getaddrinfo(HOST,443,0,socket.SOCK_STREAM)},key=str)
    require(0<len(ips)<=16 and all(x.is_global for x in ips),"unexpected OpenAI DNS addresses")
    # Verify every allowed address with the official server name before enabling egress.
    live=[]
    for ip in ips:
        try:
            with socket.create_connection((str(ip),443),timeout=5) as raw:
                with ctx.wrap_socket(raw,server_hostname=HOST) as tls:
                    require(tls.version() in ("TLSv1.2","TLSv1.3"),"insecure TLS")
                    live.append(ip)
        except OSError:
            continue
    require(bool(live),"official OpenAI TLS unavailable")
    # Use the official HTTPS endpoint only, never redirects or model inference.
    c=http.client.HTTPSConnection(HOST,443,timeout=12,context=ctx)
    try:
        c.request("GET","/v1/models/"+MODEL,headers={"Authorization":"Bearer "+key,
            "Accept":"application/json","Connection":"close"})
        resp=c.getresponse()
        print("OPENAI_MODEL_METADATA_HTTP="+str(resp.status))
        require(resp.status==200,"OpenAI key/model metadata rejected; no change")
        data=resp.read(32769)
        require(len(data)<=32768 and json.loads(data).get("id")==MODEL,"model metadata mismatch")
    finally:c.close()
    # Existing resolver only: do not permit external DNS addresses.
    dns=[]
    for l in Path("/etc/resolv.conf").read_text().splitlines():
        p=l.split()
        if len(p)>=2 and p[0]=="nameserver":
            addr=ipaddress.ip_address(p[1])
            require(addr.is_loopback,"external DNS resolver requires separate egress review")
            dns.append(addr)
    require(bool(dns),"local resolver unavailable")
    print("OPENAI_AUTH_MODEL_TLS=PASS; no inference")
    return live+dns

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("bundle");ap.add_argument("--activate",action="store_true")
    args=ap.parse_args()
    files=load_bundle(args.bundle)
    print("STUDIO_OPENAI_BUNDLE=PASS")
    if not args.activate:return
    require(os.geteuid()==0,"use root terminal")
    require(all(not os.statvfs(p).f_flag&os.ST_RDONLY for p in ("/etc","/opt","/var/lib","/run")),
            "read-only host mount")
    require((ROOT/"current").is_symlink() and (ROOT/"current").resolve()==ROOT/"releases"/OLD,
            "existing release changed; refuse unexpected switch")
    require(safe_file(NODE).st_uid==0 and hashlib.sha256(NODE.read_bytes()).hexdigest()==
            "2f822d544601dfff107f57d945b649d15c5bf6302595735a6bd9cdc7ee9669bd","Node provenance mismatch")
    paths=[ETC/"provider.env",DROP/"10-runtime.conf",DROP/"30-provider.conf"]
    for p in paths:safe_file(p,mode=0o600 if p.name=="provider.env" else 0o644)
    for name in (SERVICE,TIMER):
        p=Path("/etc/systemd/system")/name
        safe_file(p,mode=0o644)
        require(digest(p.read_bytes())==BLOBS["ops/systemd/"+name],"unit source changed")
    db_ready()
    require(input("Confirm approved $5 Studio pilot, hosted policy, dedicated key and no queued/leased jobs (type APPROVED): ").strip()=="APPROVED",
            "pilot activation not approved")
    key=getpass.getpass("Dedicated OpenAI Platform API key (hidden): ")
    require(re.fullmatch(r"sk-[\x21-\x7e]{1,997}",key) is not None,"invalid key format")
    allowed=api_check(key)
    release=ROOT/"releases"/SOURCE
    for name,data in files.items():
        p=release/name
        for d in (p.parent,*p.parents):
            require(not d.is_symlink(),"symlink release path")
        p.parent.mkdir(parents=True,exist_ok=True)
        if p.exists():
            safe_file(p,mode=0o644);require(p.read_bytes()==data.encode(),"release file differs")
        else:replace(p,data.encode(),0o644)
    for name in files:
        if name.endswith(".js"):
            run(["/usr/sbin/runuser","-u",USER,"--",NODE,"--check",release/name],env=ENV)
    run(["/usr/sbin/runuser","-u",USER,"--",NODE,"-e",
         "require(process.argv[1]); console.log('STUDIO_OPENAI_MODULE_LOAD=PASS')",
         release/"app/private-generation-worker.js"],env=ENV)
    require(show(TIMER,"ActiveState")=="active","existing timer not active")
    # Stop only this timer; never kill an in-flight service.
    run(["/usr/bin/systemctl","stop",TIMER])
    require(show(SERVICE,"ActiveState") in ("inactive","failed"),"worker busy; timer stopped safely")
    backups={p:(p.read_bytes(),p.stat()) for p in paths}
    old_target=(ROOT/"current").resolve()
    env={"STUDIO_PRIVATE_QUEUE_ENABLED":"true","STUDIO_PRIVATE_GENERATION_ENABLED":"false",
         "STUDIO_OPENAI_PAID_ENABLED":"true","STUDIO_OPENAI_MODEL":MODEL,
         "STUDIO_OPENAI_API_KEY":key,"STUDIO_OPENAI_TIMEOUT_MS":"180000"}
    data=("".join(k+"="+json.dumps(v)+"\n" for k,v in env.items())).encode()
    runtime=("[Service]\nExecStart=\nExecStart=/usr/bin/flock --nonblock "+str(STATE/"worker.lock")+" "+
        str(NODE)+" "+str(release/"app/private-generation-worker.js")+" --queue-once\n").encode()
    net=("[Service]\n"+"".join("IPAddressAllow="+str(ipaddress.ip_network(ip))+"\n" for ip in sorted(set(allowed),key=str))).encode()
    try:
        replace(paths[0],data,0o600)
        replace(paths[1],runtime,0o644)
        replace(paths[2],net,0o644)
        symlink_current(release)
        run(["/usr/bin/systemctl","daemon-reload"])
        require("10.66.66.1" not in show(SERVICE,"IPAddressAllow"),"old IBM network still allowed")
        require(show(SERVICE,"User")==USER and show(SERVICE,"NoNewPrivileges")=="yes","sandbox drift")
        # Keep timer stopped: the operator/Control Plane verifies the policy,
        # zero pending jobs and exact configuration, then starts it separately.
        print("STUDIO_OPENAI_WORKER_PREPARED=PASS; TIMER=inactive")
        print("CANDIDATE_SHA="+SOURCE)
        print("NO_INFERENCE; NO_DB_ADMIN_PASSWORD; NO_PRODUCTION_DEPLOYMENT")
    except Exception:
        for p,(data,s) in backups.items():replace(p,data,stat.S_IMODE(s.st_mode),s.st_uid,s.st_gid)
        if (ROOT/"current").resolve()!=old_target:symlink_current(old_target)
        subprocess.run(["/usr/bin/systemctl","daemon-reload"],check=False)
        raise RuntimeError("upgrade failed; previous config restored; Studio timer stopped")

if __name__=="__main__":
    try:main()
    except Exception as error:
        print("STUDIO_OPENAI_UPGRADE=BLOCKED; "+(str(error) if type(error) is RuntimeError else type(error).__name__))
        raise SystemExit(1)
