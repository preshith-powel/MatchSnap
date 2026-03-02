import cv2
import numpy as np

class VideoLoader:

    def __init__(self, video_path):
        self.cap = cv2.VideoCapture(video_path)

        if not self.cap.isOpened():
            raise Exception("Cannot open video")

        self.fps = self.cap.get(cv2.CAP_PROP_FPS)
        self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.duration = self.total_frames / self.fps

    def info(self):
        return self.fps, self.total_frames, self.duration

    def reset(self):
        """Reset video pointer to beginning"""
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

    def frame_generator(self, step=30):
        """
        Yields frames at given interval (step frames).
        Example: step=30 → 1 second interval for 30 FPS.
        """
        frame_id = 0

        while True:
            ret, frame = self.cap.read()
            if not ret:
                break

            if frame_id % step == 0:
                yield frame_id, frame

            frame_id += 1

    def compute_frame_difference(self, frame1, frame2):
        """
        Computes mean absolute difference between two frames.
        """
        gray1 = cv2.cvtColor(frame1, cv2.COLOR_BGR2GRAY)
        gray2 = cv2.cvtColor(frame2, cv2.COLOR_BGR2GRAY)

        diff = cv2.absdiff(gray1, gray2)

        return np.mean(diff)