import cv2

VIDEO_PATH = "data/raw_videos/sample1.mp4"

cap = cv2.VideoCapture(VIDEO_PATH)

# Jump to a moment after a goal
cap.set(cv2.CAP_PROP_POS_FRAMES, 150000)

ret, frame = cap.read()

if not ret:
    print("Frame read failed")
    exit()

score_roi = frame[38:112, 165:203]

gray = cv2.cvtColor(score_roi, cv2.COLOR_BGR2GRAY)

top_digit = gray[0:36, :]
bottom_digit = gray[36:74, :]

top_digit = cv2.resize(top_digit, (40,70))
bottom_digit = cv2.resize(bottom_digit, (40,70))

cv2.imwrite("digit_top.png", top_digit)
cv2.imwrite("digit_bottom.png", bottom_digit)

print("Digits saved. Rename them appropriately.")

cap.release()