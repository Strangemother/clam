"""Run: python keyboard_demo.py"""
import ctypes as C
import os, re, sys, time, random
from pathlib import Path

def main():
    launcher = Path(__file__).resolve().with_name("go.bat")
    dll = sys.argv[1] if len(sys.argv)>1 else os.environ.get("DLL")
    if not dll:
        match = re.search(r'^\s*set\s+"DLL=([^"\r\n]+)"', launcher.read_text(), re.I|re.M)
        if not match:
            raise RuntimeError(f"DLL setting not found in {launcher}")
        dll = match.group(1)
    lib = C.CDLL(str(Path(dll).resolve(strict=True)))
    I,S = C.c_int,C.c_char_p
    def bind(n,args,result=I):
        f=getattr(lib,"sv_"+n)
        f.argtypes,f.restype=args,result
        return f
    init=bind("init",[S,I,I,I])
    deinit=bind("deinit",[])
    op=bind("open_slot",[I]); close=bind("close_slot",[I])
    lock=bind("lock_slot",[I]); unlock=bind("unlock_slot",[I])
    new=bind("new_module",[I,S,S,I,I,I])
    connect=bind("connect_module",[I,I,I])
    count=bind("get_number_of_module_ctls",[I,I])
    name=bind("get_module_ctl_name",[I,I,I],S)
    lo=bind("get_module_ctl_min",[I,I,I,I]); hi=bind("get_module_ctl_max",[I,I,I,I])
    setctl=bind("set_module_ctl_value",[I,I,I,I,I])
    send=bind("send_event",[I,I,I,I,I,I,I])
    save=bind("save",[I,S])
    def check(v,label):
        if v<0: raise RuntimeError(f"{label}: {v}")
        return v
    def ctl(m,label,value,fraction=False,optional=False):
        for i in range(count(0,m)):
            n=name(0,m,i)
            if n and n.decode().strip().lower()==label.lower():
                a,b=lo(0,m,i,0),hi(0,m,i,0)
                v=round(a+(b-a)*value) if fraction else value
                if not a<=v<=b: raise ValueError(f"{label}: {v} outside {a}..{b}")
                check(setctl(0,m,i,v,0),label)
                return
        if not optional: raise RuntimeError(f"Missing controller {label}")
    check(init(None,44100,2,0),"init")
    try:
        check(op(0),"open slot")
        try:
            check(lock(0),"lock")
            try:
                click=check(new(0,b"Generator",b"Click",320,320,0),"Click")
                body=check(new(0,b"Generator",b"Body",700,320,0),"Body")
                for m,wave,vol,release in [(click,3,.28,.008),(body,3,.20,.018)]:
                    ctl(m,"Waveform",wave)
                    ctl(m,"Volume",vol,True)
                    ctl(m,"Attack",0,True)
                    ctl(m,"Release",release,True)
                    ctl(m,"Sustain",0,optional=True)
                    f=check(new(0,b"Filter",b"Click HP" if m==click else b"Clack BP",320 if m==click else 700,480,0),"filter")
                    ctl(f,"Type",1 if m==click else 2)
                    ctl(f,"Freq",3800 if m==click else 1100)
                    ctl(f,"Resonance",.08 if m==click else .25,True)
                    check(connect(0,m,f),"connect generator")
                    check(connect(0,f,0),"connect filter")
            finally:
                check(unlock(0),"unlock")
            target=Path(__file__).resolve().with_name("keyboard.sunvox")
            check(save(0,str(target).encode()),"save")
            print("Saved",target,flush=True)
            for k in range(24):
                for t,m,velocity in [(0,click,110),(1,body,85)]:
                    check(send(0,t,61,velocity+random.randint(-12,12),m+1,0,0),"note on")
                    time.sleep(.004)
                    check(send(0,t,128,0,m+1,0,0),"note off")
                    if t==0:
                        time.sleep(.011)
                time.sleep(random.uniform(.08,.19))
            time.sleep(.5)
        finally:
            close(0)
    finally:
        deinit()

if __name__=="__main__":
    main()
