"""
Vintage Radio State Management
Maintains playback state and navigation logic
Pure state logic with no hardware dependencies
"""

import config

try:
    import urandom as random_module
except ImportError:
    import random as random_module


class RadioState:
    """
    Manages playback state including current folder, track, and playback status.
    Handles navigation logic with proper wrapping at boundaries.

    Usage:
        state = RadioState()
        state.next_track()  # Advance to next track
        state.next_album()  # Advance to next folder
        print(f"Now at folder {state.current_folder}, track {state.current_track}")
    """

    def __init__(self, default_folder=None, default_track=None,
                 max_folders=None, max_tracks_per_folder=None,
                 folder_track_counts=None):
        """
        Initialize radio state with default or custom values.

        Args:
            default_folder: Starting folder (1-99), defaults to config value
            default_track: Starting track (1-255), defaults to config value
            max_folders: Maximum folder number, defaults to config value
            max_tracks_per_folder: Maximum tracks per folder, defaults to config value
            folder_track_counts: Optional dict mapping folder -> track count
                                 If None, uses max_tracks_per_folder for all folders
        """
        # Use config defaults if not specified
        self._current_folder = default_folder or config.Playback.DEFAULT_FOLDER
        self._current_track = default_track or config.Playback.DEFAULT_TRACK
        self._max_folders = max_folders or config.Playback.MAX_FOLDERS
        self._max_tracks = max_tracks_per_folder or config.Playback.MAX_TRACKS_PER_FOLDER

        # Optional per-folder track counts (for smarter wrapping)
        self._folder_track_counts = folder_track_counts or {}

        # Playback state
        self._is_playing = False
        self._volume = config.Audio.DEFAULT_VOLUME

        # Shuffle state
        self._shuffle_enabled = config.Playback.SHUFFLE_PLAY
        self._shuffle_order = []      # List of track numbers in shuffle order
        self._shuffle_index = -1      # Current position in shuffle order

    # ----- Properties (Getters) -----

    @property
    def current_folder(self):
        """Get current folder number (1-99)"""
        return self._current_folder

    @property
    def current_track(self):
        """Get current track number (1-255)"""
        return self._current_track

    @property
    def is_playing(self):
        """Get current playback status"""
        return self._is_playing

    @property
    def volume(self):
        """Get current volume level (0-30)"""
        return self._volume

    @property
    def shuffle_enabled(self):
        """Get shuffle play status"""
        return self._shuffle_enabled

    # ----- State Setters -----

    def set_playing(self, playing):
        """
        Update playback status.

        Args:
            playing: True if currently playing, False otherwise
        """
        self._is_playing = bool(playing)

    def set_volume(self, volume):
        """
        Set volume level with clamping.

        Args:
            volume: Desired volume (0-30)
        """
        self._volume = max(config.Audio.MIN_VOLUME,
                          min(config.Audio.MAX_VOLUME, volume))

    def set_folder_track(self, folder, track):
        """
        Directly set folder and track position.

        Args:
            folder: Folder number (1-99)
            track: Track number (1-255)
        """
        self._current_folder = max(1, min(self._max_folders, folder))
        max_track = self._get_max_tracks_in_folder(self._current_folder)
        self._current_track = max(1, min(max_track, track))

    def set_max_folders(self, max_folders):
        """
        Set the maximum number of folders (from SD card query).

        Args:
            max_folders: Maximum folder count (1-99)
        """
        self._max_folders = max(1, min(99, max_folders))

    # ----- Track Navigation -----

    def next_track(self):
        """
        Advance to next track in current folder.

        If shuffle is enabled: plays tracks in random order, ensuring all
        tracks are played before repeating. When all tracks played, generates
        a new random order.

        If shuffle is disabled: sequential playback, wraps to track 1 at end.

        Returns:
            Tuple of (folder, track) after navigation
        """
        if self._shuffle_enabled:
            return self._next_track_shuffle()
        else:
            return self._next_track_sequential()

    def _next_track_sequential(self):
        """
        Advance to next track sequentially.
        Wraps to track 1 if at end of folder.

        Returns:
            Tuple of (folder, track) after navigation
        """
        max_track = self._get_max_tracks_in_folder(self._current_folder)

        if self._current_track >= max_track:
            # Wrap to first track
            self._current_track = 1
        else:
            self._current_track += 1

        return (self._current_folder, self._current_track)

    def _next_track_shuffle(self):
        """
        Advance to next track in shuffle order.
        Generates new shuffle order when all tracks have been played.

        Returns:
            Tuple of (folder, track) after navigation
        """
        max_track = self._get_max_tracks_in_folder(self._current_folder)

        # Initialize shuffle if needed (empty or wrong size)
        if not self._shuffle_order or len(self._shuffle_order) != max_track:
            self._generate_shuffle_order(max_track)

        # Advance to next position in shuffle order
        self._shuffle_index += 1

        # If we've played all tracks, generate new shuffle order
        if self._shuffle_index >= len(self._shuffle_order):
            self._generate_shuffle_order(max_track)
            self._shuffle_index = 0

        self._current_track = self._shuffle_order[self._shuffle_index]
        return (self._current_folder, self._current_track)

    def _generate_shuffle_order(self, track_count):
        """
        Generate a new random shuffle order for tracks.
        Uses Fisher-Yates shuffle algorithm.

        Args:
            track_count: Number of tracks to shuffle (1 to track_count)

        Returns:
            The generated shuffle order list
        """
        # Create list of track numbers [1, 2, 3, ..., track_count]
        self._shuffle_order = list(range(1, track_count + 1))

        # Fisher-Yates shuffle
        for i in range(track_count - 1, 0, -1):
            j = random_module.getrandbits(16) % (i + 1)
            self._shuffle_order[i], self._shuffle_order[j] = \
                self._shuffle_order[j], self._shuffle_order[i]

        self._shuffle_index = -1

        # Debug output for new shuffle order
        if config.DEBUG:
            print("[SHUFFLE] New order for folder %d: %s" % (
                self._current_folder, self._shuffle_order))

        return self._shuffle_order

    def initialize_shuffle_for_folder(self):
        """
        Initialize shuffle for current folder and set first track.
        Call this when starting playback on a new folder (boot or album change).

        If shuffle is enabled: generates shuffle order and sets track to first in order.
        If shuffle is disabled: keeps track at 1 (sequential start).

        Returns:
            Tuple of (shuffle_order, first_track) if shuffle enabled,
            or (None, current_track) if sequential
        """
        if not self._shuffle_enabled:
            return (None, self._current_track)

        max_track = self._get_max_tracks_in_folder(self._current_folder)
        shuffle_order = self._generate_shuffle_order(max_track)

        # Set to first track in shuffle order
        self._shuffle_index = 0
        self._current_track = self._shuffle_order[0]

        return (shuffle_order, self._current_track)

    @property
    def shuffle_order(self):
        """Get current shuffle order list (for debugging)"""
        return self._shuffle_order

    def reset_shuffle(self):
        """
        Reset shuffle state. Called when changing albums/folders.
        Forces regeneration of shuffle order on next track advance.
        """
        self._shuffle_order = []
        self._shuffle_index = -1

    def restart_album(self):
        """
        Restart the current album from the beginning.

        In sequential mode: resets to track 1.
        In shuffle mode: generates a new shuffle order and starts with
        the first track of the new order.

        Returns:
            Tuple of (folder, track) after restart
        """
        if self._shuffle_enabled:
            # Generate new shuffle order and start fresh
            max_track = self._get_max_tracks_in_folder(self._current_folder)
            self._generate_shuffle_order(max_track)
            self._shuffle_index = 0
            self._current_track = self._shuffle_order[0]

            if config.DEBUG:
                print("[RESTART] New shuffle order, starting with track %d" %
                      self._current_track)
        else:
            # Sequential mode: just reset to track 1
            self._current_track = 1

            if config.DEBUG:
                print("[RESTART] Sequential mode, starting with track 1")

        return (self._current_folder, self._current_track)

    def previous_track(self):
        """
        Go to previous track in current folder.

        If shuffle is enabled: goes back in shuffle order, wrapping to end
        if at the beginning.

        If shuffle is disabled: sequential playback, wraps to last track
        if at beginning.

        Returns:
            Tuple of (folder, track) after navigation
        """
        if self._shuffle_enabled:
            return self._previous_track_shuffle()
        else:
            return self._previous_track_sequential()

    def _previous_track_sequential(self):
        """
        Go to previous track sequentially.
        Wraps to last track if at beginning of folder.

        Returns:
            Tuple of (folder, track) after navigation
        """
        if self._current_track <= 1:
            # Wrap to last track
            self._current_track = self._get_max_tracks_in_folder(self._current_folder)
        else:
            self._current_track -= 1

        return (self._current_folder, self._current_track)

    def _previous_track_shuffle(self):
        """
        Go to previous track in shuffle order.
        Wraps to end of shuffle order if at beginning.

        Returns:
            Tuple of (folder, track) after navigation
        """
        max_track = self._get_max_tracks_in_folder(self._current_folder)

        # Initialize shuffle if needed (empty or wrong size)
        if not self._shuffle_order or len(self._shuffle_order) != max_track:
            self._generate_shuffle_order(max_track)
            self._shuffle_index = 0
            self._current_track = self._shuffle_order[0]
            return (self._current_folder, self._current_track)

        # Go back in shuffle order
        self._shuffle_index -= 1

        # Wrap to end if at beginning
        if self._shuffle_index < 0:
            self._shuffle_index = len(self._shuffle_order) - 1

        self._current_track = self._shuffle_order[self._shuffle_index]
        return (self._current_folder, self._current_track)

    # ----- Album (Folder) Navigation -----

    def next_album(self):
        """
        Advance to next folder/album.
        Wraps to folder 1 if at end. Resets track to 1.
        Resets shuffle state for new folder.

        Returns:
            Tuple of (folder, track) after navigation
        """
        if self._current_folder >= self._max_folders:
            # Wrap to first folder
            self._current_folder = 1
        else:
            self._current_folder += 1

        # Reset to first track in new folder
        self._current_track = 1

        # Reset shuffle for new folder
        self.reset_shuffle()

        return (self._current_folder, self._current_track)

    def previous_album(self):
        """
        Go to previous folder/album.
        Wraps to last folder if at beginning. Resets track to 1.
        Resets shuffle state for new folder.

        Returns:
            Tuple of (folder, track) after navigation
        """
        if self._current_folder <= 1:
            # Wrap to last folder
            self._current_folder = self._max_folders
        else:
            self._current_folder -= 1

        # Reset to first track in new folder
        self._current_track = 1

        # Reset shuffle for new folder
        self.reset_shuffle()

        return (self._current_folder, self._current_track)

    # ----- Helper Methods -----

    def is_at_last_track(self):
        """
        Check if currently at the last track in the folder/shuffle cycle.

        In sequential mode: True if at last track number.
        In shuffle mode: True if at last position in shuffle order.

        Returns:
            True if current track is the last in the folder/cycle
        """
        if self._shuffle_enabled and self._shuffle_order:
            # In shuffle mode, check if at end of shuffle order
            return self._shuffle_index >= len(self._shuffle_order) - 1
        else:
            # Sequential mode
            max_track = self._get_max_tracks_in_folder(self._current_folder)
            return self._current_track >= max_track

    def _get_max_tracks_in_folder(self, folder):
        """
        Get maximum track count for a specific folder.
        Uses folder_track_counts if available, otherwise default max.

        Args:
            folder: Folder number

        Returns:
            Maximum track number for the folder
        """
        return self._folder_track_counts.get(folder, self._max_tracks)

    def set_folder_track_count(self, folder, count):
        """
        Set the track count for a specific folder.
        Useful when SD card contents are known.

        Args:
            folder: Folder number
            count: Number of tracks in that folder
        """
        self._folder_track_counts[folder] = count

    def __repr__(self):
        """String representation for debugging"""
        shuffle_info = ""
        if self._shuffle_enabled:
            shuffle_info = f", shuffle={self._shuffle_index + 1}/{len(self._shuffle_order)}"
        return (f"RadioState(folder={self._current_folder}, "
                f"track={self._current_track}, "
                f"playing={self._is_playing}, "
                f"volume={self._volume}{shuffle_info})")
