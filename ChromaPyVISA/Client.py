
import socket
import json

HOST = "127.0.0.1"
PORT = 5000

client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

try:
    client.connect((HOST, PORT))
    print(f"Connected to Ethernet server at {HOST}:{PORT}!")

    # Read server responses.
    file = client.makefile("r", encoding="utf-8")

    while True:
        print("\n1. Get generator status")
        print("2. Stop generator")
        print("3. Start generator")
        print("4. Exit")

        choice = input("Select: ")

        if choice == "1":
            command = {"command": "get_status"}
        elif choice == "2":
            command = {"command": "stop"}
        elif choice == "3":
            command = {"command": "start"}
        elif choice == "4":
            break
        else:
            print("Invalid selection")
            continue

        message = json.dumps(command) + "\n"
        client.sendall(message.encode("utf-8"))

        response = file.readline()

        if not response:
            print("Server disconnected")
            break

        print("Server response:")
        print(json.dumps(json.loads(response), indent=4))

except OSError as error:
    print(f"Connection failed: {error}")

finally:
    client.close()
    print("Client disconnected")
