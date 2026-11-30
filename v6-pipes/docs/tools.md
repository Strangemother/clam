# Tools

A _Tool_ defines a command or action that can be used in `pipes`.

## Definition

Define a tool:

```py
# my_tools.py
class Hello(Tool):
    async def run(self, *args):
        await self.socket.send("hello back")
        # return "hello back"
```

Load tools into a Machine. You can load a module, or an array of tools.

```py
from machine import Machine

from machine import my_tools
# Module with tools
m = Machine(my_tools)
# Array of tools
m = Machine([Hello])
```

## Use

Run the tool through the machine. Through the socket, send an event.

```
> /alt-mode
> hello
< hello back
```