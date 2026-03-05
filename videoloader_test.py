import cv2

cap = cv2.VideoCapture("data/raw_videos/sample1.mp4")

print("Opened:", cap.isOpened())

ret, frame = cap.read()

print("Frame read:", ret)

if ret:
    print("Frame shape:", frame.shape)

cap.release()