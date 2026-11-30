# Getting Started

The pipes tool has two core parts, the socket machine and tools that define actions.

## Socket Server

Load the socket server: 

```bash
$ python app.py
# ws://localhost:9091/socket
```

## UI

The UI portion is optional and serves to interact with the machine visually.

```bash
$ python ui/app.py
# http://localhost:9090/
```

## Send a message

Send a websocket message to a loaded tool. e.g. the `ping` tool.

```json
{
  "command": "ping"
}
```