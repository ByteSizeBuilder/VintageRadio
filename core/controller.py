"""
Vintage Radio Controller
Main application orchestrator that coordinates hardware and state

This controller follows dependency injection pattern - all components
are passed in via constructor, making the system testable and modular.
"""

import time
from machine import Pin
import config

# Conditional import for tuning effect
if config.TuningEffect.ENABLED:
    from hardware.pwm_audio import PWMAudio


class RadioController:
    """
    Main application controller that orchestrates all components.

    Coordinates:
    - DFPlayer: Audio playback hardware
    - Button: User input handling
    - RadioState: Playback state management

    Usage:
        controller = RadioController(dfplayer, button, state)
        controller.initialize()
        controller.run()  # Main event loop (blocking)
    """

    def __init__(self, dfplayer, button, state):
        """
        Initialize controller with injected dependencies.

        Args:
            dfplayer: DFPlayer instance for audio control
            button: Button instance for user input
            state: RadioState instance for state management
        """
        self._dfplayer = dfplayer
        self._button = button
        self._state = state

        # Controller state
        self._running = False
        self._initialized = False

        # Power sensing setup
        self._power_sense = None
        self._power_on = True  # Assume power is on initially
        if config.PowerSense.ENABLED:
            self._power_sense = Pin(config.Pins.POWER_SENSE, Pin.IN, Pin.PULL_DOWN)
            self._power_on = False  # Will be set when we detect power

        # Initialize tuning effect if enabled
        self._tuning_audio = None
        if config.TuningEffect.ENABLED:
            try:
                self._tuning_audio = PWMAudio(
                    pin=config.TuningEffect.AUDIO_PIN,
                    wav_path=config.TuningEffect.WAV_FILE,
                    volume=config.TuningEffect.VOLUME,
                    carrier_freq=config.TuningEffect.PWM_CARRIER_FREQ
                )
                if config.DEBUG:
                    print("Tuning effect loaded: %dms at %dHz" % (
                        self._tuning_audio.duration_ms,
                        self._tuning_audio.sample_rate))
            except Exception as e:
                if config.DEBUG:
                    print("Failed to load tuning effect: %s" % e)
                self._tuning_audio = None

    def _wait_for_power_on(self):
        """
        Wait for power sense pin to go HIGH.

        Blocks until GP14 goes high, indicating the rest of the
        equipment is powered on.
        """
        if self._power_sense is None:
            self._power_on = True
            return

        if config.DEBUG:
            print("Waiting for power sense (GP%d HIGH)..." % config.Pins.POWER_SENSE)

        last_hint = time.ticks_ms()
        while self._power_sense.value() == 0:
            if time.ticks_diff(time.ticks_ms(), last_hint) > 1500:
                if config.DEBUG:
                    print("...still waiting for power")
                last_hint = time.ticks_ms()
            time.sleep_ms(20)

        if config.DEBUG:
            print("Power detected!")

        self._power_on = True

        # Give DFPlayer time to boot after power on
        if config.DEBUG:
            print("Waiting %dms for DFPlayer boot..." % config.PowerSense.DFPLAYER_BOOT_MS)
        time.sleep_ms(config.PowerSense.DFPLAYER_BOOT_MS)

    def _handle_power_off(self):
        """
        Handle power off event (GP14 went LOW).

        Stops playback and enters idle state until power returns.
        """
        if config.DEBUG:
            print("Power OFF detected - stopping playback")

        self._dfplayer.stop()
        self._state.set_playing(False)
        self._power_on = False

    def _handle_power_on(self):
        """
        Handle power on event (GP14 went HIGH).

        Waits for DFPlayer to boot, then resumes playback with tuning effect.
        """
        if config.DEBUG:
            print("Power ON detected")

        self._power_on = True

        # Wait for DFPlayer to boot
        if config.DEBUG:
            print("Waiting %dms for DFPlayer boot..." % config.PowerSense.DFPLAYER_BOOT_MS)
        time.sleep_ms(config.PowerSense.DFPLAYER_BOOT_MS)

        # Reset DFPlayer and set volume
        self._dfplayer.reset()
        self._dfplayer.set_volume(self._state.volume)
        time.sleep_ms(100)

        # Restart album: track 1 if sequential, new shuffle order if shuffle
        self._state.restart_album()

        # Start playback with tuning effect (like a fresh start)
        if self._tuning_audio:
            self._play_tuning_effect()
        else:
            self.play_current_track()

    def initialize(self):
        """
        Initialize the radio system.

        - Waits for power sense if enabled
        - Queries SD card for folder and track counts
        - Sets initial volume on DFPlayer
        - Optionally starts playback if AUTO_PLAY_ON_BOOT is enabled
        """
        # Wait for power if power sensing is enabled
        if self._power_sense is not None:
            self._wait_for_power_on()

        # Query SD card for folder/track info
        self._query_sd_card_info()

        # Initialize shuffle if enabled (sets first track from shuffle order)
        self._initialize_shuffle_for_current_folder()

        # Apply volume from state to hardware
        self._dfplayer.set_volume(self._state.volume)

        # Small delay to ensure volume command is processed
        time.sleep_ms(100)

        # Auto-play on boot if configured
        if config.Playback.AUTO_PLAY_ON_BOOT:
            if self._tuning_audio:
                # Play with tuning effect on startup
                self._play_tuning_effect()
            else:
                self.play_current_track()

        self._initialized = True

    def _query_sd_card_info(self):
        """
        Query SD card for folder and per-folder track counts.

        Pre-populates track counts for every folder while audio is silent.
        Queries during playback can exceed the UART response window and
        silently fall back to MAX_TRACKS, causing shuffle to pick invalid
        tracks. Doing it once at boot avoids that entirely.
        """
        if config.DEBUG:
            print("Querying SD card...")
        folder_count = self._dfplayer.query_folder_count()
        if folder_count:
            self._state.set_max_folders(folder_count)
            if config.DEBUG:
                print("Found %d folders" % folder_count)
        else:
            folder_count = config.Playback.MAX_FOLDERS
            if config.DEBUG:
                print("Could not query folders, scanning up to %d" % folder_count)

        for folder in range(1, folder_count + 1):
            track_count = self._dfplayer.query_track_count(folder)
            if track_count:
                self._state.set_folder_track_count(folder, track_count)
                if config.DEBUG:
                    print("Folder %d has %d tracks" % (folder, track_count))
            elif config.DEBUG:
                print("Folder %d query failed, will use fallback" % folder)

    def _initialize_shuffle_for_current_folder(self):
        """
        Initialize shuffle for the current folder if shuffle is enabled.
        Shuffle order is printed by state when generated.
        """
        shuffle_order, first_track = self._state.initialize_shuffle_for_folder()

        if config.DEBUG:
            if shuffle_order:
                print("[SHUFFLE] Starting with track %d" % first_track)
            else:
                print("[SEQUENTIAL] Folder %d starting with track %d" % (
                    self._state.current_folder, first_track))

    def play_current_track(self):
        """
        Play the current track based on state.

        Reads current folder and track from state and sends
        the appropriate command to DFPlayer.
        """
        folder = self._state.current_folder
        track = self._state.current_track

        self._dfplayer.play_folder_track(folder, track)
        self._state.set_playing(True)

    def _play_tuning_effect(self):
        """
        Play the AM radio tuning effect with DFPlayer fade-in.

        Plays the WAV file through PWM while simultaneously starting
        the DFPlayer at volume 0 and fading up to target volume.
        Creates an authentic "tuning in" radio experience.
        """
        if self._tuning_audio is None:
            # Tuning effect not available, just play normally
            self.play_current_track()
            return

        folder = self._state.current_folder
        track = self._state.current_track
        target_volume = self._state.volume

        if config.DEBUG:
            print("Playing tuning effect -> folder %d, track %d" % (folder, track))

        self._tuning_audio.play_with_fade(
            dfplayer=self._dfplayer,
            folder=folder,
            track=track,
            target_volume=target_volume,
            fade_duration_ms=config.TuningEffect.FADE_IN_DURATION_MS,
            wav_fade_out_ms=config.TuningEffect.WAV_FADE_OUT_MS
        )

        self._state.set_playing(True)

    def handle_button_press(self, press_type):
        """
        Handle button press events.

        Args:
            press_type: 'short', 'long', 'double', or 'triple'

        Short press: Advance to next track in current folder
        Long press: Advance to next album/folder
        Double tap: Go to previous track in current folder
        Triple tap: Restart current album (new shuffle order if shuffling)
        """
        if press_type == 'short':
            # Short press -> next track
            self._state.next_track()
            self.play_current_track()
            if config.DEBUG:
                mode = "shuffle" if self._state.shuffle_enabled else "sequential"
                print("[SHORT] Playing folder %d, track %d (%s)" % (
                    self._state.current_folder, self._state.current_track, mode))

        elif press_type == 'long':
            # Long press -> next album. Track counts are pre-populated at boot,
            # so no runtime query is needed here (and querying under audio load
            # is unreliable — the response can arrive past our timeout).
            self._state.next_album()
            folder = self._state.current_folder

            self._initialize_shuffle_for_current_folder()

            if self._tuning_audio and config.TuningEffect.PLAY_ON_ALBUM_CHANGE:
                self._play_tuning_effect()
            else:
                self.play_current_track()

            if config.DEBUG:
                print("[LONG] Playing folder %d, track %d" % (
                    folder, self._state.current_track))

        elif press_type == 'double':
            # Double tap -> previous track
            self._state.previous_track()
            self.play_current_track()
            if config.DEBUG:
                print("[DOUBLE] Playing folder %d, track %d" % (
                    self._state.current_folder, self._state.current_track))

        elif press_type == 'triple':
            # Triple tap -> restart album
            self._state.restart_album()

            # Play with tuning effect if configured for album changes
            if self._tuning_audio and config.TuningEffect.PLAY_ON_ALBUM_CHANGE:
                self._play_tuning_effect()
            else:
                self.play_current_track()

            if config.DEBUG:
                mode = "shuffle" if self._state.shuffle_enabled else "sequential"
                print("[TRIPLE] Restarting album, folder %d, track %d (%s)" % (
                    self._state.current_folder, self._state.current_track, mode))

    def _handle_track_complete(self, finished_track):
        """
        Handle track completion event for auto-advance.

        Advances to next track, looping back to track 1 at end of folder.

        Args:
            finished_track: Track number that just finished
        """
        self._state.next_track()
        if config.DEBUG:
            mode = "shuffle" if self._state.shuffle_enabled else "sequential"
            print("[AUTO] Track %d finished -> playing track %d (%s)" % (
                finished_track, self._state.current_track, mode))
        self.play_current_track()

    def run(self):
        """
        Main event loop.

        Polls button for input, checks for track completion, monitors power
        state, and handles events.
        This is a blocking call that runs until stop() is called.
        """
        self._running = True

        while self._running:
            # Check power sense state if enabled
            if self._power_sense is not None:
                power_now = self._power_sense.value() == 1

                if power_now != self._power_on:
                    # Power state changed
                    if power_now:
                        self._handle_power_on()
                    else:
                        self._handle_power_off()

                # Skip button/playback processing if power is off
                if not self._power_on:
                    time.sleep_ms(20)
                    continue

            # Poll button state
            self._button.update()

            # Check for button events
            press_type = self._button.get_press_type()
            if press_type:
                self.handle_button_press(press_type)

            # Check for track completion (auto-advance)
            if self._state.is_playing:
                finished_track = self._dfplayer.check_for_track_finish()
                if finished_track is not None:
                    self._handle_track_complete(finished_track)

            # Small delay for responsive polling without busy-waiting
            time.sleep_ms(10)

    def stop(self):
        """
        Stop the main event loop.

        Sets running flag to False, causing run() to exit
        on next iteration.
        """
        self._running = False

    def shutdown(self):
        """
        Clean shutdown of the radio system.

        Stops playback and the event loop.
        """
        self.stop()
        self._dfplayer.stop()
        self._state.set_playing(False)

    # ----- Convenience Methods -----

    def pause(self):
        """Pause current playback."""
        self._dfplayer.pause()
        self._state.set_playing(False)

    def resume(self):
        """Resume playback from paused state."""
        self._dfplayer.resume()
        self._state.set_playing(True)

    def set_volume(self, volume):
        """
        Set playback volume.

        Args:
            volume: Volume level (0-30)
        """
        self._state.set_volume(volume)
        self._dfplayer.set_volume(self._state.volume)

    def next_track(self):
        """Advance to next track and play."""
        self._state.next_track()
        self.play_current_track()

    def previous_track(self):
        """Go to previous track and play."""
        self._state.previous_track()
        self.play_current_track()

    def next_album(self):
        """Advance to next album/folder and play first track."""
        self._state.next_album()
        self._initialize_shuffle_for_current_folder()
        self.play_current_track()

    def previous_album(self):
        """Go to previous album/folder and play first track."""
        self._state.previous_album()
        self._initialize_shuffle_for_current_folder()
        self.play_current_track()

    def restart_album(self):
        """Restart current album from beginning (new shuffle order if shuffling)."""
        self._state.restart_album()
        self.play_current_track()

    # ----- Properties -----

    @property
    def is_running(self):
        """Check if main event loop is running."""
        return self._running

    @property
    def is_initialized(self):
        """Check if controller has been initialized."""
        return self._initialized

    @property
    def state(self):
        """Get the current state object."""
        return self._state
