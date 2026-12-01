#!/usr/bin/env python3
"""Credential-free actual systemd fixture; never dispatch or sign."""
import importlib.util
import json
import os
import sys
from pathlib import Path

def main():
    root=Path(__file__).resolve().parent
    if len(sys.argv)!=3 or not root.name.startswith("factory-vps-manager-contract-"):
        raise SystemExit("invalid fixture")
    timer,service=sys.argv[1:]
    spec=importlib.util.spec_from_file_location("launcher",root/"launcher.py")
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    env=dict(os.environ)
    # Simulate stale environment only, not the manager's state. On manual
    # start the copied trigger unit must not authorize signing.
    env.update(TRIGGER_UNIT=timer,TRIGGER_TIMER_REALTIME_USEC="1",TRIGGER_TIMER_MONOTONIC_USEC="1")
    try:
        actual=mod.manager_timer_activation(env,timer=timer,service=service)
        result={"accepted":True,**actual}
    except mod.TimerIdentityUnavailable as exc:
        result={"accepted":False,"reason":str(exc)}
    result.update({"actual_trigger_unit":os.environ.get("TRIGGER_UNIT",""),
                   "writes":0,"paid_calls":0,"production_certificate":False})
    output=root/"out"/"receipt.json"
    temp=output.with_suffix(".tmp")
    temp.write_text(json.dumps(result,sort_keys=True)+"\n",encoding="utf-8")
    temp.replace(output)

if __name__=="__main__":
    main()
