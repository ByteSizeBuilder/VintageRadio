# Vintage Radio

A MicroPython-based MP3 player for the **RP2040-Zero** microcontroller that turns the Vintage Radio into a functional music player. Plays MP3 files from an SD card via a **DFPlayer Mini** module, controlled with a single button and featuring an authentic AM radio tuning effect on startup. If you are interested in building your own Vintage Radio, please head on over to Zion Brock's (the original designer) page: https://www.zionbrock.com/radio

## Features

- **Single-button control** with short press, double tap, triple tap, and long press actions
- **Shuffle playback** using Fisher-Yates randomization (all tracks play before any repeat)
- **Folder-based albums** for organizing music on the SD card
- **AM radio tuning effect** plays a static WAV through PWM with a volume fade-in for an authentic experience
- **Power sensing** detects external equipment power state and auto-pauses/resumes
- **Auto-play on boot** with configurable default folder and track

## Hardware

| Component | Connection | Purpose |
|-----------|-----------|---------|
| RP2040-Zero | - | Main microcontroller |
| DFPlayer Mini | UART0 (TX=GP0, RX=GP1) | MP3 playback from SD card |
| Push Button | GP2 (active low, internal pull-up) | Navigation input |
| Speaker/Amp | DFPlayer audio out | Audio output |
| PWM Audio | GP3 | AM radio tuning effect |
| Power Sense | GP14 (optional) | Equipment on/off detection |

### Wiring Diagram

```
RP2040-Zero          DFPlayer Mini
-----------          -------------
GP0 (TX)  ---------> RX
GP1 (RX)  <--------- TX
3.3V      ---------> VCC
GND       ---------> GND

GP2 ---- [Button] ---- GND
GP3 ---- [Speaker/Amp for tuning effect]
GP14 --- [Power sense signal] (optional)
```
**Note: If you are referencing an original schematic from Zion Brock, the DFPlayer Mini Busy line connecting to RP2040 (GP15) is no longer required. Additionally, please add a line from the DFPlayer Mini ----> 1K Resistor ----> RP2040 (GP1). These are the only changes required from the original schematic.**

## Controls

| Input | Action |
|-------|--------|
| Short press | Next track |
| Double tap | Previous track |
| Triple tap | Restart album (re-shuffles if shuffle is enabled) |
| Long press (1s) | Next album (folder) |

## SD Card Setup

Format the SD card as **FAT32** and organize MP3 files into numbered folders:

```
SD Card Root/
  01/
    001.mp3
    002.mp3
    003.mp3
  02/
    001.mp3
    002.mp3
  03/
    001.mp3
```

Folders must be named `01`-`99`. Tracks within each folder must be named `001`-`255`. The DFPlayer Mini requires this specific naming convention.

## Project Structure

```
RetroRadio/
  main.py               # Entry point - bootstrap and main loop
  config.py             # All configuration constants
  AMradioSound.wav      # AM radio tuning effect audio
  hardware/
    __init__.py
    dfplayer.py         # DFPlayer Mini UART driver
    button.py           # Debounced button with multi-tap detection
    pwm_audio.py        # PWM-based WAV playback for tuning effect
  core/
    __init__.py
    controller.py       # Main application orchestrator
    state.py            # Playback state and navigation logic
```

## Configuration

All settings are centralized in [config.py](config.py). Key options:

| Setting | Default | Description |
|---------|---------|-------------|
| `Audio.DEFAULT_VOLUME` | 25 | Startup volume (0-30) |
| `Playback.SHUFFLE_PLAY` | True | Shuffle tracks within each folder |
| `Playback.AUTO_PLAY_ON_BOOT` | True | Start playing automatically on power-up |
| `PowerSense.ENABLED` | True | Monitor GP14 for equipment power state |
| `TuningEffect.ENABLED` | True | Play AM static effect on startup/album change |
| `TuningEffect.FADE_IN_DURATION_MS` | 2400 | Duration of volume fade-in effect |
| `DEBUG` | True | Print debug messages to serial console |

## Loading Files with Thonny

[Thonny](https://thonny.org/) is used to flash MicroPython firmware and upload project files to the RP2040-Zero.

### 1. Install MicroPython Firmware

1. Download the latest **MicroPython UF2** for RP2040 from [micropython.org](https://micropython.org/download/RPI_PICO/)
2. Hold the **BOOT** button on the RP2040-Zero and plug it into USB
3. A drive named **RPI-RP2** will appear - drag the `.uf2` file onto it
4. The board will reboot with MicroPython installed

### 2. Connect Thonny to the Board

1. Open Thonny and go to **Tools > Options > Interpreter**
2. Select **MicroPython (Raspberry Pi Pico)** as the interpreter
3. Select the correct COM port (or leave as "Try to detect port automatically")
4. Click **OK** - you should see the MicroPython REPL in the Shell panel

### 3. Upload Project Files

1. In Thonny, go to **View > Files** to open the file browser
2. The top panel shows your local computer files - navigate to this project folder
3. The bottom panel shows the files on the RP2040-Zero

**Upload the files in this order:**

4. Right-click the `hardware` folder in the local panel and select **Upload to /**
5. Right-click the `core` folder in the local panel and select **Upload to /**
6. Right-click `config.py` and select **Upload to /**
7. Right-click `AMradioSound.wav` and select **Upload to /**
8. Right-click `main.py` and select **Upload to /**

After uploading, the RP2040-Zero file system should look like:

```
/
  main.py
  config.py
  AMradioSound.wav
  hardware/
    __init__.py
    dfplayer.py
    button.py
    pwm_audio.py
  core/
    __init__.py
    controller.py
    state.py
```

### 4. Run and Verify

1. Click the **Stop/Restart** button in Thonny to reset the board
2. The program will start automatically since it is saved as `main.py`
3. Watch the Shell panel for startup messages:
   ```
   ========================================
   Vintage Radio
   ========================================
   Initializing DFPlayer...
   Initializing Button on GPIO 2...
   Initializing RadioState...
   ```
4. To manually run the program, click the **Run** button or press **F5**

### Troubleshooting

- **No COM port detected**: Ensure the RP2040-Zero is plugged in and drivers are installed. Try a different USB cable (some are charge-only).
- **Import errors on boot**: Verify all folders (`hardware/`, `core/`) and their `__init__.py` files were uploaded.
- **DFPlayer not responding**: Check UART wiring (TX/RX are crossed - board TX goes to DFPlayer RX). Ensure the SD card is FAT32 formatted with correctly named files.
- **No sound**: Confirm the SD card has MP3 files in numbered folders (`01/001.mp3`). Check speaker connections to the DFPlayer.

## License

This project is provided as-is for personal and educational use.
