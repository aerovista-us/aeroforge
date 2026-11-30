"""Fixed failure probes for disposable rootless workers only."""
import argparse
import datetime as dt
import json
import pathlib
import subprocess
import time
import uuid

import forge_runner_acceptance as a

# No user-provided code, no unbounded fork loop, no writes outside container.
PROBES = {
    "oom": """import time
blocks=[]
for _ in range(24):
 blocks.append(bytearray(8*1024*1024))
 time.sleep(.03)
raise SystemExit(91)
""",
    "pid": """import errno,json,subprocess,sys
children=[]
denied=False
try:
 for _ in range(40):
  try:
   children.append(subprocess.Popen([sys.executable,'-c','import time;time.sleep(15)']))
  except OSError as exc:
   if exc.errno!=errno.EAGAIN: raise
   denied=True
   break
 print(json.dumps({'denied':denied,'children':len(children)}),flush=True)
finally:
 for child in children: child.terminate()
 for child in children: child.wait(timeout=3)
sys.exit(0 if denied else 92)
""",
    "timeout": """import subprocess,sys,time
subprocess.Popen([sys.executable,'-c','import time;time.sleep(20)'])
print('ready',flush=True)
time.sleep(20)
""",
}

def checked(args, timeout=12):
    result=a.execute(args,timeout=timeout)
    if result.returncode:
        raise a.AcceptanceDenied("Docker command failed: "+args[1])
    return result.stdout

def inspect(name):
    return json.loads(checked(["docker","inspect",name]))[0]

def cleanup(name):
    # Remove by generated name even if create timed out or emitted no ID.
    result=a.execute(["docker","rm","-f",name],timeout=15)
    # Require successful daemon query and exact-name absence, not just inspect failure.
    remaining=checked(["docker","ps","-a","--filter","name=^/"+name+"$","--format","{{.Names}}"])
    if name in remaining.splitlines():
        raise a.AcceptanceDenied("Container cleanup not verified")
    if result.returncode and "No such container" not in (result.stderr or ""):
        raise a.AcceptanceDenied("Container cleanup command failed")

def validate(kind,state,output,timed_out):
    if state.get("Running") is not False or state.get("Status")!="exited":
        raise a.AcceptanceDenied("Container termination not proven")
    if kind=="oom":
        ok=not timed_out and state.get("OOMKilled") is True and state.get("ExitCode")==137
    elif kind=="pid":
        proof=json.loads(output.strip().splitlines()[-1])
        ok=(not timed_out and state.get("OOMKilled") is False and state.get("ExitCode")==0
            and proof.get("denied") is True and type(proof.get("children")) is int
            and 1<=proof["children"]<a.PIDS)
    else:
        ok=(timed_out and "ready" in output.splitlines() and state.get("OOMKilled") is False
            and state.get("ExitCode")==137)
    if not ok:
        raise a.AcceptanceDenied("Fault expectation failed: "+kind)

def run_fault(kind,image):
    if kind not in PROBES:
        raise a.AcceptanceDenied("Unknown fixed probe")
    a.check_host()
    a.docker_preflight(image)
    name="aeroforge-fault-"+uuid.uuid4().hex
    command=a.build_command(image,name)
    command[-1]=PROBES[kind]
    started=time.monotonic()
    timed_out=False
    output=""
    try:
        cid=checked(command,timeout=20).strip()
        if not a.CID_RE.fullmatch(cid):
            raise a.AcceptanceDenied("Invalid container ID")
        policy=a.verify_container(inspect(name))
        # Run the previously verified boundary probe separately before this suite.
        try:
            proc=a.execute(["docker","start","-a",cid],timeout=5 if kind=="timeout" else a.WALL_TIMEOUT)
            output=proc.stdout
        except subprocess.TimeoutExpired as exc:
            if kind!="timeout": raise
            timed_out=True
            output=exc.stdout or ""
            if isinstance(output,bytes): output=output.decode("utf-8","replace")
            checked(["docker","kill","--signal=KILL",cid])
        state=inspect(name)["State"]
        validate(kind,state,output,timed_out)
        evidence={"accepted":True,"policy_checks":policy,"exit_code":state["ExitCode"],
                  "oom_killed":state["OOMKilled"],"timed_out":timed_out,
                  "elapsed_seconds":round(time.monotonic()-started,3)}
        if kind=="pid": evidence["pid_proof"]=json.loads(output.strip().splitlines()[-1])
    finally:
        cleanup(name)
    evidence["cleanup_verified"]=True
    a.check_host()
    return evidence

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--image-id",required=True)
    parser.add_argument("--approve-runtime",action="store_true")
    parser.add_argument("--output",required=True)
    args=parser.parse_args()
    report={"schema":"aeroforge.failure-assurance.v0.3.3","accepted":False,
            "production_admission":False,"image_id":args.image_id,"faults":{},
            "captured_utc":dt.datetime.now(dt.timezone.utc).isoformat()}
    try:
        report["host"]=a.check_host()
        a.docker_preflight(args.image_id)
        if not args.approve_runtime: raise a.AcceptanceDenied("Explicit approval required")
        report["baseline"]=a.run_runtime(args.image_id,report["host"])
        for kind in PROBES:
            report["faults"][kind]=run_fault(kind,args.image_id)
        report["accepted"]=True
    except Exception as exc:
        report["failure_type"]=type(exc).__name__
        # No arbitrary daemon stderr or environment contents in evidence.
        if isinstance(exc,a.AcceptanceDenied): report["failure"]=str(exc)[:160]
    finally:
        target=pathlib.Path(args.output)
        with target.open("x",encoding="utf-8") as handle:
            json.dump(report,handle,indent=2)
            handle.write("\n")
        target.chmod(0o600)
    return 0 if report["accepted"] else 2

if __name__=="__main__":
    raise SystemExit(main())

