import librosa
import numpy as np

class AudioAnalyzer:

    def __init__(self, audio_path, sr=22050):
        print("Loading audio into memory...")
        self.y, self.sr = librosa.load(audio_path, sr=sr, mono=True)

        print("Computing RMS energy...")
        self.rms = librosa.feature.rms(y=self.y)[0]
        self.times = librosa.frames_to_time(
            np.arange(len(self.rms)), sr=self.sr
        )

        print("Computing Mel-spectrogram energy...")
        # 128 mel bands — captures crowd roar + commentary frequencies
        mel = librosa.feature.melspectrogram(y=self.y, sr=self.sr, n_mels=128)
        self.mel_db = librosa.power_to_db(mel, ref=np.max)  # in dB
        self.mel_times = librosa.frames_to_time(
            np.arange(self.mel_db.shape[1]), sr=self.sr
        )
        print("Audio analyzer ready.")

    def get_audio_score(self, start_time, end_time):
        """Original RMS-based score — kept for compatibility."""
        indices = np.where(
            (self.times >= start_time) & (self.times <= end_time)
        )[0]
        if len(indices) == 0:
            return 0.0
        return float(np.max(self.rms[indices]))

    def get_mel_score(self, start_time, end_time):
        """
        Mel-spectrogram energy score — better than raw RMS.
        Focuses on the 2kHz-8kHz range where crowd noise
        and commentary excitement peaks.
        Returns a 0-1 normalised score.
        """
        indices = np.where(
            (self.mel_times >= start_time) & (self.mel_times <= end_time)
        )[0]
        if len(indices) == 0:
            return 0.0

        chunk = self.mel_db[:, indices]  # shape: (128, T)

        # Focus on upper frequency bands (rows 64-128 = ~2kHz-8kHz)
        # This is where crowd noise and excited commentary lives
        upper_bands = chunk[64:, :]
        energy = np.mean(upper_bands)

        # Normalise from dB range [-80, 0] to [0, 1]
        score = (energy + 80) / 80
        return float(np.clip(score, 0.0, 1.0))