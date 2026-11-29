"""
Machine builtin tools for demos and builtins

"""
from .base import Tool

class Ping(Tool):
    """Ping tool."""

    async def run(self, *args):
        print('Ping tool', args)
        await self.socket.send("pong")
        # return "pong"


class Announce(Tool):
    """Announce tool."""
    async def run(self, *args):
        print('Announce tool', args)
        await self.machine.broadcast(' '.join(args))


class Example(Tool):
    """An example tool."""
    pass 


class QuestionMark(Tool):
    @classmethod
    def command_name(cls):
        return "?"

    async def run(self, *args):
        l = ', '.join(tuple(self.machine.tool_classes.keys()))
        # print('loaded tools', self.tool_classes.keys())
        await self.socket.send(l)