"""
DFPlayer Mini Hardware Abstraction Layer
UART communication driver for DFPlayer Mini MP3 module

Protocol: 10-byte UART frame
  [0] START_BYTE (0x7E)
  [1] VERSION (0xFF)
  [2] LENGTH (0x06)
  [3] COMMAND
  [4] FEEDBACK (0x00 = no, 0x01 = yes)
  [5] PARAM_HIGH
  [6] PARAM_LOW
  [7] CHECKSUM_HIGH
  [8] CHECKSUM_LOW
  [9] END_BYTE (0xEF)
"""

from machine import UART, Pin
import time

# Import protocol constants from config
try:
    from config import DFPlayerProtocol as Protocol
except ImportError:
    # Fallback defaults if config not available
    class Protocol:
        START_BYTE = 0x7E
        END_BYTE = 0xEF
        VERSION = 0xFF
        LENGTH = 0x06
        FEEDBACK = 0x00
        CMD_NEXT = 0x01
        CMD_PREV = 0x02
        CMD_PLAY_TRACK = 0x03
        CMD_SET_VOLUME = 0x06
        CMD_PLAY = 0x0D
        CMD_PAUSE = 0x0E
        CMD_STOP = 0x16
        CMD_PLAY_FOLDER_TRACK = 0x0F
        CMD_RESET = 0x0C

# Response code meanings
RESPONSE_CODES = {
    0x3A: "SD card inserted",
    0x3B: "SD card removed",
    0x3C: "USB finished playing all",
    0x3D: "SD card finished playing all",
    0x3F: "Initialization complete",
    0x40: "Error",
    0x41: "Command acknowledged",
    0x42: "Playback status",
    0x43: "Volume level",
    0x44: "Equalizer setting",
    0x47: "Total tracks on SD",
    0x48: "Total tracks on USB",
    0x4B: "Current track (SD)",
    0x4C: "Current track (USB)",
    0x4E: "Tracks in folder",
    0x4F: "Total folders",
}

# Error code meanings (when response is 0x40)
ERROR_CODES = {
    0x00: "No error",
    0x01: "Module busy",
    0x02: "Frame error (sleeping)",
    0x03: "Checksum error",
    0x04: "Track out of range",
    0x05: "Track not found",
    0x06: "Insertion error",
}

# Playback status meanings (when response is 0x42)
STATUS_CODES = {
    0x00: "Stopped",
    0x01: "Playing",
    0x02: "Paused",
}

# Device codes (for init complete 0x3F)
DEVICE_CODES = {
    0x01: "USB",
    0x02: "SD card",
    0x04: "PC",
    0x10: "Flash",
}


def decode_response(cmd, param):
    """Decode DFPlayer response into human-readable message."""
    param_low = param & 0xFF

    # Get base message
    msg = RESPONSE_CODES.get(cmd, "Unknown response (0x%02X)" % cmd)

    if cmd == 0x40:  # Error
        err_msg = ERROR_CODES.get(param_low, "Unknown error code %d" % param_low)
        return "ERROR: %s" % err_msg

    elif cmd == 0x41:  # ACK
        return "ACK: Command 0x%02X accepted" % param_low

    elif cmd == 0x42:  # Status
        status = STATUS_CODES.get(param_low, "Unknown status %d" % param_low)
        return "Status: %s" % status

    elif cmd == 0x43:  # Volume
        return "Volume: %d/30" % param_low

    elif cmd == 0x3F:  # Init complete
        devices = []
        for bit, name in DEVICE_CODES.items():
            if param_low & bit:
                devices.append(name)
        if devices:
            return "Init complete - Available: %s" % ", ".join(devices)
        return "Init complete - No storage detected"

    elif cmd == 0x4F:  # Folder count
        corrected = param_low - 1 if param_low > 1 else param_low
        return "Folders on card: %d (raw: %d)" % (corrected, param_low)

    elif cmd == 0x4E:  # Tracks in folder
        return "Tracks in folder: %d" % param

    elif cmd == 0x47:  # Total tracks SD
        return "Total tracks on SD: %d" % param

    elif cmd in (0x4B, 0x4C):  # Current track
        return "Current track: %d" % param

    elif cmd == 0x3D:  # Finished playing
        return "Finished playing track"

    else:
        return "%s (value: %d)" % (msg, param)


class DFPlayer:
    """
    Hardware abstraction layer for DFPlayer Mini MP3 module.

    Provides high-level methods for controlling playback while handling
    low-level UART protocol communication internally.

    Args:
        uart_id: UART peripheral ID (0 or 1 on RP2040)
        tx_pin: GPIO pin number for UART TX
        rx_pin: GPIO pin number for UART RX
        baudrate: UART baudrate (default 9600 for DFPlayer)
        debug: Enable debug output (default False)
    """

    def __init__(self, uart_id, tx_pin, rx_pin, baudrate=9600, debug=False):
        """Initialize UART connection to DFPlayer Mini."""
        self._uart = UART(
            uart_id,
            baudrate=baudrate,
            tx=Pin(tx_pin),
            rx=Pin(rx_pin)
        )
        self._debug = debug

        # Pre-allocate command buffer for memory efficiency
        self._cmd_buffer = bytearray(10)
        self._cmd_buffer[0] = Protocol.START_BYTE
        self._cmd_buffer[1] = Protocol.VERSION
        self._cmd_buffer[2] = Protocol.LENGTH
        self._cmd_buffer[9] = Protocol.END_BYTE

        # Allow DFPlayer to initialize after power-on
        time.sleep_ms(200)

    def _log(self, msg):
        """Print debug message if debug mode enabled."""
        if self._debug:
            print(msg)

    def _calculate_checksum(self, cmd, feedback, param_high, param_low):
        """
        Calculate 16-bit checksum for DFPlayer command.

        Checksum = 0 - (VERSION + LENGTH + CMD + FEEDBACK + PARAM_H + PARAM_L)
        """
        checksum = -(
            Protocol.VERSION +
            Protocol.LENGTH +
            cmd +
            feedback +
            param_high +
            param_low
        )
        checksum = checksum & 0xFFFF
        return (checksum >> 8, checksum & 0xFF)

    def _send_command(self, cmd, param_high=0, param_low=0, feedback=0):
        """
        Send a command to the DFPlayer Mini via UART.

        Args:
            cmd: Command byte from Protocol class
            param_high: High byte of parameter (default 0)
            param_low: Low byte of parameter (default 0)
            feedback: Request feedback (0=no, 1=yes)
        """
        self._cmd_buffer[3] = cmd
        self._cmd_buffer[4] = feedback
        self._cmd_buffer[5] = param_high
        self._cmd_buffer[6] = param_low

        chk_high, chk_low = self._calculate_checksum(cmd, feedback, param_high, param_low)
        self._cmd_buffer[7] = chk_high
        self._cmd_buffer[8] = chk_low

        # Clear any pending RX data
        while self._uart.any():
            self._uart.read(1)

        self._uart.write(self._cmd_buffer)
        self._log("TX: " + " ".join("%02X" % b for b in self._cmd_buffer))

        time.sleep_ms(50)

    def _parse_frame(self, data):
        """Parse a single 10-byte frame and return (cmd, param) or None."""
        if len(data) >= 10 and data[0] == Protocol.START_BYTE and data[9] == Protocol.END_BYTE:
            cmd = data[3]
            param = (data[5] << 8) | data[6]
            self._log("    -> %s" % decode_response(cmd, param))
            return (cmd, param)
        return None

    def _read_response(self, timeout_ms=1000):
        """
        Read and parse response(s) from DFPlayer.

        Returns the last non-ACK response, or ACK if that's all we got.
        Exits early once a non-ACK frame has been received so fast queries
        stay fast; the long timeout is only consumed when a reply is slow.
        """
        time.sleep_ms(50)

        deadline = time.ticks_add(time.ticks_ms(), timeout_ms)
        result = None

        while time.ticks_diff(deadline, time.ticks_ms()) > 0:
            if not self._uart.any():
                time.sleep_ms(10)
                continue

            response = self._uart.read()
            if response:
                self._log("RX: " + " ".join("%02X" % b for b in response))

                # Handle multiple frames in one read
                offset = 0
                while offset + 10 <= len(response):
                    frame = response[offset:offset+10]
                    parsed = self._parse_frame(frame)
                    if parsed:
                        cmd, _ = parsed
                        # Keep the last non-ACK response
                        if cmd != 0x41:
                            result = parsed
                        elif result is None:
                            result = parsed
                    offset += 10

                if result and result[0] != 0x41:
                    return result

        return result

    def _query(self, cmd, param_high=0, param_low=0):
        """Send a query command and return the response value."""
        # Drain: let any straggling frame from a prior exchange land in the
        # buffer so _send_command's flush can clear it. Without this, a late
        # response to query N can be misread as the response to query N+1.
        time.sleep_ms(50)

        self._send_command(cmd, param_high, param_low, feedback=1)
        response = self._read_response()
        if response and response[0] != 0x41:  # Not just an ACK
            return response[1]  # Return the parameter value
        return None

    # --- Playback Control ---

    def set_volume(self, volume):
        """Set playback volume (0-30)."""
        volume = max(0, min(30, volume))
        self._send_command(Protocol.CMD_SET_VOLUME, 0, volume)

    def play_track(self, track):
        """Play a track by global track number (1-3000)."""
        track = max(1, min(3000, track))
        param_high = (track >> 8) & 0xFF
        param_low = track & 0xFF
        self._send_command(Protocol.CMD_PLAY_TRACK, param_high, param_low)

    def play_folder_track(self, folder, track):
        """Play specific track from folder (folder: 1-99, track: 1-255)."""
        folder = max(1, min(99, folder))
        track = max(1, min(255, track))
        self._send_command(Protocol.CMD_PLAY_FOLDER_TRACK, folder, track)

    def next_track(self):
        """Play next track in current playback sequence."""
        self._send_command(Protocol.CMD_NEXT)

    def previous_track(self):
        """Play previous track in current playback sequence."""
        self._send_command(Protocol.CMD_PREV)

    def pause(self):
        """Pause current playback."""
        self._send_command(Protocol.CMD_PAUSE)

    def resume(self):
        """Resume playback from paused state."""
        self._send_command(Protocol.CMD_PLAY)

    def stop(self):
        """Stop current playback."""
        self._send_command(Protocol.CMD_STOP)

    def reset(self):
        """Reset the DFPlayer module."""
        self._send_command(Protocol.CMD_RESET, feedback=0)
        time.sleep_ms(1500)  # DFPlayer needs time to reset

    # --- Query Methods ---

    def query_status(self):
        """
        Query current playback status.

        Returns: 0=Stopped, 1=Playing, 2=Paused, or None on error
        """
        return self._query(0x42)

    def query_volume(self):
        """
        Query current volume level.

        Returns: Volume level 0-30, or None on error
        """
        return self._query(0x43)

    def query_folder_count(self):
        """
        Query number of folders on SD card.

        Note: DFPlayer often over-counts by 1 (includes root or system folder),
        so this method automatically subtracts 1 from the raw result.

        Returns: Number of folders, or None on error
        """
        count = self._query(0x4F)
        if count and count > 1:
            return count - 1  # Correct for DFPlayer quirk
        return count

    def query_track_count(self, folder):
        """
        Query number of tracks in a folder.

        Args:
            folder: Folder number (1-99)

        Returns: Number of tracks in folder, or None on error
        """
        return self._query(0x4E, 0, folder)

    def query_current_track(self):
        """
        Query currently playing track number.

        Returns: Current track number, or None on error
        """
        return self._query(0x4B)

    def query_total_tracks(self):
        """
        Query total number of tracks on SD card.

        Returns: Total track count, or None on error
        """
        return self._query(0x47)

    # --- Notification Handling ---

    def check_for_track_finish(self):
        """
        Check if DFPlayer sent a track-finished notification.

        Non-blocking check of UART for 0x3D response (SD track finished).
        Call this periodically in main loop to detect track completion.

        Returns:
            Track number that finished, or None if no notification
        """
        if not self._uart.any():
            return None

        response = self._uart.read()
        if not response:
            return None

        self._log("RX (async): " + " ".join("%02X" % b for b in response))

        # Parse frames looking for track finish notification
        offset = 0
        while offset + 10 <= len(response):
            frame = response[offset:offset+10]
            if (frame[0] == Protocol.START_BYTE and
                frame[9] == Protocol.END_BYTE):
                cmd = frame[3]
                param = (frame[5] << 8) | frame[6]
                self._log("    -> %s" % decode_response(cmd, param))

                # 0x3D = SD card track finished
                if cmd == 0x3D:
                    return param  # Return the track number that finished

            offset += 10

        return None
