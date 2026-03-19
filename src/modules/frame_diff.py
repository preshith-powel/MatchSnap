import cv2
import numpy as np


class FrameDifference:

    def __init__(self, video_path):
        self.video_path = video_path
        self.cap = cv2.VideoCapture(video_path)

    def compute_scores(self):

        scores = []

        ret, prev_frame = self.cap.read()

        if not ret:
            print("Error reading video")
            return scores

        prev_gray = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2GRAY)

        frame_number = 1

        while True:

            ret, frame = self.cap.read()

            if not ret:
                break

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            diff = cv2.absdiff(prev_gray, gray)

            score = np.mean(diff)

            scores.append(score)

            prev_gray = gray

            frame_number += 1

        self.cap.release()

        return scores