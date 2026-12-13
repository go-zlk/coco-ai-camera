"""Optional MediaPipe hand landmark and gesture classification helper."""

from __future__ import annotations

import cv2


class HandGestureRecognizer:
    def __init__(self, max_hands: int = 2) -> None:
        try:
            from google.protobuf.message_factory import GetMessageClass
        except ImportError as error:
            raise RuntimeError(
                "MediaPipe 0.10.18 需要 protobuf>=4.25.3,<5；请用当前 Python 执行 "
                "python -m pip install 'protobuf>=4.25.3,<5'"
            ) from error
        try:
            import mediapipe as mp
        except ImportError as error:
            raise RuntimeError(
                "手势识别需要 mediapipe，请先安装与 Jetson Python 版本匹配的 wheel"
            ) from error
        self._hands = mp.solutions.hands.Hands(
            static_image_mode=False, max_num_hands=max_hands,
            model_complexity=0, min_detection_confidence=0.55,
            min_tracking_confidence=0.55,
        )
        self._connections = mp.solutions.hands.HAND_CONNECTIONS
        self._draw = mp.solutions.drawing_utils
        self._styles = mp.solutions.drawing_styles

    def close(self) -> None:
        self._hands.close()

    @staticmethod
    def _extended(landmarks, tip: int, pip: int) -> bool:
        return landmarks[tip].y < landmarks[pip].y

    def process(self, frame, annotated):
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = self._hands.process(rgb)
        labels = []
        if not result.multi_hand_landmarks:
            return labels
        for landmarks in result.multi_hand_landmarks:
            points = landmarks.landmark
            fingers = [
                self._extended(points, 8, 6),
                self._extended(points, 12, 10),
                self._extended(points, 16, 14),
                self._extended(points, 20, 18),
            ]
            if all(fingers):
                label = "open_palm"
            elif not any(fingers):
                label = "closed_fist"
            elif fingers == [True, True, False, False]:
                label = "victory"
            elif fingers == [True, False, False, False]:
                label = "pointing_up"
            else:
                label = "hand"
            labels.append(label)
            self._draw.draw_landmarks(
                annotated, landmarks, self._connections,
                self._styles.get_default_hand_landmarks_style(),
                self._styles.get_default_hand_connections_style(),
            )
        return labels
