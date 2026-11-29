"""Send keyboard input over one websocket connection in alt mode."""

from websockets.sync.client import connect


def send(socket, message):
    print("Sending:", message)
    socket.send(message)
    try:
        print("Response:", socket.recv(timeout=1))
    except TimeoutError:
        print("No response received")


def main():
    with connect("ws://localhost:9091/socket") as socket:
        print("Connected")
        try:
            send(socket, "/alt-mode")
            while True:
                message = input("Message: ")
                if not message.strip():
                    print("Empty message; not sent")
                    continue
                send(socket, message)
        except (KeyboardInterrupt, EOFError):
            print("\nDisconnected")


if __name__ == "__main__":
    main()
