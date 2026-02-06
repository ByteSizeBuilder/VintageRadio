"""
Vintage Radio Configuration
Single source of truth for all constants and settings
"""

# Hardware Pins
class Pins:
    """GPIO Pin assignments for RP2040-Zero"""
    UART_TX = 0      # DFPlayer Mini RX pin
    UART_RX = 1      # DFPlayer Mini TX pin
    BUTTON = 2       # Navigation button GPIO
    POWER_SENSE = 14 # Power sense input (HIGH = equipment on)


# UART Settings
class UART:
    """UART configuration for DFPlayer Mini communication"""
    ID = 0             # UART0 on RP2040
    BAUDRATE = 9600    # DFPlayer Mini standard baudrate
    TIMEOUT_MS = 1000  # Command timeout in milliseconds


# Button Behavior
class Button:
    """Button timing and behavior settings"""
    DEBOUNCE_MS = 50        # Debounce duration (milliseconds)
    LONG_PRESS_MS = 1000    # Long press threshold (milliseconds)
    MULTI_TAP_MS = 400      # Max time between taps for multi-tap detection (milliseconds)


# Audio Settings
class Audio:
    """DFPlayer audio configuration"""
    DEFAULT_VOLUME = 25  # Starting volume (0-30)
    MAX_VOLUME = 30      # Maximum allowed volume
    MIN_VOLUME = 0       # Minimum volume


# Playback Settings
class Playback:
    """Playback behavior and limits"""
    MAX_FOLDERS = 99              # Maximum folder number on SD card
    MAX_TRACKS_PER_FOLDER = 255   # Maximum tracks per folder
    DEFAULT_FOLDER = 1            # Starting folder on boot
    DEFAULT_TRACK = 1             # Starting track on boot
    AUTO_PLAY_ON_BOOT = True      # Automatically play on power-up
    SHUFFLE_PLAY = True           # Shuffle tracks within folder (False = sequential)


# Power Sensing Settings
class PowerSense:
    """Power sense configuration for detecting equipment on/off state"""
    ENABLED = True               # Enable power sensing via GP14
    DFPLAYER_BOOT_MS = 1000      # Time to wait for DFPlayer after power on


# Tuning Effect Settings
class TuningEffect:
    """AM radio tuning effect configuration"""
    ENABLED = True                 # Enable tuning effect
    PLAY_ON_ALBUM_CHANGE = True    # False = startup only, True = startup + album changes/restarts
    AUDIO_PIN = 3                  # GPIO pin for PWM audio output
    WAV_FILE = "AMradioSound.wav"  # WAV file path (relative to project root)
    VOLUME = 1.0                   # WAV playback volume (0.0-1.0)
    PWM_CARRIER_FREQ = 125_000     # PWM carrier frequency in Hz
    FADE_IN_DURATION_MS = 2400     # DFPlayer volume fade-in duration
    WAV_FADE_OUT_MS = 800          # WAV fade-out at end of playback


# Debug Settings
DEBUG = True         # Global debug flag
LOG_LEVEL = 'INFO'   # Logging level: 'DEBUG', 'INFO', 'ERROR'


# DFPlayer Protocol Constants (internal use)
class DFPlayerProtocol:
    """DFPlayer Mini UART protocol constants"""
    START_BYTE = 0x7E
    END_BYTE = 0xEF
    VERSION = 0xFF
    LENGTH = 0x06
    FEEDBACK = 0x00  # No feedback required (set to 0x01 if needed)

    # Command bytes
    CMD_NEXT = 0x01
    CMD_PREV = 0x02
    CMD_PLAY_TRACK = 0x03
    CMD_VOLUME_UP = 0x04
    CMD_VOLUME_DOWN = 0x05
    CMD_SET_VOLUME = 0x06
    CMD_SET_EQ = 0x07
    CMD_PLAY_MODE = 0x08
    CMD_SET_SOURCE = 0x09
    CMD_STANDBY = 0x0A
    CMD_RESET = 0x0C
    CMD_PLAY = 0x0D
    CMD_PAUSE = 0x0E
    CMD_PLAY_FOLDER_TRACK = 0x0F  # Folder 1-99, track 1-255
    CMD_STOP = 0x16
    CMD_PLAY_FOLDER_LARGE = 0x12  # For tracks > 255 (different encoding)
