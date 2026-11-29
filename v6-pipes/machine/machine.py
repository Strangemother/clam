"""
This is essentially the offload to the core logic of the pipes view.
The machine accepts sockets, holds graphs, and maintains pipes etc.

Generally it's the easy catch-all. Consider it a router or a super manager.
"""

import logging
import json 
import inspect

from websockets.exceptions import ConnectionClosed

from .tools.graph.graph import GraphJSONEncoder


class MachineBase:
    """Examples use an open server-side socket and an async function."""

    # These are intended for early configuration and tests.
    # later handled by the graph.
    echo_mode = True
    broadcast_mode = True
    handler_callback = "message_generic_callback"
    ALT_MODE_KEY = "/alt-mode"

    def __init__(self):
        """Create a machine with no connected sockets.

        Example: 
            machine = Machine()
        """
        self.sockets = set()
        self.graph_process = None

    def on_connect(self, socket, path):
        """Register a socket when it connects.

        Example: 
            machine.on_connect(socket, "/socket")
        """
        self.sockets.add(socket)
        # could add more handling here
        return True

    def on_disconnect(self, socket):
        """Remove a socket when it disconnects.

        Example: 
            machine.on_disconnect(socket)
        """
        self.sockets.discard(socket)
        return True

    async def on_message(self, socket, message):
        """Log a raw text or binary message and pass it to the callback.

        Example: 
            await machine.on_message(socket, "hello")
        """
        print("Message", message)
         
        func_name =  self.handler_callback
        if hasattr(socket, "_func_caller"):
            func_name = socket._func_caller

        await getattr(self, func_name)(socket, message)

    async def message_generic_callback(self, socket, message):
        """Echo to the sender and broadcast to others when enabled.

        Example: 
            await machine.message_generic_callback(socket, "hello")
        """
        print("Generic callback", message)
        if message.strip() == self.ALT_MODE_KEY:
            print("Twist key matched")
            socket._func_caller = 'message_alt_callback'
            
        if self.echo_mode:
            print("Echoing")
            # send back
            await socket.send(message)
        if self.broadcast_mode:
            await self.broadcast(message, socket)

    async def message_alt_callback(self, socket, message):
        """An alternative caller as a test."""
        print("Alt callback", message)

    async def broadcast(self, message, exclude_socket=None):

        """Send a message to connected sockets, optionally excluding one.

        Example: 
            await machine.broadcast("hello", exclude_socket=socket)
        """
        print("Broadcasting")
        for other in tuple(self.sockets):
            if (exclude_socket is not None) and other is exclude_socket:
                continue
            try:
                await other.send(message)
            except ConnectionClosed as error:
                s = f"Broadcast failed: {error}"
                logging.getLogger(__name__).warning(s)
        # Process machinery continues.
        return True

    async def broadcast_graph_messages(self, messages):
        """Serialize and broadcast messages emitted by graphs and nodes."""
        for message in messages:
            if isinstance(message, (str, bytes)):
                payload = message
            else:
                payload = json.dumps(message, cls=GraphJSONEncoder)
            await self.broadcast(payload)
    

class Machine(MachineBase):
    """An async machine callback actives a commander of 
    builtin tools.
    """
    tool_classes = None 

    def __init__(self, *tools):
        super().__init__()
        self.tool_classes = {}
        self.onboard_tools(*tools)
    
    def onboard_tools(self, *tools_set):
        for tools in tools_set:
            self.onboard_tools_pack(tools)

    def onboard_tools_pack(self, tools):
        if inspect.ismodule(tools):
            for name, obj in inspect.getmembers(tools):
                if inspect.isclass(obj):
                    # cheap test for a tool type.
                    if hasattr(obj, 'command_name'):
                        self.tool_classes[obj.command_name()] = obj
        else:
            for t in tools or []:
                self.tool_classes[t.command_name()] = t
        print('loaded tools', self.tool_classes.keys())

    async def message_generic_callback(self, socket, message):
        """Dispatch JSON command objects without requiring alt mode."""
        try:
            content = json.loads(message)
        except (json.JSONDecodeError, TypeError, UnicodeDecodeError):
            content = None

        if (
            isinstance(content, dict)
            and isinstance(content.get("command"), str)
            and isinstance(content.get("args", []), list)
        ):
            content.setdefault("args", [])
            return await self.digest_content(socket, content)

        await super().message_generic_callback(socket, message)

    async def message_alt_callback(self, socket, message:[str, bytes]):
        """The socket has sent an alt command.
        Digest the content and continue..."""
        print("Alt callback", message)
        content = self.message_to_json(message)

        await self.digest_content(socket, content)

    def message_to_json(self, message):
        # convert_message
        content = message.strip()
        if type(content) is bytes:
            content = content.decode()
        elif type(content) is str:
            content = content.strip() 
            
        if content[0] == '{':
            print("Looks like JSON")
            content = json.loads(content)
        elif content[0] == '/':
            print("converting command")
            content = {
                "command": content.split()[0][1:],
                "args": content.split()[1:]
            }
        else:
            content = {"raw": content}
        return content
    
    async def digest_content(self, socket, content:dict):
        """This is the first stage of content handling, 
        after the message is received and converted to something
        useful."""
        print("Digest", content)
        if "raw" in content:
            print("Raw content:", content["raw"])
            return await self.digest_command_raw(socket, content)

        if "command" in content:
            print("Command:", content["command"])
            return await self.digest_command(socket, content)
        
        print("Unknown", content)
        return False
    
    async def digest_command(self, socket, content):
        print("Digest command", content)
        command_name = content.get('command')
        print("Command name", command_name)
        # print(self.tool_classes)
        tool_class = self.tool_classes.get(command_name, None)
        safe_errors = (
            TypeError, 
            ValueError, 
            AttributeError, 
            KeyError, 
            IndexError,
            RuntimeError,
            OSError,
            ConnectionError,
            IOError,
            TimeoutError,
            KeyboardInterrupt
            )
        if not tool_class:
            print("No tool found")
            await socket.send("No tool found\n")
            return False
        args = content.get('args', [])
        kwargs = content.get('kwargs', {})
        tool = tool_class(self, socket, content)
        try:
            if not isinstance(kwargs, dict):
                raise TypeError("'kwargs' must be an object")
            await tool.run(*args, **kwargs)
        except safe_errors as e:
            print("Error", e)
            await socket.send(f"Error occurred:\n {e}")
        return True
    
    async def digest_command_raw(self, socket, content):
        """A raw message is content not JSON, just text.
        """
        print("Raw command", content)


