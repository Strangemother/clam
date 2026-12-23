"""Build and audition a procedural keyboard using the existing SunVox player."""
import ctypes
import random
import time
from pathlib import Path
import tkinter as tk
from player import Player

ROOT = Path(__file__).resolve().parent

def build(p):
    lib, slot = p.svlib, p.slotnr
    lib.sv_get_module_ctl_name.restype = ctypes.c_char_p
    def module(kind, name, x, y):
        return p.sv_new_module(slot, kind, name, x, y, 0)
    def ctl(m, name, fraction):
        for i in range(lib.sv_get_number_of_module_ctls(slot, m)):
            label = lib.sv_get_module_ctl_name(slot, m, i)
            if label and label.decode().lower() == name.lower():
                lo = lib.sv_get_module_ctl_min(slot, m, i, 0)
                hi = lib.sv_get_module_ctl_max(slot, m, i, 0)
                value = round(lo + (hi-lo)*fraction)
                if lib.sv_set_module_ctl_value(slot, m, i, value, 0) < 0:
                    raise RuntimeError(name)
                return
        raise RuntimeError("Missing controller: " + name)
    # Analog Generator waveform 3 is noise; triangle provides the body.
    layers = []
    for name, wave, volume, release, x in [
        ("Click", 3, .25, .012, 320),
        ("Clack", 3, .18, .035, 512),
        ("Body", 0, .12, .045, 704),
    ]:
        m = module("Analog Generator", name, x, 320)
        if m < 0:
            raise RuntimeError("Cannot create " + name)
        # Waveform is an enumerated native controller, not a normalized value.
        for i in range(lib.sv_get_number_of_module_ctls(slot, m)):
            label = lib.sv_get_module_ctl_name(slot, m, i)
            if label and label.decode().lower() == "waveform":
                if lib.sv_set_module_ctl_value(slot, m, i, wave, 0) < 0:
                    raise RuntimeError("Cannot set waveform")
                break
        else:
            raise RuntimeError("Missing waveform controller")
        ctl(m, "Volume", volume)
        ctl(m, "Attack", 0)
        ctl(m, "Release", release)
        p.sv_connect_module(m, 0)
        layers.append(m)
    return layers

def main():
    dll = "C:/dev/clam/sunaudio/sunvox_lib-2.1.4d/sunvox_lib/sunvox_lib/windows/lib_x86_64/sunvox.dll"
    p = Player(dll, slotnr=0)
    if not p._open:
        raise RuntimeError("SunVox slot failed to open")
    layers = build(p)
    target = ROOT / "assets/keyboard.sunvox"
    if p.save_file(str(target)) != 0:
        raise RuntimeError("Could not save keyboard patch")
    print("Saved", target)
    root = tk.Tk()
    root.title("SunVox keyboard audition")
    tk.Label(root, text="Type below to audition the procedural keyboard").pack(padx=20,pady=12)
    entry = tk.Text(root, width=55, height=8)
    entry.pack(padx=20,pady=12)
    entry.focus_set()
    counter = 0
    def hit(event):
        nonlocal counter
        if event.keysym in ("Shift_L","Shift_R","Control_L","Control_R","Alt_L","Alt_R"):
            return
        base = (counter % 16)*3
        counter += 1
        for i, m in enumerate(layers):
            track = base+i
            note = (42 if i == 2 else 61) + random.randint(-2,2)
            p.sv_send_event(track, note, random.randint(85,110), m)
            root.after(5+i*4, lambda t=track, mod=m: p.sv_send_event(t,128,129,mod))
    entry.bind("<KeyPress>", hit)
    root.mainloop()

if __name__ == "__main__":
    main()
