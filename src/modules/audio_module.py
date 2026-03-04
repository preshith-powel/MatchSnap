import librosa
import numpy as np


class AudioAnalyzer:

    def __init__(self, audio_path, sr=22050):
        print("Loading audio into memory...")
        self.y, self.sr = librosa.load(audio_path, sr=sr, mono=True)

        print("Computing RMS energy...")
        self.rms = librosa.feature.rms(y=self.y)[0]

        # Time axis for RMS frames
        self.times = librosa.frames_to_time(
            np.arange(len(self.rms)),
            sr=self.sr
        )

        print("Audio analyzer ready.")

    def get_audio_score(self, start_time, end_time):
        """
        Returns peak RMS energy between start_time and end_time.
        Pure peak-based scoring for dramatic prioritization.
        """

        indices = np.where(
            (self.times >= start_time) &
            (self.times <= end_time)
        )[0]

        if len(indices) == 0:
            return 0.0

        return float(np.max(self.rms[indices]))