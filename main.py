"""
Vintage Radio - Main Application Entry Point
Bootstrap and startup for the radio system.

Controls:
  Short press: Next track in current folder
  Double tap:  Previous track in current folder
  Triple tap:  Restart album (new shuffle order if shuffling)
  Long press:  Next folder (album)
"""

import time
from hardware.dfplayer import DFPlayer
from hardware.button import Button
from core.state import RadioState
from core.controller import RadioController
from config import UART, Pins, Button as BtnConfig, Audio, Playback, DEBUG


def main():
    """Main entry point for Vintage Radio."""
    print("=" * 40)
    print("Vintage Radio")
    print("=" * 40)

    # Initialize DFPlayer
    print("\nInitializing DFPlayer...")
    player = DFPlayer(UART.ID, Pins.UART_TX, Pins.UART_RX, debug=DEBUG)
    time.sleep_ms(1000)  # Wait for DFPlayer to initialize

    # Initialize Button
    print("Initializing Button on GPIO %d..." % Pins.BUTTON)
    button = Button(Pins.BUTTON, BtnConfig.DEBOUNCE_MS, BtnConfig.LONG_PRESS_MS, BtnConfig.MULTI_TAP_MS)

    # Initialize state management
    print("Initializing RadioState...")
    state = RadioState(
        default_folder=Playback.DEFAULT_FOLDER,
        default_track=Playback.DEFAULT_TRACK
    )
    state.set_volume(Audio.DEFAULT_VOLUME)

    # Create controller with all components
    print("\nCreating RadioController...")
    controller = RadioController(player, button, state)

    # Initialize controller (sets volume, auto-plays if configured)
    print("Initializing controller...")
    controller.initialize()

    print("\n" + "=" * 40)
    print("Controls:")
    print("  Short press = Next track")
    print("  Double tap  = Previous track")
    print("  Triple tap  = Restart album")
    print("  Long press  = Next folder")
    print("=" * 40)
    print("\nPlaying folder %d, track %d" % (state.current_folder, state.current_track))
    print("Listening for button presses...\n")

    # Run main event loop
    controller.run()


# Entry point
if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped by user")
    except Exception as e:
        print("\nError: %s" % e)
        raise
