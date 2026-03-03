import librosa
import numpy as np

audio_path = "data/raw_videos/audio.wav"

print("Loading audio...")
y, sr = librosa.load(audio_path, sr=22050, mono=True)

print("Loaded successfully")
print("Sample rate:", sr)
print("Duration (sec):", len(y) / sr)

rms = librosa.feature.rms(y=y)[0]

print("RMS computed")
print("RMS frames:", len(rms))
print("RMS mean:", np.mean(rms))
print("RMS max:", np.max(rms))