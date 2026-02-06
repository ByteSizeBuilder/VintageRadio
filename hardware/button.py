"""
Button Input Handler
Debounced button reading with short/long/double-tap/triple-tap press detection

State Machine:
  IDLE -> PRESSED (on button down after debounce)
  PRESSED -> LONG_PRESSED (if held > long_press_ms)
  PRESSED -> WAITING_MULTI (on button up after debounce, before long threshold)
  WAITING_MULTI -> PRESSED (on additional tap, increments tap count)
  WAITING_MULTI -> IDLE (on timeout, triggers 'short'/'double'/'triple' based on count)
  LONG_PRESSED -> RELEASED (on button up, already triggered 'long')
  RELEASED -> IDLE (immediate transition)
"""

from machine import Pin
import time


# State machine constants
STATE_IDLE = 0
STATE_PRESSED = 1
STATE_LONG_PRESSED = 2
STATE_RELEASED = 3
STATE_WAITING_MULTI = 4  # Waiting for additional taps (double/triple)


class Button:
    """
    Debounced button input handler with short/long/double-tap/triple-tap press detection.

    Uses polling-based state machine for reliable, predictable behavior.
    Button is assumed to be active-low (pulled high, reads 0 when pressed).

    Args:
        pin: GPIO pin number for button
        debounce_ms: Debounce time in milliseconds (default 50)
        long_press_ms: Long press threshold in milliseconds (default 1000)
        multi_tap_ms: Max time between taps for multi-tap (default 300)
        pull_up: Enable internal pull-up resistor (default True)
    """

    def __init__(self, pin, debounce_ms=50, long_press_ms=1000, multi_tap_ms=300, pull_up=True):
        """Initialize button with GPIO pin and timing parameters."""
        # Configure pin with optional internal pull-up
        if pull_up:
            self._pin = Pin(pin, Pin.IN, Pin.PULL_UP)
        else:
            self._pin = Pin(pin, Pin.IN)

        # Timing configuration
        self._debounce_ms = debounce_ms
        self._long_press_ms = long_press_ms
        self._multi_tap_ms = multi_tap_ms

        # State machine variables
        self._state = STATE_IDLE
        self._press_start = 0  # Timestamp when button was pressed
        self._last_change = 0  # Timestamp of last state change (for debounce)
        self._last_raw = 1     # Last raw pin reading (1 = not pressed)
        self._last_release_time = 0  # Timestamp of last tap release (for multi-tap)
        self._tap_count = 0    # Number of taps detected in current sequence

        # Output flags (cleared after reading)
        self._press_type = None  # 'short', 'long', 'double', 'triple', or None
        self._long_triggered = False  # Prevents retriggering long press

    def _read_pin(self):
        """
        Read button state (True if pressed, False if not).

        Button is active-low: pin reads 0 when pressed, 1 when released.
        """
        return self._pin.value() == 0

    def update(self):
        """
        Poll button state and update state machine.

        Call this method frequently in the main loop (every 10-20ms).
        After calling, use get_press_type() to check for events.
        """
        now = time.ticks_ms()
        raw_pressed = self._read_pin()

        # Debounce: ignore changes within debounce period
        raw_state = 0 if raw_pressed else 1
        if raw_state != self._last_raw:
            self._last_change = now
            self._last_raw = raw_state

        # Check if debounce period has passed
        debounce_elapsed = time.ticks_diff(now, self._last_change) >= self._debounce_ms

        # State machine transitions
        if self._state == STATE_IDLE:
            # Waiting for button press
            if raw_pressed and debounce_elapsed:
                self._state = STATE_PRESSED
                self._press_start = now
                self._long_triggered = False
                self._tap_count = 1  # First tap

        elif self._state == STATE_PRESSED:
            # Button is held down, waiting for release or long press threshold
            if not raw_pressed and debounce_elapsed:
                # Button released before long press threshold
                # Go to waiting state to detect potential multi-tap
                self._state = STATE_WAITING_MULTI
                self._last_release_time = now
            elif time.ticks_diff(now, self._press_start) >= self._long_press_ms:
                # Long press threshold reached
                if not self._long_triggered:
                    self._state = STATE_LONG_PRESSED
                    self._press_type = 'long'
                    self._long_triggered = True
                    self._tap_count = 0  # Reset tap count on long press

        elif self._state == STATE_WAITING_MULTI:
            # Waiting to see if user taps again for multi-tap
            if raw_pressed and debounce_elapsed:
                # Another tap detected - increment count and wait for release
                self._tap_count += 1
                self._state = STATE_PRESSED
                self._press_start = now
                self._long_triggered = True  # Prevent long press on subsequent taps
            elif time.ticks_diff(now, self._last_release_time) >= self._multi_tap_ms:
                # Timeout - determine press type based on tap count
                if self._tap_count >= 3:
                    self._press_type = 'triple'
                elif self._tap_count == 2:
                    self._press_type = 'double'
                else:
                    self._press_type = 'short'
                self._tap_count = 0
                self._state = STATE_IDLE

        elif self._state == STATE_LONG_PRESSED:
            # Button is still held after long press triggered
            if not raw_pressed and debounce_elapsed:
                # Button released
                self._state = STATE_RELEASED

        elif self._state == STATE_RELEASED:
            # Transition back to idle
            self._state = STATE_IDLE
            self._tap_count = 0

    def get_press_type(self):
        """
        Get the detected press type and clear it.

        Returns:
            'short' - Short press detected (single tap)
            'long' - Long press detected (held past threshold)
            'double' - Double tap detected (two quick taps)
            'triple' - Triple tap detected (three quick taps)
            None - No press event since last call

        Note: This clears the press type after reading.
        """
        press = self._press_type
        self._press_type = None
        return press

    def is_pressed(self):
        """
        Check if button is currently being held down.

        Returns:
            True if button is pressed, False otherwise
        """
        return self._state in (STATE_PRESSED, STATE_LONG_PRESSED)

    def is_long_pressed(self):
        """
        Check if button has been held past long press threshold.

        Returns:
            True if long press detected, False otherwise
        """
        return self._state == STATE_LONG_PRESSED

    def reset(self):
        """
        Reset button state machine to idle.

        Clears any pending press events and returns to initial state.
        """
        self._state = STATE_IDLE
        self._press_type = None
        self._long_triggered = False
        self._press_start = 0
        self._last_release_time = 0
        self._tap_count = 0
