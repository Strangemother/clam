# Pipes

## Run

On Windows, create the shared environment once, then start the socket server
and UI in separate terminals:

```bat
cd v6-pipes
python quick_install.py
run_socket_server.bat
run_ui.bat
```

The UI is at http://localhost:9090 and connects to the socket server on port
9091. Pass options such as `--port 9092` to `run_socket_server.bat`.
The installer leaves an existing `env/` unchanged. If installation fails, it
prints the command to retry installing dependencies into that environment.

On other platforms, run `python quick_install.py`, then start the servers
with `env/bin/python app.py` and `env/bin/python ui/app.py`.

---

Extending from _ALL_ the versions found in graph-pipes-old, this is a cleaner version focusing on:

+ Python loop
+ json definition
    + node
    + pips
    + content
+ python node definition
    + nodes
    + connections
    + executable code
    + can be loaded by json
+ graph definition
+ websocket connections

The backend is a websocket server with a concurrent execution graph. Through the socket or a endpoint, 

+ create/destroy a graph
+ push events
+ receive events
    + live through sockets
    + queued through http


The functionality is as pure as it can be:

1. node emits event (through a pip)
2. node receives an event (through a pip)

The graph manages the event flow.

    > socket connect
    > {event:foo}

## stepping

The _stepping_ of the events occurs through the background loop. This can be managed through a command.
