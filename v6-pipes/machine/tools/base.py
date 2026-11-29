
class Tool:
    """Something to load and run.
    Run as a command:
        /example foo
    or JSON:
        {"command": "example", "args": ["foo"]}
    """
    command = None
    
    def __init__(self, machine, socket=None, content=None):
        self.machine = machine
        self.socket = socket
        self.content = content
        print("Tool init", self.name)

    @property
    def name(self):
        return self.get_name()

    @classmethod
    def command_name(cls):
        return cls.command or cls.__name__.lower()

    def get_name(self):
        return self.__class__.__name__.lower()
    
    async def run(self, *args):
        print(f"Running tool {self.name} with", args)
        # return "done"

