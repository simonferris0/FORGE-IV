
import time
import struct
import pyvisa

# ------------------------------------------------------------
# Configuration
# ------------------------------------------------------------

PORT = "ASRL6::INSTR"  # COM6
BAUD_RATE = 115200

# ASEK command identifiers
CMD_START_CONTINUOUS = 0x8002
CMD_STOP_CONTINUOUS = 0x8003
CMD_CONTINUOUS_REPLY = 0x8004

command_id = 1


# ------------------------------------------------------------
# ASEK packet encoding
# ------------------------------------------------------------

def encode_packet(command_id, command_payload):
    """
    Wrap an ASEK command in its outer packet.

    command_payload is bytes, including the command identifier.
    All lengths and identifiers are little-endian.
    """
    command_packet = struct.pack(
        "<H", len(command_payload) + 2
    ) + command_payload

    payload = struct.pack("<H", command_id) + command_packet

    return struct.pack("<H", len(payload) + 2) + payload


def send_command(instrument, command_payload):
    global command_id

    packet = encode_packet(command_id, command_payload)
    command_id = (command_id + 1) & 0xFFFF

    # Allegro sends hexadecimal ASCII followed by newline.
    hex_packet = packet.hex().upper()

    print(f"TX: {hex_packet}")

    instrument.write(hex_packet)

    response = instrument.read().strip()

    print(f"RX: {response}")

    return response


# ------------------------------------------------------------
# Handshake
# ------------------------------------------------------------


def connect(instrument):
    print("Performing ASEK handshake...")

    version_packet = "0800000004000000"

    # First version request
    print("TX: Initial version request")
    instrument.write(version_packet)

    time.sleep(0.3)

    # Discard any response to the first request.
    # Do not use instrument.clear(); it may not be supported.
    old_timeout = instrument.timeout
    instrument.timeout = 50

    try:
        while True:
            try:
                discarded = instrument.read()
                print("Discarded:", discarded)
            except pyvisa.errors.VisaIOError as exc:
                if exc.error_code == pyvisa.constants.StatusCode.error_timeout:
                    break
                raise
    finally:
        instrument.timeout = old_timeout

    # Second version request
    print("TX: Second version request")
    instrument.write(version_packet)

    time.sleep(0.1)

    response = instrument.read().strip()

    print("Handshake response:", response)

    if not response.upper().startswith("100000000C0000000000"):
        raise RuntimeError(
            f"ASEK handshake failed. Received: {response}"
        )

    print("ASEK connection established!")



# ------------------------------------------------------------
# Measurement packet decoding
# ------------------------------------------------------------

def decode_response(hex_response):
    """
    Decode an ASEK response packet.

    Returns a list of 32-bit measurement values for command 0x8004.
    """
    try:
        data = bytes.fromhex(hex_response)
    except ValueError:
        print("Invalid hexadecimal response.")
        return []

    if len(data) < 12:
        return []

    offset = 0

    packet_length = struct.unpack_from("<H", data, offset)[0]
    offset += 2

    response_command_id = struct.unpack_from("<H", data, offset)[0]
    offset += 2

    values = []

    while offset + 8 <= len(data):
        command_length = struct.unpack_from("<H", data, offset)[0]
        offset += 2

        command = struct.unpack_from("<H", data, offset)[0]
        offset += 2

        error = struct.unpack_from("<H", data, offset)[0]
        offset += 2

        if command == CMD_CONTINUOUS_REPLY:
            count = struct.unpack_from("<H", data, offset)[0]
            offset += 2

            if error != 0:
                print(f"Continuous-read error: {error}")
                return []

            if offset + count * 4 > len(data):
                print("Incomplete measurement packet.")
                return []

            for _ in range(count):
                value = struct.unpack_from("<I", data, offset)[0]
                offset += 4
                values.append(value)

        else:
            # Skip unrecognized reply payload.
            command_end = 4 + command_length
            next_offset = command_end

            if next_offset <= offset:
                break

            offset = next_offset

    return values


# ------------------------------------------------------------
# Continuous read
# ------------------------------------------------------------

def start_continuous_read(instrument):
    print("\nStarting continuous read...")

    # Command 0x8002, no additional configuration.
    payload = struct.pack("<H", CMD_START_CONTINUOUS)

    send_command(instrument, payload)


def stop_continuous_read(instrument):
    print("\nStopping continuous read...")

    payload = struct.pack("<H", CMD_STOP_CONTINUOUS)

    send_command(instrument, payload)


def read_measurements(instrument):
    print("\nListening for measurement packets.")
    print("Press CTRL+C to stop.\n")

    while True:
        try:
            # The Allegro application polls the serial port
            # without transmitting another command.
            response = instrument.read().strip()

            if not response:
                continue

            print(f"RAW: {response}")

            values = decode_response(response)

            if values:
                print("Measurement values:", values)
                print("-" * 50)

        except pyvisa.errors.VisaIOError as exc:
            # A timeout is normal when no packet is available.
            if exc.error_code == pyvisa.constants.StatusCode.error_timeout:
                continue

            raise


# ------------------------------------------------------------
# Main
# ------------------------------------------------------------

def main():
    rm = pyvisa.ResourceManager("@py")

    instrument = None

    try:
        print("Available VISA resources:", rm.list_resources())

        instrument = rm.open_resource(PORT)

        instrument.baud_rate = BAUD_RATE
        instrument.data_bits = 8
        instrument.parity = pyvisa.constants.Parity.none
        instrument.stop_bits = pyvisa.constants.StopBits.one

        instrument.read_termination = "\n"
        instrument.write_termination = "\n"

        # Short timeout allows us to keep polling for data.
        instrument.timeout = 250

        connect(instrument)

        start_continuous_read(instrument)

        read_measurements(instrument)

    except KeyboardInterrupt:
        print("\nStopping reader...")

        if instrument is not None:
            try:
                stop_continuous_read(instrument)
            except Exception as exc:
                print("Could not send stop command:", exc)

    except Exception as exc:
        print("ERROR:", exc)

    finally:
        if instrument is not None:
            instrument.close()

        rm.close()

        print("Connection closed.")
        

def query_programmer(instrument):
    print("\n--- Programmer discovery ---")

    # Setup programmer
    print("\nSetting up programmer...")
    response = send_command(
        instrument,
        struct.pack("<H", 0x1001)
    )

    # Get programmer information
    print("\nGetting programmer information...")
    response = send_command(
        instrument,
        struct.pack("<H", 0x1002)
    )

    print("Programmer info raw response:", response)

    # Get supported device names
    print("\nGetting supported programmer devices...")
    response = send_command(
        instrument,
        struct.pack("<H", 0x1003)
    )

    print("Supported devices raw response:", response)


if __name__ == "__main__":
    main()
