import cv2

VIDEO_PATH = "data/raw_videos/sample1.mp4"

cap = cv2.VideoCapture(VIDEO_PATH)

# choose a frame where score is clearly 0-0
cap.set(cv2.CAP_PROP_POS_FRAMES, 50000)

ret, frame = cap.read()

if not ret:
    print("Frame read failed")
    exit()

# calibrated ROI
score_roi = frame[38:112, 165:203]

gray = cv2.cvtColor(score_roi, cv2.COLOR_BGR2GRAY)

# split digits
top = gray[0:36, :]
bottom = gray[36:74, :]

# resize to template size
top = cv2.resize(top, (40,70))
bottom = cv2.resize(bottom, (40,70))

cv2.imwrite("src/templates/0.png", top)

print("Template 0 generated")

cap.release()