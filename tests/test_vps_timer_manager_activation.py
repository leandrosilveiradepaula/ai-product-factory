"""Live manager proof: recorded clock pair, adversarial state and typed D-Bus."""
import importlib.util
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

spec=importlib.util.spec_from_file_location("manager_launcher",
    Path(__file__).resolve().parents[1]/"scripts/dispatch_factory_vps_wake.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class LiveManagerIdentityTests(unittest.TestCase):
    REAL=1796091316607807
    MONO=3308339952246
    INV="9db247af3a1849188db65cdc3bac233e"
    PID=67498

    def fixture(self):
        t,s=m.TIMER,m.SERVICE
        rows={(t,"Unit"):{"Id":t,"ActiveState":"active","SubState":"running","Triggers":[s]},
              (t,"Timer"):{"LastTriggerUSec":self.REAL,"LastTriggerUSecMonotonic":self.MONO,"Unit":s},
              (s,"Unit"):{"Id":s,"ActiveState":"activating","SubState":"start",
                  "InvocationID":list(bytes.fromhex(self.INV)),"TriggeredBy":[t]},
              (s,"Service"):{"Type":"oneshot","MainPID":self.PID,"ExecMainPID":self.PID,
                  "ExecMainStartTimestamp":self.REAL+12929,
                  "ExecMainStartTimestampMonotonic":self.MONO+12929}}
        env={"TRIGGER_UNIT":t,"INVOCATION_ID":self.INV,
             "TRIGGER_TIMER_REALTIME_USEC":str(self.REAL-900_000_000),
             "TRIGGER_TIMER_MONOTONIC_USEC":str(self.MONO-900_000_000)}
        return rows,env

    def read(self,rows,env,*,clocks=None,read=None):
        return m.manager_timer_activation(env,read=read or (lambda u,i,p:rows[(u,i)].copy()),
            process_id=self.PID,clocks=clocks or (lambda:(self.REAL+100_000,self.MONO+100_000)))

    def test_stale_environment_uses_actual_manager_clock(self):
        rows,env=self.fixture()
        expected={"invocation_id":self.INV,"trigger_usec":self.REAL,
                  "trigger_monotonic_usec":self.MONO,"clock_source":"systemd_manager"}
        self.assertEqual(self.read(rows,env),expected)
        for value in ("","invalid","0","9999999999999999999999"):
            env["TRIGGER_TIMER_REALTIME_USEC"]=value
            self.assertEqual(self.read(rows,env),expected)

    def test_wrong_source_pid_invocation_clock_or_state_fails_closed(self):
        t,s=m.TIMER,m.SERVICE
        for u,i,k,v in [(t,"Unit","SubState","waiting"),(t,"Unit","SubState","elapsed"),
            (t,"Unit","Triggers",["other.service"]),(t,"Timer","Unit","other.service"),
            (t,"Timer","LastTriggerUSec",self.REAL-900_000_000),
            (t,"Timer","LastTriggerUSecMonotonic",self.MONO-900_000_000),
            (s,"Unit","InvocationID",[0]*16),(s,"Unit","TriggeredBy",["other.timer"]),
            (s,"Unit","ActiveState","inactive"),(s,"Unit","SubState","dead"),
            (s,"Service","Type","simple"),(s,"Service","MainPID",0),
            (s,"Service","ExecMainPID",self.PID+1),
            (s,"Service","ExecMainStartTimestamp",self.REAL-1),
            (s,"Service","ExecMainStartTimestampMonotonic",self.MONO-1),
            (s,"Service","ExecMainStartTimestampMonotonic",self.MONO+20_000_000)]:
            rows,env=self.fixture();rows[(u,i)][k]=v
            with self.subTest(key=k,value=v),self.assertRaises(m.TimerIdentityUnavailable):
                self.read(rows,env)
        for k,v in (("TRIGGER_UNIT",""),("TRIGGER_UNIT","manual.service"),
                    ("INVOCATION_ID","0"*32),("INVOCATION_ID","bad")):
            rows,env=self.fixture();env[k]=v
            with self.subTest(key=k),self.assertRaises(m.TimerIdentityUnavailable):
                self.read(rows,env)
        rows,env=self.fixture()
        for clocks in ((self.REAL-1,self.MONO+100_000),
                       (self.REAL+121_000_000,self.MONO+121_000_000),
                       (self.REAL+10_000_000,self.MONO+100_000)):
            with self.subTest(clocks=clocks),self.assertRaises(m.TimerIdentityUnavailable):
                self.read(rows,env,clocks=lambda:clocks)

    def test_snapshot_change_and_unavailable_bus_do_not_sign(self):
        rows,env=self.fixture()
        count=0
        def changing(u,i,p):
            nonlocal count
            v=rows[(u,i)].copy()
            if (u,i)==(m.TIMER,"Timer"):
                count+=1
                if count==2:v["LastTriggerUSec"]+=1
            return v
        with self.assertRaisesRegex(m.TimerIdentityUnavailable,"snapshot_changed"):
            self.read(rows,env,read=changing)
        with patch.object(m,"manager_timer_activation",side_effect=m.TimerIdentityUnavailable("timer_manager_read_unavailable")), \
             patch.object(m,"dispatch",return_value="accepted") as wake, \
             patch.object(m,"_sign") as sign,patch.object(m,"_dispatch_id") as dispatch_id:
            self.assertEqual(m.attested_dispatch("fixture",env=env),
                {"result":"accepted","attested":False,"reason":"timer_manager_read_unavailable"})
            wake.assert_called_once();sign.assert_not_called();dispatch_id.assert_not_called()

    def test_typed_bus_data_and_sanitized_child_environment(self):
        raw=b'{"type":"t","data":1796091316607807}\n{"type":"s","data":"fixture.service"}\n'
        with patch.object(m.subprocess,"run",return_value=subprocess.CompletedProcess([],0,stdout=raw)) as call:
            self.assertEqual(m._manager_properties("fixture.timer","Timer",(("LastTriggerUSec","t"),("Unit","s"))),
                {"LastTriggerUSec":self.REAL,"Unit":"fixture.service"})
            args,kw=call.call_args
            self.assertEqual(args[0][:6],["/usr/bin/busctl","--system","--json=short","--no-pager","--timeout=3s","get-property"])
            self.assertEqual(kw["env"],{"PATH":"/usr/bin:/bin","LC_ALL":"C"})
        for raw in (b"",b"x"*8193,b'{"type":"t","data":true}\n',b'{"type":"t","data":-1}\n',
                    b'{"type":"s","data":"123"}\n',b'{"type":"t","data":18446744073709551616}\n',
                    b'{"type":"t","data":123,"extra":1}\n'):
            with self.subTest(raw=raw[:40]),patch.object(m.subprocess,"run",
                return_value=subprocess.CompletedProcess([],0,stdout=raw)):
                with self.assertRaises(m.TimerIdentityUnavailable):
                    m._manager_properties("fixture.timer","Timer",(("LastTriggerUSec","t"),))
