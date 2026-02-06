"""
PWM Audio Playback Module
Plays WAV files through PWM output for the AM radio tuning effect

Uses Timer interrupt for sample-accurate playback at the WAV's sample rate.
Pre-calculates a lookup table for efficient duty cycle conversion.
"""

from machine import Pin, PWM, Timer
import ustruct
import time


# PWM midpoint for 16-bit duty cycle (silence)
MID = 32768


def load_wav(path):
    """
    Load a WAV file and extract audio samples.

    Parses RIFF/WAVE format to extract raw 8-bit unsigned PCM samples
    and the sample rate.

    Args:
        path: Path to the WAV file

    Returns:
        Tuple of (data_bytes, sample_rate)

    Raises:
        ValueError: If file is not a valid RIFF/WAVE format
    """
    with open(path, "rb") as f:
        # Verify RIFF header
        if f.read(4) != b"RIFF":
            raise ValueError("Not a RIFF file")
        f.read(4)  # Skip file size
        if f.read(4) != b"WAVE":
            raise ValueError("Not a WAVE file")

        sample_rate = 8000  # Default fallback

        # Parse chunks until we find 'data'
        while True:
            chunk_id = f.read(4)
            if not chunk_id:
                raise ValueError("No data chunk found")

            chunk_len = ustruct.unpack("<I", f.read(4))[0]

            if chunk_id == b"fmt ":
                # Format chunk - extract sample rate
                fmt_data = f.read(chunk_len)
                sample_rate = ustruct.unpack("<I", fmt_data[4:8])[0]
            elif chunk_id == b"data":
                # Data chunk - read audio samples
                data = f.read(chunk_len)
                break
            else:
                # Skip unknown chunks
                f.seek(chunk_len, 1)

    return data, sample_rate


class PWMAudio:
    """
    PWM audio playback for WAV files.

    Plays 8-bit unsigned PCM WAV files through PWM output using a Timer
    interrupt for sample-accurate playback. Includes support for fade-out
    at the end of playback.

    Args:
        pin: GPIO pin number for PWM output
        wav_path: Path to WAV file
        volume: Playback volume 0.0-1.0 (default 1.0)
        carrier_freq: PWM carrier frequency in Hz (default 125000)
    """

    def __init__(self, pin, wav_path, volume=1.0, carrier_freq=125000):
        """Initialize PWM audio with WAV file."""
        # Load WAV data
        self._data, self._sample_rate = load_wav(wav_path)

        # Store configuration
        self._pin_num = pin
        self._carrier_freq = carrier_freq
        self._volume = max(0.0, min(1.0, volume))

        # Create lookup table for efficient duty cycle conversion
        self._lut = self._create_lut()

        # PWM and Timer (created on play, cleaned up after)
        self._pwm = None
        self._timer = None

        # Playback state (shared with ISR)
        self._state = {
            "idx": 0,
            "n": len(self._data),
            "done": False,
            "fade_out_samples": 0
        }

    def _create_lut(self):
        """
        Create lookup table for 8-bit sample to 16-bit duty cycle conversion.

        Converts unsigned 8-bit samples (0-255) to 16-bit PWM duty cycles,
        centered around MID (32768) and scaled by volume.

        Returns:
            List of 256 duty cycle values
        """
        lut = [0] * 256
        scale = int(256 * self._volume)

        for i in range(256):
            # Convert 8-bit unsigned (0-255) to signed deviation from center
            # i=128 is silence, scale around MID
            duty = MID + (i - 128) * scale
            # Clamp to valid 16-bit range
            duty = max(0, min(65535, duty))
            lut[i] = duty

        return lut

    def _timer_callback(self, timer):
        """
        Timer ISR for sample playback.

        Called at sample rate frequency. Outputs the next sample's duty cycle
        with optional fade-out near the end.
        """
        # Grab local reference to avoid race with stop() setting _pwm to None
        pwm = self._pwm
        if pwm is None:
            self._state["done"] = True
            return

        state = self._state
        idx = state["idx"]
        n = state["n"]

        # Check if playback complete
        if idx >= n:
            pwm.duty_u16(MID)  # Return to silence
            state["done"] = True
            return

        # Get base duty cycle from LUT
        raw_duty = self._lut[self._data[idx]]

        # Apply fade-out if in fade region
        fade_out = state["fade_out_samples"]
        if fade_out > 0 and idx >= n - fade_out:
            # Calculate fade multiplier (256 = full, 0 = silent)
            into_fade = idx - (n - fade_out)
            remaining = fade_out - into_fade
            if remaining < 0:
                remaining = 0
            scale_val = (remaining * 256) // fade_out
            # Apply fade to deviation from center
            duty = MID + ((raw_duty - MID) * scale_val) // 256
        else:
            duty = raw_duty

        pwm.duty_u16(duty)
        state["idx"] = idx + 1

    def play(self, fade_out_ms=0):
        """
        Start WAV playback.

        Non-blocking - returns immediately. Check is_playing property
        or call wait() to wait for completion.

        Args:
            fade_out_ms: Duration of fade-out at end (milliseconds)
        """
        # Reset playback state
        self._state["idx"] = 0
        self._state["done"] = False

        # Calculate fade-out samples
        if fade_out_ms > 0:
            fade_samples = int(self._sample_rate * fade_out_ms / 1000)
            if fade_samples > self._state["n"]:
                fade_samples = self._state["n"]
            self._state["fade_out_samples"] = fade_samples
        else:
            self._state["fade_out_samples"] = 0

        # Setup PWM
        pin = Pin(self._pin_num)
        self._pwm = PWM(pin)
        self._pwm.freq(self._carrier_freq)
        self._pwm.duty_u16(MID)  # Start at silence

        # Setup and start timer
        self._timer = Timer()
        self._timer.init(
            freq=self._sample_rate,
            mode=Timer.PERIODIC,
            callback=self._timer_callback
        )

    def stop(self):
        """Stop playback and clean up resources."""
        if self._timer:
            try:
                self._timer.deinit()
            except:
                pass
            self._timer = None

        if self._pwm:
            try:
                self._pwm.duty_u16(MID)  # Return to silence
            except:
                pass
            self._pwm = None

        self._state["done"] = True

    def wait(self):
        """Block until playback completes."""
        while not self._state["done"]:
            time.sleep_ms(10)

    @property
    def is_playing(self):
        """Check if playback is in progress."""
        return not self._state["done"]

    @property
    def sample_rate(self):
        """Get the WAV file's sample rate."""
        return self._sample_rate

    @property
    def duration_ms(self):
        """Get the WAV file's duration in milliseconds."""
        return int(len(self._data) * 1000 / self._sample_rate)

    def play_with_fade(self, dfplayer, folder, track, target_volume,
                       fade_duration_ms=2400, wav_fade_out_ms=800):
        """
        Play WAV while fading in DFPlayer volume.

        Starts DFPlayer playback at volume 0, plays the WAV file, and
        gradually fades in the DFPlayer volume over the specified duration.
        Blocks until the WAV playback completes.

        Args:
            dfplayer: DFPlayer instance
            folder: Folder number to play
            track: Track number to play
            target_volume: Target volume for DFPlayer (0-30)
            fade_duration_ms: Duration to fade in DFPlayer volume
            wav_fade_out_ms: Duration of WAV fade-out at end
        """
        # Start DFPlayer at volume 0
        dfplayer.set_volume(0)
        time.sleep_ms(50)

        # Start the actual track playback (silent initially)
        dfplayer.play_folder_track(folder, track)

        # Start WAV playback with fade-out
        self.play(fade_out_ms=wav_fade_out_ms)

        # Fade in DFPlayer volume over the fade duration
        fade_steps = 20
        fade_delay = fade_duration_ms // fade_steps
        if fade_delay < 40:
            fade_delay = 40

        for step in range(fade_steps + 1):
            volume = int((step / fade_steps) * target_volume)
            dfplayer.set_volume(volume)

            # Wait for fade delay, checking for WAV completion
            start = time.ticks_ms()
            while time.ticks_diff(time.ticks_ms(), start) < fade_delay:
                if self._state["done"]:
                    break
                time.sleep_ms(10)

            if self._state["done"]:
                break

        # Ensure we reach target volume
        dfplayer.set_volume(target_volume)

        # Wait for WAV to finish
        while not self._state["done"]:
            time.sleep_ms(10)

        # Clean up
        self.stop()
