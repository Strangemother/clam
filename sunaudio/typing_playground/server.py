"""Run with Python 3 and Flask; uses the DLL setting in ../go.bat."""

import ctypes as C
import os
import re
import threading
import time
from pathlib import Path

from flask import Flask, request, jsonify, send_from_directory


ROOT = Path(__file__).resolve().parent
app = Flask(__name__)
lock = threading.RLock()

# Load the native SunVox library.
dll = os.environ.get("DLL") or re.search(
    r'^\s*set\s+"DLL=([^"\r\n]+)"',
    (ROOT.parent / "go.bat").read_text(),
    re.M | re.I,
).group(1)

lib = C.CDLL(dll)
I = C.c_int


def bind(name, args, result=I):
    f = getattr(lib, "sv_" + name)
    f.argtypes = args
    f.restype = result
    return f


# Native API bindings.
init = bind("init", [C.c_char_p, I, I, I])
open_slot = bind("open_slot", [I])
set_event_t = bind("set_event_t", [I, I, I])
get_sample_rate = bind("get_sample_rate", [])
load = bind("load_from_memory", [I, C.c_void_p, C.c_uint32])
send = bind("send_event", [I, I, I, I, I, I, I])
count = bind("get_number_of_modules", [I])
flags = bind("get_module_flags", [I, I])
name = bind("get_module_name", [I, I], C.c_char_p)


def check(n):
    if n < 0:
        raise RuntimeError("SunVox error " + str(n))
    return n


# Initialise one engine and one slot per server process.
# The same slot is reused when loading projects or playing notes.
check(init(b"buffer=256|audiodriver=dsound", 44100, 2, 0))
check(open_slot(0))
# Use immediate event timestamps and report the actual engine sample rate.
set_event_t(0, 1, 0)
print(f"SunVox actual sample rate: {get_sample_rate()} Hz", flush=True)

generation = 0
serial = 0
voices = {}  # Track number -> (module, note token)
modules = {}  # Module number -> module name


# Browser interface.
@app.get("/")
def index():
    return send_from_directory(ROOT, "index.html")


@app.get("/mapping.js")
def mapping():
    return send_from_directory(ROOT, "mapping.js")


# Replace the project in the existing SunVox slot.
@app.post("/load")
def project():
    global generation, modules

    data = request.files["project"].read()

    with lock:
        # Invalidate old release timers and stop existing voices.
        generation += 1
        for track, (module, token) in voices.items():
            send(0, track, 128, 0, module + 1, 0, 0)
        voices.clear()

        buf = C.create_string_buffer(data)
        check(load(0, buf, len(data)))

        modules = {
            i: name(0, i).decode("utf8", "replace")
            for i in range(count(0))
            if flags(0, i) & 1 and name(0, i)
        }

        return jsonify(modules=[
            {"id": i, "name": n}
            for i, n in modules.items()
            if i != 0
        ])


# Handle note-on and note-off requests.
@app.post("/play")
def play():
    global serial

    started = time.perf_counter()

    def response(**payload):
        payload["elapsed_ms"] = (time.perf_counter() - started) * 1000
        return jsonify(**payload)

    d = request.get_json()

    with lock:
        # Release a held note by its unique token.
        if d.get("action") == "release":
            for track, (module, token) in list(voices.items()):
                if token == d.get("token"):
                    check(send(0, track, 128, 0, module + 1, 0, 0))
                    voices.pop(track, None)
                    break
            return response(ok=True)

        # Resolve the requested instrument by number or name.
        m = d["module"]
        if isinstance(m, str):
            m = next((i for i, n in modules.items() if n == m), -1)

        if m not in modules or m == 0:
            return response(error="Unknown instrument"), 400

        note = max(1, min(127, int(d.get("note", 49))))
        velocity = max(1, min(129, int(d.get("velocity", 100))))
        duration = d.get("duration", .15)

        # A null duration holds the note until an explicit release.
        if duration is not None:
            duration = max(.005, min(30, float(duration)))

        # Allocate a free track and send the note immediately.
        serial += 1
        token = serial
        track = next((i for i in range(32) if i not in voices), None)

        if track is None:
            return response(error="All voices busy"), 429

        check(send(0, track, note, velocity, m + 1, 0, 0))
        voices[track] = (m, token)
        epoch = generation

        # Timed notes release only if their original voice is still active.
        def release():
            with lock:
                if generation == epoch and voices.get(track) == (m, token):
                    send(0, track, 128, 0, m + 1, 0, 0)
                    voices.pop(track, None)

        if duration is not None:
            timer = threading.Timer(duration, release)
            timer.daemon = True
            timer.start()

    return response(ok=True, token=token)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8766, debug=False)
