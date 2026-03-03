from src.modules.audio_module import AudioAnalyzer

audio = AudioAnalyzer("data/raw_videos/audio.wav")

# Test 1: random window (1:00 to 1:15)
score1 = audio.get_audio_score(60, 75)
print("Score (60–75s):", score1)

# Test 2: later window
score2 = audio.get_audio_score(300, 320)
print("Score (300–320s):", score2)

# Test 3: edge case
score3 = audio.get_audio_score(0, 5)
print("Score (0–5s):", score3)