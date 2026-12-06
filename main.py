import time
import cv2
import subprocess
import argparse
import re
import sys
import threading
import unicodedata
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from scenedetect import open_video, SceneManager
from scenedetect.detectors import ContentDetector
# O `ultralytics` NAO e importado aqui: e ele que traz a AGPL-3.0 para o
# processo, e o ADR-003 decidiu que o YOLOv8 fica fora do caminho automatico.
# O import mora dentro de `face_tracker.modelo_yolo()`, que so roda com
# FACE_TRACKER=yolo.
import torch
import os
import numpy as np
from tqdm import tqdm
import yt_dlp
import mediapipe as mp
# import whisper (replaced by faster_whisper inside function)
from google import genai
from google.genai import types as genai_types

import gemini_worker
import hook_grounding
import layout_picker
import llm_backend
import llm_cascade
import job_metrics
import linhas_inteiras
import audio_primeiro
import aquecimento
import sources
import series
import silencios
import emojis
import recut
import progresso
import audio_probe
import prefilter
import face_tracker
from clip_selection import (build_transcript_windows, clip_count_targets,
                            clip_duration_bounds, snap_clip_to_words,
                            trim_to_best)
from ffmpeg_utils import (video_encode_args, audio_encode_args, cut_clip, QUALITY,
                          QUALITY_FAST, METADATA_SCRUB)
from dotenv import load_dotenv
import json

import warnings
warnings.filterwarnings("ignore", category=UserWarning, module='google.protobuf')

# Load environment variables
load_dotenv()

# --- Constants ---
ASPECT_RATIO = 9 / 16

GEMINI_PROMPT_TEMPLATE = """
You are a senior short-form video editor. Read the ENTIRE transcript and word-level timestamps to choose the 3–15 MOST VIRAL moments for TikTok/IG Reels/YouTube Shorts. Each clip must be between 15 and 60 seconds long.

⚠️ FFMPEG TIME CONTRACT — STRICT REQUIREMENTS:
- Return timestamps in ABSOLUTE SECONDS from the start of the video (usable in: ffmpeg -ss <start> -to <end> -i <input> ...).
- Only NUMBERS with decimal point, up to 3 decimals (examples: 0, 1.250, 17.350).
- Ensure 0 ≤ start < end ≤ VIDEO_DURATION_SECONDS.
- Each clip between 15 and 60 s (inclusive).
- Prefer starting 0.2–0.4 s BEFORE the hook and ending 0.2–0.4 s AFTER the payoff.
- Use silence moments for natural cuts; never cut in the middle of a word or phrase.
- STRICTLY FORBIDDEN to use time formats other than absolute seconds.

VIDEO_DURATION_SECONDS: {video_duration}

TRANSCRIPT_TEXT (raw):
{transcript_text}

WORDS_JSON (array of {{w, s, e}} where s/e are seconds):
{words_json}

STRICT EXCLUSIONS:
- No generic intros/outros or purely sponsorship segments unless they contain the hook.
- No clips < 15 s or > 60 s.

OUTPUT — RETURN ONLY VALID JSON (no markdown, no comments). Order clips by predicted performance (best to worst). In the descriptions, ALWAYS include a CTA like "Follow me and comment X and I'll send you the workflow" (especially if discussing an n8n workflow):
{{
  "shorts": [
    {{
      "start": <number in seconds, e.g., 12.340>,
      "end": <number in seconds, e.g., 37.900>,
      "video_description_for_tiktok": "<description for TikTok oriented to get views>",
      "video_description_for_instagram": "<description for Instagram oriented to get views>",
      "video_title_for_youtube_short": "<title for YouTube Short oriented to get views 100 chars max>",
      "viral_hook_text": "<SHORT punchy text overlay (max 10 words) with 1-2 fitting emojis. MUST BE IN THE SAME LANGUAGE AS THE VIDEO TRANSCRIPT. Examples: 'POV: You realized... 😳', 'Did you know? 🤯', 'Stop doing this! 🚫'>"
    }}
  ]
}}
"""

# O YOLOv8 nao e mais carregado aqui (Fase 1, bloco 1.7, ADR-003). Carregar em
# nivel de modulo significava carregar -- e, na primeira vez, BAIXAR -- os pesos
# em todo job, porque o `main.py` e um subprocesso novo a cada video, mesmo nos
# que nunca chamariam o detector. Agora a carga e preguicosa e so acontece com
# `FACE_TRACKER=yolo`. Ver `face_tracker.py`.

# --- MediaPipe Setup ---
# Use standard Face Detection (BlazeFace) for speed
mp_face_detection = mp.solutions.face_detection
face_detection = mp_face_detection.FaceDetection(model_selection=1, min_detection_confidence=0.5)

# Consecutive detections a large target move must survive before the camera
# follows it (see SmoothedCameraman.update_target). Env-overridable so the
# damping can be dialled back without a deploy; 1 restores the old behaviour.
JUMP_CONFIRM_FRAMES = max(int(os.environ.get("JUMP_CONFIRM_FRAMES", "3")), 1)

# Reset the tracker and the cameraman's damping at every scene cut, so the
# first face found in the new shot is framed instantly instead of being treated
# as a suspicious "jump" from the previous shot's subject (see
# SmoothedCameraman.begin_scene). 0 restores the old behaviour.
SCENE_CUT_RESET = os.environ.get("SCENE_CUT_RESET", "1") != "0"


class SmoothedCameraman:
    """
    Handles smooth camera movement.
    Simplified Logic: "Heavy Tripod"
    Only moves if the subject leaves the center safe zone.
    Moves slowly and linearly.
    """
    def __init__(self, output_width, output_height, video_width, video_height, aspect_ratio=ASPECT_RATIO):
        self.output_width = output_width
        self.output_height = output_height
        self.video_width = video_width
        self.video_height = video_height
        self.aspect_ratio = aspect_ratio

        # Initial State
        self.current_center_x = video_width / 2
        self.target_center_x = video_width / 2

        # Calculate crop dimensions once
        self.crop_height = video_height
        self.crop_width = int(self.crop_height * aspect_ratio)
        if self.crop_width > video_width:
             self.crop_width = video_width
             self.crop_height = int(self.crop_width / aspect_ratio)
             
        # Safe Zone: 20% of the video width
        # As long as the target is within this zone relative to current center, DO NOT MOVE.
        self.safe_zone_radius = self.crop_width * 0.25

        # A target that teleports further than the safe zone in one detection is
        # far more often a detector error — a second face, a false positive, a
        # box snapping to a different body part — than a person who actually
        # moved that far. Committing to it immediately is what made the camera
        # swing: measured on real user footage, 22% of target updates jumped
        # more than the entire safe zone. So a big move has to REPEAT this many
        # times before the camera follows it; a wrong reading disappears on the
        # next detection and never moves the frame.
        #
        # The cost is latency on a genuinely fast move: at DETECT_STRIDE=4 and
        # 30fps, three confirmations is ~0.4s. That reads as an operator being
        # unhurried, which is the look we want, and it is far cheaper than the
        # whip-panning it replaces.
        #
        # Measured over 262s of TRACK footage from two real user videos
        # (26-jul-2026), confirm=1 -> 3: in-scene reversals 0.41/s -> 0.13/s
        # (-69%), camera travel 91px/s -> 60px/s (-34%). Per scene, 54 of 84 get
        # calmer and 23 are unchanged — but 7 get BUSIER, up to 59 -> 108px/s,
        # because committing later can leave the camera further to travel. Net
        # strongly positive, not universally so.
        self.jump_confirm_frames = JUMP_CONFIRM_FRAMES
        self._pending_target = None
        self._pending_count = 0
        self._snap_pending = False

    def begin_scene(self):
        """Forget the previous shot's subject at a scene cut.

        The jump damping above exists to reject detector noise INSIDE a shot.
        Across a cut it does the opposite of what is wanted: the new shot's face
        is (by construction) far from the old target, so it was held back for
        JUMP_CONFIRM_FRAMES detections and the camera then panned towards it at
        pan speed. On a real two-camera podcast (24-aug-2026) that showed up as
        a headless torso for 1.5s after every cut while the frame slid over to
        the speaker. The snap at the scene's first frame did not help: the
        target it snapped to was still the previous shot's.

        So: drop any pending jump, and cut (rather than pan) to the first target
        accepted in the new shot.
        """
        self._pending_target = None
        self._pending_count = 0
        self._snap_pending = True

    def update_target(self, face_box):
        """Update the target centre from a detection, ignoring lone big jumps."""
        if not face_box:
            return
        x, y, w, h = face_box
        new_center = x + w / 2

        if self._snap_pending:
            self._snap_pending = False
            self._pending_target = None
            self._pending_count = 0
            self.target_center_x = new_center
            self.current_center_x = new_center
            return

        if abs(new_center - self.target_center_x) > self.safe_zone_radius:
            # Same big move as last time? Count it. Otherwise start counting
            # afresh — two contradictory outliers must not confirm each other.
            if (self._pending_target is not None
                    and abs(new_center - self._pending_target) <= self.safe_zone_radius):
                self._pending_count += 1
            else:
                self._pending_target = new_center
                self._pending_count = 1
            if self._pending_count < self.jump_confirm_frames:
                return  # not convinced yet — hold the frame

        self._pending_target = None
        self._pending_count = 0
        self.target_center_x = new_center
    
    def get_crop_box(self, force_snap=False):
        """
        Returns the (x1, y1, x2, y2) for the current frame.
        """
        if force_snap:
            self.current_center_x = self.target_center_x
        else:
            diff = self.target_center_x - self.current_center_x
            
            # SIMPLIFIED LOGIC:
            # 1. Is the target outside the safe zone?
            if abs(diff) > self.safe_zone_radius:
                # 2. If yes, move towards it slowly (Linear Speed)
                # Determine direction
                direction = 1 if diff > 0 else -1
                
                # Speed: 2 pixels per frame (Slow pan)
                # If the distance is HUGE (scene change or fast movement), speed up slightly
                if abs(diff) > self.crop_width * 0.5:
                    speed = 15.0 # Fast re-frame
                else:
                    speed = 3.0  # Slow, steady pan
                
                self.current_center_x += direction * speed
                
                # Check if we overshot (prevent oscillation)
                new_diff = self.target_center_x - self.current_center_x
                if (direction == 1 and new_diff < 0) or (direction == -1 and new_diff > 0):
                    self.current_center_x = self.target_center_x
            
            # If inside safe zone, DO NOTHING (Stationary Camera)
                
        # Clamp center
        half_crop = self.crop_width / 2
        
        if self.current_center_x - half_crop < 0:
            self.current_center_x = half_crop
        if self.current_center_x + half_crop > self.video_width:
            self.current_center_x = self.video_width - half_crop
            
        x1 = int(self.current_center_x - half_crop)
        x2 = int(self.current_center_x + half_crop)
        
        x1 = max(0, x1)
        x2 = min(self.video_width, x2)
        
        y1 = 0
        y2 = self.video_height
        
        return x1, y1, x2, y2

class SpeakerTracker:
    """
    Tracks speakers over time to prevent rapid switching and handle temporary obstructions.
    """
    def __init__(self, stabilization_frames=15, cooldown_frames=30):
        self.active_speaker_id = None
        self.speaker_scores = {}  # {id: score}
        self.last_seen = {}       # {id: frame_number}
        self.locked_counter = 0   # How long we've been locked on current speaker
        
        # Hyperparameters
        self.stabilization_threshold = stabilization_frames # Frames needed to confirm a new speaker
        self.switch_cooldown = cooldown_frames              # Minimum frames before switching again
        self.last_switch_frame = -1000
        
        # ID tracking
        self.next_id = 0
        self.known_faces = [] # [{'id': 0, 'center': x, 'last_frame': 123}]

    def reset(self):
        """Forget every speaker at a scene cut.

        Identity, hysteresis and the switch cooldown are all about continuity
        within a shot. After a cut none of it applies: the sticky x3 bonus and
        the cooldown were holding the previous shot's speaker (returning None)
        for up to 30 frames while a new face sat unframed.
        """
        self.active_speaker_id = None
        self.speaker_scores = {}
        self.last_seen = {}
        self.locked_counter = 0
        self.last_switch_frame = -1000
        self.known_faces = []

    def get_target(self, face_candidates, frame_number, width):
        """
        Decides which face to focus on.
        face_candidates: list of {'box': [x,y,w,h], 'score': float}
        """
        current_candidates = []
        
        # 1. Match faces to known IDs (simple distance tracking)
        for face in face_candidates:
            x, y, w, h = face['box']
            center_x = x + w / 2
            
            best_match_id = -1
            min_dist = width * 0.15 # Reduced matching radius to avoid jumping in groups
            
            # Try to match with known faces seen recently
            for kf in self.known_faces:
                if frame_number - kf['last_frame'] > 30: # Forgot faces older than 1s (was 2s)
                    continue
                    
                dist = abs(center_x - kf['center'])
                if dist < min_dist:
                    min_dist = dist
                    best_match_id = kf['id']
            
            # If no match, assign new ID
            if best_match_id == -1:
                best_match_id = self.next_id
                self.next_id += 1
            
            # Update known face
            self.known_faces = [kf for kf in self.known_faces if kf['id'] != best_match_id]
            self.known_faces.append({'id': best_match_id, 'center': center_x, 'last_frame': frame_number})
            
            current_candidates.append({
                'id': best_match_id,
                'box': face['box'],
                'score': face['score']
            })

        # 2. Update Scores with decay
        for pid in list(self.speaker_scores.keys()):
             self.speaker_scores[pid] *= 0.85 # Faster decay (was 0.9)
             if self.speaker_scores[pid] < 0.1:
                 del self.speaker_scores[pid]

        # Add new scores
        for cand in current_candidates:
            pid = cand['id']
            # Score is purely based on size (proximity) now that we don't have mouth
            raw_score = cand['score'] / (width * width * 0.05)
            self.speaker_scores[pid] = self.speaker_scores.get(pid, 0) + raw_score

        # 3. Determine Best Speaker
        if not current_candidates:
            # If no one found, maintain last active speaker if cooldown allows
            # to avoid black screen or jump to 0,0
            return None 
            
        best_candidate = None
        max_score = -1
        
        for cand in current_candidates:
            pid = cand['id']
            total_score = self.speaker_scores.get(pid, 0)
            
            # Hysteresis: HUGE Bonus for current active speaker
            if pid == self.active_speaker_id:
                total_score *= 3.0 # Sticky factor
                
            if total_score > max_score:
                max_score = total_score
                best_candidate = cand

        # 4. Decide Switch
        if best_candidate:
            target_id = best_candidate['id']
            
            if target_id == self.active_speaker_id:
                self.locked_counter += 1
                return best_candidate['box']
            
            # New person. The cooldown must hold whether or not the current
            # speaker happens to be detected in THIS frame.
            #
            # It used to fall through and switch when the active speaker was
            # missing from the candidate list — a blink, a head turn or one
            # motion-blurred frame was enough. That is precisely when the
            # cooldown is needed, so it only ever fired when it wasn't: 3 of 7
            # target switches measured on a 12s clip (25-jul-2026) jumped the
            # cooldown this way, and every jump drags the camera across frame.
            #
            # Returning None holds instead: the caller only calls
            # update_target() on a truthy box, so the camera keeps its current
            # target and finishes whatever move it was making. The hold is
            # bounded by the cooldown itself — once it expires, a speaker who
            # really did leave the shot is switched away from normally.
            if frame_number - self.last_switch_frame < self.switch_cooldown:
                old_cand = next((c for c in current_candidates if c['id'] == self.active_speaker_id), None)
                return old_cand['box'] if old_cand else None

            self.active_speaker_id = target_id
            self.last_switch_frame = frame_number
            self.locked_counter = 0
            return best_candidate['box']
            
        return None

# Detectors never need full-resolution frames: MediaPipe returns relative
# coords and YOLO boxes are scaled back up. Running them on a ≤640px copy cuts
# per-frame preprocessing cost hard, which is what dominates CPU-only renders.
DETECT_MAX_WIDTH = 640
# The global MediaPipe graph and YOLO model are NOT thread-safe; clips render
# in parallel, so every inference goes through this lock. Contention is small
# (a few ms per call) — the ffmpeg renders are where the parallel time goes.
DETECT_LOCK = threading.Lock()
# Detect every Nth frame; SmoothedCameraman interpolates between updates.
DETECT_STRIDE = max(int(os.environ.get("DETECT_STRIDE", "4")), 1)
# YOLO fallback (no face found) is far heavier than MediaPipe — extra throttle.
YOLO_FALLBACK_STRIDE = DETECT_STRIDE * 2


def _detection_frame(frame):
    """Downscaled copy for detectors. Returns (small_frame, scale) with
    scale mapping small-frame pixel coords back to the original frame."""
    h, w = frame.shape[:2]
    if w <= DETECT_MAX_WIDTH:
        return frame, 1.0
    scale = w / DETECT_MAX_WIDTH
    small = cv2.resize(frame, (DETECT_MAX_WIDTH, max(int(h / scale), 2)),
                       interpolation=cv2.INTER_AREA)
    return small, scale


def detect_face_candidates(frame):
    """
    Returns list of all detected faces using lightweight FaceDetection.
    Boxes are in ORIGINAL frame coordinates (detection runs downscaled;
    MediaPipe's relative coords make the mapping exact).
    """
    height, width, _ = frame.shape
    small, _scale = _detection_frame(frame)
    rgb_frame = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
    with DETECT_LOCK:
        results = face_detection.process(rgb_frame)
    
    candidates = []
    
    if not results.detections:
        return []
        
    for detection in results.detections:
        bboxC = detection.location_data.relative_bounding_box
        x = int(bboxC.xmin * width)
        y = int(bboxC.ymin * height)
        w = int(bboxC.width * width)
        h = int(bboxC.height * height)
        
        candidates.append({
            'box': [x, y, w, h],
            'score': w * h # Area as score
        })
            
    return candidates

def detect_person_yolo(frame):
    """
    Fallback: Detect largest person using YOLO when face detection fails.
    Returns [x, y, w, h] of the person's 'upper body' approximation, in
    ORIGINAL frame coordinates (inference runs on a downscaled copy).

    Desligado por padrao (ADR-003): devolve None com `FACE_TRACKER=mediapipe`,
    e ai a camera segura o ultimo alvo em vez de procurar um corpo. Este e o
    unico portao -- os quatro sitios de chamada (`main`, `reframe_v2`,
    `camera_inset`, `screencast_layout`) passam por aqui.
    """
    if not face_tracker.yolo_ligado():
        # Barulhento de proposito: o INSET e o SCREENCAST usam este detector
        # para DETECTAR, nao so para enquadrar, e podem deixar de disparar sem
        # ele. Perder um layout em silencio seria pior que perde-lo.
        face_tracker.avisar_desligado()
        return None
    small, scale = _detection_frame(frame)
    # Modelo carregado na primeira chamada, nunca no import.
    with DETECT_LOCK:
        results = face_tracker.modelo_yolo()(small, verbose=False, classes=[0])  # class 0 is person

    if not results:
        return None

    best_box = None
    max_area = 0

    for result in results:
        boxes = result.boxes
        for box in boxes:
            x1, y1, x2, y2 = [int(i * scale) for i in box.xyxy[0]]
            w = x2 - x1
            h = y2 - y1
            area = w * h
            
            if area > max_area:
                max_area = area
                # Focus on the top 40% of the person (head/chest) for framing
                # This approximates where the face is if we can't detect it directly
                face_h = int(h * 0.4)
                best_box = [x1, y1, w, face_h]
                
    return best_box

def create_general_frame(frame, output_width, output_height):
    """
    Creates a 'General Shot' frame: 
    - Background: Blurred zoom of original
    - Foreground: Original video scaled to fit width, centered vertically.
    """
    orig_h, orig_w = frame.shape[:2]
    
    # 1. Background (Fill Height)
    # Crop center to aspect ratio
    bg_scale = output_height / orig_h
    bg_w = int(orig_w * bg_scale)
    bg_resized = cv2.resize(frame, (bg_w, output_height), interpolation=cv2.INTER_LINEAR)

    # Crop center of background
    start_x = (bg_w - output_width) // 2
    if start_x < 0: start_x = 0
    background = bg_resized[:, start_x:start_x+output_width]
    if background.shape[1] != output_width:
        background = cv2.resize(background, (output_width, output_height), interpolation=cv2.INTER_LINEAR)

    # Blur background: blur at quarter resolution and scale back up — visually
    # identical for a defocused backdrop, an order of magnitude cheaper than a
    # 51px Gaussian at full size.
    small_bg = cv2.resize(background, (max(output_width // 4, 2), max(output_height // 4, 2)),
                          interpolation=cv2.INTER_AREA)
    small_bg = cv2.GaussianBlur(small_bg, (13, 13), 0)
    background = cv2.resize(small_bg, (output_width, output_height),
                            interpolation=cv2.INTER_LINEAR)

    # 2. Foreground (Fit Width)
    scale = output_width / orig_w
    fg_h = int(orig_h * scale)
    foreground = cv2.resize(frame, (output_width, fg_h), interpolation=cv2.INTER_LINEAR)

    # A source taller than the output fills the width at a height that does not
    # fit: centre-crop it instead of indexing the frame with a negative offset,
    # which raises rather than renders.
    if fg_h > output_height:
        top = (fg_h - output_height) // 2
        foreground = foreground[top:top + output_height, :]
        fg_h = output_height

    # 3. Overlay
    y_offset = (output_height - fg_h) // 2

    # Clone background to avoid modifying it
    final_frame = background.copy()
    final_frame[y_offset:y_offset+fg_h, :] = foreground
    
    return final_frame

# NOTE: a "route text-heavy scenes to GENERAL" rule was tried here and removed
# on 26-jul-2026. The problem it targets is real — a screencast that happens to
# contain one face gets cropped to the face and its headlines come out cut
# mid-word — but edge density is the wrong signal for it. Measured: a
# constructed talking-head-beside-a-chart scored 0.012 while the SAME shot
# without the panels scored 0.029, because a flat panel of text has far fewer
# edges than ordinary scene detail. Canny measures visual busyness, not text.
# A real fix needs an actual text detector (MSER/EAST) validated against clips
# that contain the failure mode; this corpus has almost none.


def analyze_scenes_strategy(video_path, scenes):
    """
    Analyzes each scene to determine if it should be TRACK (Single person) or GENERAL (Group/Wide).
    Returns list of strategies corresponding to scenes.
    """
    cap = cv2.VideoCapture(video_path)
    strategies = []

    if not cap.isOpened():
        return ['TRACK'] * len(scenes)

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0

    # Uma passada pelo clipe em vez de um seek por quadro (22-set-2026): cada
    # seek num H.264 decodificava desde o keyframe anterior, e era isso -- nao
    # o rosto -- que custava 1-4 s por cena. Os quadros lidos sao os mesmos,
    # entao a decisao tambem; o porque e a medicao estao em `amostragem_cenas`.
    import amostragem_cenas
    t0 = time.time()
    faixas = [(start.get_frames(), end.get_frames()) for start, end in scenes]
    contagens = amostragem_cenas.contar_rostos_por_cena(
        cap, faixas, detect_face_candidates)
    strategies = [amostragem_cenas.estrategia(c) for c in contagens]
    cap.release()
    print(f"   🎭 {len(scenes)} cena(s) classificada(s) em "
          f"{time.time() - t0:.1f}s")

    # Hysteresis: a short scene whose two neighbors agree on the opposite
    # strategy is almost always a sampling miss (profile face, insert shot).
    # Each TRACK<->GENERAL flip is a full on-screen layout change, so flapping
    # is worse than an occasional wrong-but-stable choice.
    max_flip_frames = int(2.0 * fps)
    for i in range(1, len(strategies) - 1):
        dur = scenes[i][1].get_frames() - scenes[i][0].get_frames()
        if (dur < max_flip_frames
                and strategies[i - 1] == strategies[i + 1] != strategies[i]):
            strategies[i] = strategies[i - 1]

    return strategies

def detect_scenes(video_path):
    import scene_detection
    return scene_detection.detect_scenes(video_path)

def get_video_resolution(video_path):
    probe = cv2.VideoCapture(video_path)
    try:
        if not probe.isOpened():
            raise IOError(f"cannot open video: {video_path}")
        return (int(probe.get(cv2.CAP_PROP_FRAME_WIDTH)),
                int(probe.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    finally:
        probe.release()


# Byte budget for the sanitized video title used as the stem of every derived
# file. Filesystems cap a name in BYTES (255 on ext4), not characters, and the
# pipeline decorates this stem: "_clip_10.mp4" (12), "subtitled_<ts>_" (21),
# "hooked_<ts>_" (18), "temp_hook_<hex8>_" (19), "autosubs_<ts>_" + ".ass" (24).
# Budgeting 120 bytes leaves room for all of them stacked (worst chain:
# subtitled_<ts>_hooked_<ts>_<stem>_clip_NN.mp4 ≈ 171 bytes) under the limit.
#
# The old cap was 100 CHARACTERS, which is 300 bytes of Bengali or Arabic — over
# the limit before any decoration. It surfaced as OSError 36 killing the hook
# endpoint in prod on 26-jul-2026.
MAX_TITLE_BYTES = 120


def truncate_bytes(text, max_bytes):
    """Trim ``text`` to a byte budget without splitting a multi-byte character."""
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", "ignore")


def sanitize_filename(filename):
    """Remove invalid characters from filename and bound it for the filesystem."""
    # "canción" has two Unicode spellings: a precomposed ó (NFC) or an o plus a
    # combining acute (NFD). yt-dlp hands over titles in either, and the name
    # becomes the clip file, the R2 key and the URL path. Measured 24-ago-2026:
    # a key carrying the combining form is fetchable by a <video> element but a
    # fetch() of the same URL comes back 503, which broke the download button on
    # every clip with a Spanish title. Normalising here fixes the whole chain at
    # its source, and is a no-op for the ASCII names that already worked.
    filename = unicodedata.normalize('NFC', filename)
    filename = re.sub(r'[<>:"/\\|?*#]', '', filename)
    filename = filename.replace(' ', '_')
    return truncate_bytes(filename, MAX_TITLE_BYTES)


def is_youtube_url(url):
    """True for the hosts the proxy chain exists for. Anything else (a CDN
    mp4, tmpfiles/catbox, an R2 link) has no IP ban to dodge and downloads
    5-10x faster from the server's own IP than through the ISP proxies."""
    try:
        from urllib.parse import urlparse
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return True
    return host.endswith(("youtube.com", "youtu.be", "youtube-nocookie.com", "googlevideo.com"))


def plan_download_attempts(direct_first, statics, paid, have_hd, youtube=True):
    """Ordered (label, capped, proxy) download plan — pure, unit-tested.

    ``youtube=False`` (a direct file URL): the server's own IP first, then one
    static proxy as the only fallback; the paid per-GB proxy is never used.

    Cheapest bandwidth first: the server's own IP, then the flat-rate static
    ISP proxies (uncapped 1080p, free bytes), then the per-GB paid proxy
    (720p cost cap), and last the conservative fallback strategy through the
    paid proxy (or a static/direct when no paid proxy is configured).
    ``capped`` marks attempts whose bytes are billed per GB."""
    if not youtube:
        plan = [('direct', False, None)]
        if statics:
            plan.append(('static-fallback', False, statics[0]))
        return plan
    plan = []
    if direct_first:
        plan.append(('HD-direct', False, None))
    if have_hd:
        for i, s in enumerate(statics):
            plan.append((f'HD-static{i + 1}', False, s))
    if statics and paid:
        # The conservative clients (tv_embed/android) through a FREE static,
        # before any per-GB attempt: YouTube serves a fake "Video unavailable"
        # to the web/HD client from datacenter-ISP ranges on some videos while
        # the fallback clients pass on the very same IPs (verified 4-sep-2026,
        # all three statics, three countries). Costs nothing and the paid path
        # was capped to 720p anyway, so there is no quality trade.
        plan.append(('fallback-static', False, statics[0]))
    if have_hd:
        plan.append(('HD', bool(paid), paid))
    plan.append(('fallback', bool(paid),
                 paid if paid else (statics[0] if statics else None)))
    return plan


# O rotulo da fonte e o pote de cookies sao propriedade do adapter que a
# reconhece (`sources/`), nao deste arquivo: e la que fica a resposta para
# "a Twitch precisa de conta inscrita", e de la eles sao testaveis sem a pilha
# de ML que o CI nao instala.
source_label = sources.label_for
cookie_jar_for = sources.cookie_jar_for


def download_youtube_video(url, output_dir=".", ao_audio=None):
    """Downloads a video with yt-dlp. Returns (path, title).

    `ao_audio(d, titulo)` (24-set-2026): chamado quando a parte SO de audio
    termina, e o seletor passa a pedir o audio antes do video -- ver
    `audio_primeiro.py`. Sem ele, o download de sempre.

    O nome diz YouTube e a funcao atende qualquer origem que o yt-dlp saiba
    buscar -- URL direta desde o upstream, Twitch desde o bloco 1.2 -- e ela
    ja separa os casos por dentro: `plan_download_attempts(..., youtube=False)`
    devolve um plano sem cascata de proxy, e `cookie_jar_for` escolhe o pote de
    cookies da plataforma. O nome fica como esta porque renomea-lo daria
    conflito em todo `git fetch upstream`; quem chama e a camada `sources/`.
    """
    # SSRF guard: block non-http(s) schemes and private/loopback/metadata hosts
    # before handing the URL to yt-dlp.
    from security_utils import assert_public_url
    assert_public_url(url)
    # Throwaway hosts agents fall back to (tmpfiles.org) hand out short-lived
    # signed links; refresh through the host's page so yt-dlp gets the file.
    import file_hosts
    url = file_hosts.resolve(url)

    print(f"🔍 Debug: yt-dlp version: {yt_dlp.version.__version__}")
    print(f"📥 Downloading video — {source_label(url)}...")
    step_start_time = time.time()

    cookies_var, cookies_path = cookie_jar_for(url)
    cookies_env = os.environ.get(cookies_var)
    if cookies_env:
        print(f"🍪 Found {cookies_var} env var, creating cookies file inside container...")
        try:
            # Escrita atomica: dois jobs simultaneos da mesma plataforma
            # escrevem o mesmo conteudo, mas um `open(...,'w')` truncado no meio
            # deixaria o outro com um jar pela metade -- que o YouTube responde
            # com "video unavailable", e que este repositorio ja confundiu uma
            # vez com banimento de IP (CLAUDE.md, contabilidade de proxy pago).
            tmp = f"{cookies_path}.{os.getpid()}.tmp"
            with open(tmp, 'w') as f:
                f.write(cookies_env)
            os.replace(tmp, cookies_path)
            if os.path.exists(cookies_path):
                 # Never print file CONTENT here: with a headerless cookies
                 # blob this would leak live session cookies to logs.
                 print(f"   Debug: Cookies file created. Size: {os.path.getsize(cookies_path)} bytes")
        except Exception as e:
            print(f"⚠️ Failed to write cookies file: {e}")
            cookies_path = None
    else:
        # Sem a variavel, ainda pode haver o ARQUIVO -- e ate 22-set-2026 o
        # download nao olhava, enquanto o `quality_probe.py` sempre olhou. Na
        # mesma maquina, com a mesma URL, o probe achava os cookies e o
        # download falhava com "sign in to confirm you're not a bot".
        #
        # A variavel guarda o CONTEUDO do cookies.txt, dezenas de linhas dentro
        # do `.env`: e o mecanismo de um deploy em nuvem, onde segredo se
        # entrega por ambiente. Num `docker compose` com o repositorio montado
        # em `/app`, largar o arquivo na pasta e o mecanismo natural.
        achado = sources.jar_em_disco(url)
        if achado:
            cookies_path = achado
            print(f"🍪 {cookies_var} nao esta no ambiente, mas achei "
                  f"{os.path.basename(achado)} na pasta do projeto.")
        else:
            cookies_path = None
            # Sem jar NAO e um aviso de falha: e o caminho normal de quem so
            # colou um link. O que muda e a lista de clientes (`yt_clients`),
            # e dizer qual foi escolhida e o que torna o log legivel quando
            # ela precisar mudar de novo.
            from yt_clients import clients_for
            print(f"🔓 Sem cookies ({cookies_var} nao esta no .env e nao ha "
                  f"jar na pasta): usando os clientes anonimos do yt-dlp "
                  f"({', '.join(clients_for(False))}).")
    
    # Optional HTTP proxy. Set PROXY_URL to route downloads through it; unset
    # (self-host) goes direct as before.
    _proxy = os.environ.get("PROXY_URL", "").strip() or None
    if _proxy:
        print("🌐 Using proxy for download.")

    # Flat-rate static ISP proxies (STATIC_PROXY_URLS, comma-separated), tried
    # BEFORE the per-GB proxy: dedicated IPs with unlimited traffic, so their
    # bandwidth costs nothing per job and carries no 720p cost cap. Rotated per
    # job to spread load (and YouTube's attention) across the pool. PROXY_URL
    # stays the paid last resort — with STATIC_PROXY_URLS unset the behavior is
    # byte-identical to before.
    _statics = [p.strip() for p in
                os.environ.get("STATIC_PROXY_URLS", "").split(",") if p.strip()]
    if _statics:
        import random as _random
        k = _random.randrange(len(_statics))
        _statics = _statics[k:] + _statics[:k]
        print(f"🌐 {len(_statics)} static ISP proxies configured.")

    # Two download strategies, tried in order so a break in the HD path degrades
    # gracefully instead of failing the whole job: an HD attempt first, then a
    # conservative fallback (also the only strategy for self-host).
    _bgutil_http = os.environ.get("BGUTIL_BASE_URL", "").strip()
    _bgutil_script = os.environ.get("BGUTIL_SCRIPT_PATH", "").strip()
    # Client lists live in yt_clients.py (shared with the duration probe):
    # explicit `default,mweb` because the authed defaults alone return
    # "Video unavailable" on a share of videos, from every IP, and that was
    # what fed the per-GB proxy (6-sep-2026, verified in the prod container).
    #
    # A lista depende de haver cookies NESTA tentativa, e nao da instalacao
    # (22-set-2026). Ate aqui `default,mweb` valia para todas -- inclusive
    # para o self-host sem conta nenhuma, que e a maioria de quem cola um
    # link no painel --, e sem cookies nao sobra nesse trio um cliente que o
    # YouTube ainda sirva: os tres respondem LOGIN_REQUIRED e o job morre com
    # "sign in to confirm you're not a bot". O porque de cada lista esta no
    # docstring do `yt_clients`.
    from yt_clients import args_da_tentativa, hd_extractor_args

    def _args_da_tentativa(label, envia_cookies):
        return args_da_tentativa(label, envia_cookies, bool(cookies_path),
                                 _bgutil_http, _bgutil_script)

    # Para o PLANO: ha caminho HD para o estado de cookies desta instalacao?
    hd_args = hd_extractor_args(_bgutil_http, _bgutil_script,
                                cookies=bool(cookies_path))

    # Cap at 720p ONLY when the bytes actually go through the PER-GB paid proxy
    # — that cap exists to control bandwidth cost, and the direct attempt and
    # the flat-rate static proxies have none.
    #
    # This is per-attempt on purpose. Deciding it once from `_proxy` capped the
    # DIRECT attempt too, so with DIRECT_FIRST=1 (which serves most downloads)
    # every YouTube source arrived at 720p and, since the reframe inherits the
    # source height, 80% of delivered clips came out 406x720 (audited 25-jul-2026).
    def _hd_fmt_for(capped):
        if capped:
            return ('bestvideo[vcodec^=avc1][height<=720][ext=mp4]+bestaudio[ext=m4a]/'
                    'bestvideo[vcodec^=avc1][height<=720]+bestaudio/'
                    'best[height<=720][ext=mp4]/best[height<=720]/best')
        return ('bestvideo[vcodec^=avc1][height<=1080][ext=mp4]+bestaudio[ext=m4a]/'
                'bestvideo[vcodec^=avc1][height<=1080]+bestaudio/'
                'best[height<=1080][ext=mp4]/best[ext=mp4]/best')

    def _base_opts(extractor_args, proxy, cookies=True):
        return {
            'quiet': False, 'verbose': True, 'no_warnings': False,
            'cookiefile': cookies_path if (cookies and cookies_path) else None,
            'proxy': proxy, 'socket_timeout': 30, 'retries': 10, 'fragment_retries': 10,
            'nocheckcertificate': True, 'cachedir': False,
            'extractor_args': extractor_args,
            'http_headers': {
                'User-Agent': (
                    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                    'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
                ),
            },
        }

    # Wire bytes actually pulled through the (paid) proxy, summed across
    # fragments/streams. Reported to app.py via the PROXY_BYTES= line below.
    _dl_bytes = {"total": 0, "partial": 0}
    # O titulo da tentativa em curso, para o aviso do audio (`ao_audio`).
    _tentativa = {"titulo": None}

    def _progress_hook(d):
        if d.get('status') == 'downloading':
            # Bytes of a fragment still in flight: a failed attempt has
            # already paid for these even though 'finished' never fires.
            _dl_bytes["partial"] = int(d.get('downloaded_bytes') or 0)
        elif d.get('status') == 'finished':
            _dl_bytes["partial"] = 0
            _dl_bytes["total"] += int(d.get('total_bytes')
                                      or d.get('total_bytes_estimate')
                                      or d.get('downloaded_bytes') or 0)
            if ao_audio is not None:
                ao_audio(d, _tentativa["titulo"])

    def _baixar_pela_extracao(ydl, info):
        """Baixa pelo que a extracao ja respondeu, sem perguntar ao site de novo.

        Ate 24-set-2026 a segunda instancia fazia `ydl.download([url])`, que
        EXTRAI TUDO OUTRA VEZ: pagina, cliente do player, provedores de PO
        token. No log de 165 s foram ~3,5 s entre o titulo e o primeiro byte do
        audio -- e, com o audio primeiro, e esse o tempo que a transcricao
        espera para comecar.

        E o caminho do `--load-info-json` do proprio yt-dlp
        (`YoutubeDL.download_with_info_file`): `sanitize_info` tira do dict o
        que a primeira escolha de formato deixou nele (`requested_formats`
        velho faria baixar a escolha ERRADA se a nova caisse num formato
        unico), e `process_ie_result` escolhe e baixa a partir da lista de
        formatos. As URLs de midia ja sairam prontas da extracao.

        Qualquer falha aqui extrai de novo -- o caminho de antes, que e tambem
        o que o `download_with_info_file` faz quando o reaproveitamento cai.
        """
        try:
            ydl.process_ie_result(ydl.sanitize_info(info, remove_private_keys=True),
                                  download=True)
            return
        except Exception as e:
            print(f"   ⚠️ Baixar pela extracao ja feita falhou ({str(e)[:160]}); "
                  f"extraindo de novo.")
        # O que a tentativa que caiu ja puxou pelo proxy esta pago.
        _dl_bytes["total"] += _dl_bytes["partial"]
        _dl_bytes["partial"] = 0
        ydl.download([url])

    def _attempt(extractor_args, fmt, proxy, cookies=True):
        _dl_bytes["total"] = 0
        _dl_bytes["partial"] = 0
        # O mesmo seletor ja na extracao: a escolha que ela deixa no `info` e a
        # que o download vai refazer, entao nao sobra campo de outra escolha.
        with yt_dlp.YoutubeDL({**_base_opts(extractor_args, proxy, cookies),
                               'format': fmt}) as ydl:
            info = ydl.extract_info(url, download=False)
        sanitized = sanitize_filename(info.get('title', 'youtube_video'))
        _tentativa["titulo"] = sanitized
        expected = os.path.join(output_dir, f'{sanitized}.mp4')
        if os.path.exists(expected):
            os.remove(expected)
        dl_opts = {
            **_base_opts(extractor_args, proxy, cookies),
            'format': fmt,
            'outtmpl': os.path.join(output_dir, f'{sanitized}.%(ext)s'),
            'merge_output_format': 'mp4', 'overwrites': True,
            'progress_hooks': [_progress_hook],
        }
        with yt_dlp.YoutubeDL(dl_opts) as ydl:
            _baixar_pela_extracao(ydl, info)
        return sanitized

    # DIRECT_FIRST=1: try the server's own IP before spending proxy bandwidth.
    # Needs cookies + a PO-token provider — without both, YouTube flags the
    # datacenter IP after the first request (verified in prod, 21-jul-2026).
    _direct_first = (os.environ.get("DIRECT_FIRST", "").strip() == "1"
                     and (_proxy or _statics) and hd_args and cookies_path)

    # A fallback attempt runs anonymously when an HD attempt (with cookies)
    # already failed on the same route: the account cookies are what narrows
    # yt-dlp to the clients that die with "Video unavailable", and the
    # anonymous defaults were measured at 1080p on the same static IP. With
    # no HD path at all (self-host without a PO token provider) the fallback
    # is the only attempt, so it keeps the cookies the operator configured.
    # Every attempt asks for the same 1080p spec: the fallback used to ask
    # for `best[ext=mp4]/best`, the best single-file format, which on
    # YouTube is the 360p progressive one even with 1080p streams listed.
    attempts = []
    for label, capped, proxy in plan_download_attempts(
            _direct_first, _statics, _proxy, bool(hd_args),
            youtube=is_youtube_url(url)):
        envia_cookies = not (label.startswith('fallback') and hd_args)
        fmt = _hd_fmt_for(capped)
        if ao_audio is not None:
            # O mesmo par de formatos, baixado na ordem inversa: o audio chega
            # primeiro e a transcricao comeca enquanto o video baixa.
            fmt = audio_primeiro.audio_antes(fmt)
        attempts.append((label, _args_da_tentativa(label, envia_cookies),
                         fmt, proxy, envia_cookies))
    if not is_youtube_url(url):
        print("🌐 Direct file URL: downloading from the server's own IP (no proxy).")

    sanitized_title = None
    last_err = None
    used_proxy = False
    # Every attempt, with its bytes and failure text: printed as PROXY_ROUTE=
    # below so app.py can keep a durable trail of WHY a job reached the paid
    # proxy (the container log rotates within the hour; see cloud/proxy_ledger).
    attempt_log = []
    for label, ea, fmt, proxy, cookies in attempts:
        # A 403 on the media fetch is usually transient: the googlevideo URL is
        # bound to the IP that extracted it, and the residential proxy rotates
        # its exit IP between requests. Retrying re-extracts and usually lands
        # on a consistent IP (3 of 62 downloads hit this on 22-jul-2026).
        for retry in range(2):
            try:
                print(f"📥 Download attempt: {label}" + (f" (retry {retry})" if retry else ""))
                sanitized_title = _attempt(ea, fmt, proxy, cookies)
                # Only bytes through the PER-GB proxy cost money; direct and
                # the flat-rate static proxies are free bandwidth for the
                # monthly counter's purposes.
                used_proxy = proxy is not None and proxy == _proxy
                attempt_log.append({"label": label, "ok": True,
                                    "bytes": _dl_bytes["total"] + _dl_bytes["partial"],
                                    "paid": used_proxy})
                print(f"✅ Download succeeded ({label}).")
                break
            except Exception as e:
                last_err = e
                attempt_log.append({"label": label, "ok": False,
                                    "bytes": _dl_bytes["total"] + _dl_bytes["partial"],
                                    "paid": proxy is not None and proxy == _proxy,
                                    "error": str(e)[:300]})
                print(f"⚠️  Download attempt '{label}' failed: {str(e)[:200]}")
                retryable = '403' in str(e) or 'Forbidden' in str(e)
                if not retryable or retry == 1:
                    break
                time.sleep(3)
        if sanitized_title is not None:
            break

    if sanitized_title is None:
        import sys
        error_msg = f"""
❌ ================================================================= ❌
❌ FATAL ERROR: DOWNLOAD FAILED — {source_label(url)} (all strategies)
❌ ================================================================= ❌
REASON: the source blocked the request or the download tooling is out of date.
👇 SOLUTION FOR USER: download the video manually and use the 'Upload Video' tab.
Technical Details: {str(last_err)}
"""
        print(error_msg, file=sys.stdout)
        print(error_msg, file=sys.stderr)
        sys.stdout.flush(); sys.stderr.flush()
        time.sleep(0.5)
        raise last_err

    downloaded_file = os.path.join(output_dir, f'{sanitized_title}.mp4')
    if not os.path.exists(downloaded_file):
        for f in os.listdir(output_dir):
            if f.startswith(sanitized_title) and f.endswith('.mp4'):
                downloaded_file = os.path.join(output_dir, f)
                break

    # Paid bytes across EVERY attempt that used the per-GB proxy, failed ones
    # included: a paid attempt that died after three 10 MB fragments was
    # billed for them even though a later attempt won.
    paid_bytes = sum(int(a.get("bytes") or 0) for a in attempt_log if a.get("paid"))
    print("PROXY_ROUTE=" + json.dumps({
        "winner": attempt_log[-1]["label"] if attempt_log and attempt_log[-1].get("ok") else None,
        "paid_bytes": paid_bytes,
        "attempts": attempt_log,
    }, ensure_ascii=False))
    if paid_bytes:
        # Machine-parseable marker consumed by app.py's log reader for the
        # monthly proxy-bandwidth counter. Not shown to clients (log filter).
        print(f"PROXY_BYTES={paid_bytes}")
    print(f"✅ Video downloaded in {time.time() - step_start_time:.2f}s: {downloaded_file}")
    return downloaded_file, sanitized_title

def finalize_clip_passthrough(input_video, final_output_video):
    """Keep the clip's native framing (for horizontal/16:9 output).

    The input is the freshly encoded cut, so a stream-copy remux is enough to
    add +faststart — re-encoding here would only cost time and quality.
    """
    if os.path.exists(final_output_video):
        os.remove(final_output_video)
    print(f"🎬 Passthrough (native framing): {input_video}")
    cmd = [
        'ffmpeg', '-y', '-i', input_video,
        '-c', 'copy', *METADATA_SCRUB, '-movflags', '+faststart',
        final_output_video,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=1800)
    print(f"✅ Clip saved to {final_output_video}")
    return True


def parte_sem_reenquadrar(clip_temp_path, clip_final_path, output_format="auto"):
    """A reserva de uma parte de serie que falhou duas vezes no render de
    sempre (7.6): o quadro inteiro sobre o fundo desfocado, sem detector nem
    TransNetV2 -- so ffmpeg.

    Numa serie, um corte que falha e um BURACO: a Parte 4 sai e a 3 nao
    existe. O reenquadramento inteligente depende de muita coisa (placa,
    modelos, a sonda do NVENC), e a falha que sobra depois da segunda tentativa
    quase sempre e dele. Uma parte sem enquadramento inteligente e melhor que
    uma parte que falta.
    """
    if output_format == "horizontal":
        return finalize_clip_passthrough(clip_temp_path, clip_final_path)
    import ffmpeg_utils as _ff
    out_w, out_h = (1080, 1080) if output_format == "square" else (1080, 1920)
    grafo = (f"[0:v]split=2[a][b];[a]{_ff.fundo_desfocado(out_w, out_h, 12)}[fundo];"
             f"[b]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease,"
             f"scale=trunc(iw/2)*2:trunc(ih/2)*2[frente];"
             f"[fundo][frente]overlay=(W-w)/2:(H-h)/2,setsar=1[v]")
    cmd = ['ffmpeg', '-y', '-i', clip_temp_path, '-filter_complex', grafo,
           '-map', '[v]', '-map', '0:a?', *video_encode_args(QUALITY),
           *audio_encode_args(), *METADATA_SCRUB, '-movflags', '+faststart',
           clip_final_path]
    result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            timeout=1800)
    if result.returncode != 0 or not os.path.exists(clip_final_path):
        err = (result.stderr or b"").decode(errors="ignore")[-400:]
        raise RuntimeError(f"ffmpeg nao montou a parte sem reenquadrar: {err}")
    return True


def cortes_da_serie(spec, duration, transcript, titulo_do_video, output_dir=None):
    """Os `shorts` de uma serie em partes (7.6), no lugar da deteccao.

    **Numa retomada, as partes sao as que ja estavam no metadata**, e nao
    recalculadas: a transcricao pode ter sido refeita (o checkpoint e apagado
    no fim de um job, e nem todo reinicio acha um), e uma fronteira que se
    mexe meio segundo entre as partes prontas e as refeitas daria um trecho
    repetido ou um buraco na costura.
    """
    if output_dir:
        import glob
        for caminho in glob.glob(os.path.join(output_dir, "*_metadata.json")):
            try:
                with open(caminho, encoding="utf-8") as f:
                    anterior = json.load(f)
            except (OSError, ValueError):
                continue
            partes_de_antes = (anterior or {}).get("shorts") or []
            if (((anterior or {}).get("serie") or {}).get("id") == spec.get("id")
                    and partes_de_antes
                    and all((c.get("serie") or {}).get("id") == spec.get("id")
                            for c in partes_de_antes)):
                print(f"♻️ Serie: as mesmas {len(partes_de_antes)} partes da primeira vez.")
                return {"shorts": partes_de_antes, "serie": anterior["serie"]}
    n = series.quantas_partes(duration, spec)
    if n <= 0:
        raise RuntimeError(
            "O trecho escolhido para a serie fica fora do video: confira o comeco e o fim.")
    if n > series.MAX_PARTES:
        raise RuntimeError(
            f"Esta serie teria {n} partes, e o limite e {series.MAX_PARTES}. "
            f"Escolha partes mais longas ou um trecho menor do video.")
    shorts = series.cortes(spec, duration, transcript, titulo_do_video)
    if shorts:
        tamanhos = [c["end"] - c["start"] for c in shorts]
        print(f"🧩 Serie: {len(shorts)} partes de {min(tamanhos):.0f}s a "
              f"{max(tamanhos):.0f}s, cortadas nas pausas da fala.")
    job_metrics.fact("serie_partes", len(shorts))
    return {"shorts": shorts, "serie": series.resumo(spec, shorts, titulo_do_video)}


def auto_caption_clip(clip_path, transcript, clip_start, clip_end, split_ranges=None,
                      emojis=None):
    """Burn the default caption style onto a finished clip.

    ``split_ranges``: (start, end) stretches, in clip seconds, rendered with
    the SPLIT layout; captions there sit on the seam between the two speakers
    instead of the bottom. None reads the render's own sidecar next to
    ``clip_path`` (layout_ranges), which is where recut hands it over.

    Captions are mandatory for short-form to land, but they were opt-in behind a
    modal and only 9% of delivered clips ever got them (prod audit, 25-jul-2026).
    So every clip now ships captioned by default.

    The captioned file is written ALONGSIDE the clip as
    ``subtitled_<ts>_<clip>.mp4`` — the same convention /api/subtitle uses — so
    the untouched original stays on disk and re-styling from the modal replaces
    the captions instead of burning a second layer over them.

    Returns the captioned path, or None when captions were skipped (silent
    video, no words in range, AUTO_CAPTIONS=0, or any failure — a caption
    problem must never cost the user the clip they already paid for).

    ``emojis`` (7.2): os emojis sugeridos por cima da legenda, na mesma
    passada. None segue o job (`emojis.ligado_no_job`); o servidor, que
    requeima a legenda depois de um gancho ou de um recorte, manda o que o
    metadata do corte diz. Qualquer falha deles e a legenda sem emoji.
    """
    if os.environ.get("AUTO_CAPTIONS", "1").strip() == "0":
        return None
    if not transcript or not transcript.get('segments'):
        return None  # silent video: nothing to caption
    try:
        import subtitles as _subs
        style = _subs.AUTO_CAPTION_STYLE
        output_dir = os.path.dirname(clip_path)
        stem = os.path.basename(clip_path)
        generation_id = int(time.time())
        # The output name MUST stay exactly "subtitled_<ts>_<clip filename>":
        # the modal's walk-back and _canonical_clip_file both reconstruct the
        # clean original from it, so trimming the stem here would orphan the
        # pair. Length is bounded upstream instead, by MAX_TITLE_BYTES at
        # download time. A legacy clip whose name predates that budget can still
        # overflow — that raises OSError 36, which the except below turns into
        # "ship the clip uncaptioned" rather than a broken filename.
        # The .ass path is interpolated INTO an ffmpeg filter string
        # (-vf ass='...'), where a literal apostrophe closes the quote and
        # breaks the filter. Titles carry apostrophes constantly in English
        # ("Earth's", "Don't"), so this name must stay free of the clip stem —
        # which is exactly why /api/subtitle has always used a neutral
        # "subs_<i>_<ts>.ass". Deriving it from the stem silently cost captions
        # on every apostrophe title until 29-jul-2026.
        #
        # The OUTPUT name still carries the stem, and must: the modal's
        # walk-back and _canonical_clip_file reconstruct the clean original
        # from it. That one is only ever passed as an argv element, never
        # inside a filter string, so quoting never applies to it.
        # Unique per clip, not just per second: clips render in parallel
        # (CLIP_WORKERS), so a bare timestamp would collide and let one clip
        # burn another's captions.
        ass_path = os.path.join(
            output_dir, f"autosubs_{generation_id}_{uuid.uuid4().hex[:8]}.ass")
        out_path = os.path.join(output_dir, f"subtitled_{generation_id}_{stem}")

        if split_ranges is None:
            import layout_ranges as _layouts
            split_ranges = _layouts.split_ranges(_layouts.read(clip_path))
        estilo = dict(
            max_chars=style["max_chars"], max_duration=style["max_duration"],
            alignment=style["alignment"], fontsize=style["font_size"],
            font_name=style["font_name"], font_color=style["font_color"],
            border_color=style["border_color"], border_width=style["border_width"],
            highlight_color=style["highlight_color"], effect=style["effect"],
            base_opacity=style["base_opacity"], uppercase=style["uppercase"])
        # O template que a receita do canal escolheu (etapa 7.5): o documento
        # manda no estilo inteiro, como no /api/subtitle. Ilegivel, vale o de
        # sempre -- nunca custa a legenda.
        import template as _template
        do_template = _template.kwargs_do_arquivo(
            os.environ.get(_template.VARIAVEL_DO_JOB))
        if do_template:
            estilo.update(do_template)
        if not _subs.generate_ass(
                transcript, clip_start, clip_end, ass_path,
                split_ranges=split_ranges, **estilo):
            print("   ℹ️ No words in range — clip ships without captions.")
            return None

        import shutil
        import emojis as _emojis
        if emojis is None:
            emojis = _emojis.ligado_no_job()
        sobreposicoes, temporaria = [], None
        if emojis:
            sobreposicoes, temporaria = _emojis.montar(
                clip_path, transcript, clip_start, clip_end,
                {**estilo, "split_ranges": split_ranges}, output_dir)
        try:
            _subs.burn_subtitles(
                clip_path, ass_path, out_path,
                alignment=estilo["alignment"], fontsize=estilo["fontsize"],
                font_name=estilo["font_name"], font_color=estilo["font_color"],
                border_color=estilo["border_color"], border_width=estilo["border_width"],
                sobreposicoes=sobreposicoes)
        finally:
            if temporaria:
                shutil.rmtree(temporaria, ignore_errors=True)
        print(f"   💬 Captions burned: {os.path.basename(out_path)}")
        return out_path
    except Exception as e:
        print(f"   ⚠️ Auto-captions failed ({type(e).__name__}: {e}) — "
              f"delivering the clip without them.")
        return None


def auto_hook_clip(clip_path, clip, seconds=None, style=None):
    """Burn the clip's Gemini hook text as a DERIVED file (AUTO_HOOK=1).

    Writes ``hooked_<ts>_<clip filename>`` next to the canonical clip, exactly
    like captions write ``subtitled_<ts>_...``: the canonical stays clean, so
    the hook can later be replaced or removed by walking the prefix back
    (app.py `_strip_burned_hook`). Captions are then burned ON TOP of the
    hooked file, keeping the "captions are always the last layer" invariant.

    ``seconds`` e ``style`` vem da serie em partes (7.6), cujo "Parte N" usa
    este mesmo caminho: com eles, o documento da serie manda, e nao o ambiente
    -- que nao sobrevive a retomada do job. ``seconds=0`` e o video inteiro.

    Returns (hooked_path, hook_config), or None when skipped or failed — a
    hook problem must never cost the user the clip itself (same fail-open
    contract as auto_caption_clip)."""
    text = (clip.get('viral_hook_text') or '').strip()
    if not text:
        return None
    style = style or os.environ.get("AUTO_HOOK_STYLE", "classic")
    if seconds is None:
        try:
            seconds = float(os.environ.get("AUTO_HOOK_SECONDS", "5"))
        except ValueError:
            seconds = 5.0
    try:
        from hooks import add_hook_to_video, HOOK_STYLES
        if style not in HOOK_STYLES:
            style = "classic"
        output_dir = os.path.dirname(clip_path)
        out_path = os.path.join(
            output_dir, f"hooked_{int(time.time())}_{os.path.basename(clip_path)}")
        add_hook_to_video(clip_path, text, out_path, position="top",
                          duration=seconds or None, style=style)
        print(f"   🪝 Hook burned ({style}, "
              f"{f'{seconds:g}s' if seconds else 'o video inteiro'}): {text}")
        return out_path, {"text": text, "style": style, "position": "top",
                          "duration_seconds": seconds or None}
    except Exception as e:
        print(f"   ⚠️ Auto-hook failed ({type(e).__name__}: {e}) — "
              f"delivering the clip without it.")
        return None


def render_clip(input_video, final_output_video, output_format="auto",
                force_strategy=None, crop_overrides=None):
    """Route a cut clip through the right renderer for the chosen output format.
    vertical/auto -> 9:16 reframe, square -> 1:1 reframe, horizontal -> keep.
    ``force_strategy`` (e.g. 'WIDE'/'TRACK') pins every scene's layout — the
    clip editor's whole-clip framing override. ``crop_overrides`` positions
    individual scenes by hand (the per-scene reframing editor) and wins over
    ``force_strategy`` for the scenes it names."""
    if output_format == "horizontal":
        return finalize_clip_passthrough(input_video, final_output_video)
    aspect = 1.0 if output_format == "square" else ASPECT_RATIO
    return process_video_to_vertical(input_video, final_output_video, aspect_ratio=aspect,
                                     force_strategy=force_strategy,
                                     crop_overrides=crop_overrides)


# Watermark geometry, as fractions of the clip width/height.
#
# Vertical placement is the whole point: the top and bottom strips of a 9:16
# clip are either black bars or blurred filler (GENERAL layout), so a mark up
# there is cropped away without touching a single pixel of real footage. At 40%
# of the height it sits inside the content band — a 16:9 source letterboxed
# into 9:16 spans roughly 34%-66% — so removing the mark means cutting into the
# picture. Left-aligned, like OpusClip's.
WATERMARK_WIDTH_RATIO = 0.30
WATERMARK_MARGIN_RATIO = 0.05
WATERMARK_Y_RATIO = 0.40
WATERMARK_OPACITY = 0.85


def apply_watermark(video_path):
    """Burn the OpenShorts watermark into a finished clip (free plan).

    One re-encode pass on the final file so every output format (TRACK,
    GENERAL, horizontal passthrough) gets the mark, and later subtitle/hook
    re-encodes keep it — they re-encode the already-marked pixels.
    """
    logo_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "assets", "watermark.png")
    if not os.path.exists(logo_path):
        print(f"   ⚠️ Watermark asset missing ({logo_path}); clip kept unmarked.")
        return False

    # Scale the lockup from the clip's real width: overlay can't read the other
    # input's size, and computing it here avoids the deprecated scale2ref.
    try:
        probe = subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", video_path],
            stderr=subprocess.STDOUT, timeout=60,
        ).decode().strip().split("x")
        vw, vh = int(probe[0]), int(probe[1])
    except Exception as e:
        print(f"   ⚠️ Could not probe clip for watermark ({e}); clip kept unmarked.")
        return False

    wm_w = max(80, int(vw * WATERMARK_WIDTH_RATIO))
    x = int(vw * WATERMARK_MARGIN_RATIO)
    y = int(vh * WATERMARK_Y_RATIO)
    filt = (
        f"[1:v]scale={wm_w}:-1,format=rgba,"
        f"colorchannelmixer=aa={WATERMARK_OPACITY}[wm];"
        f"[0:v][wm]overlay=x={x}:y={y}"
    )
    tmp_path = video_path + ".wm.mp4"
    cmd = ["ffmpeg", "-y", "-i", video_path, "-i", logo_path,
           "-filter_complex", filt,
           *video_encode_args(QUALITY), "-c:a", "copy", *METADATA_SCRUB,
           "-movflags", "+faststart", tmp_path]
    result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            timeout=1800)
    if result.returncode == 0 and os.path.exists(tmp_path):
        os.replace(tmp_path, video_path)
        return True
    err = (result.stderr or b"").decode(errors="ignore")[-300:]
    print(f"   ⚠️ Watermark pass failed (clip kept unmarked): {err}")
    if os.path.exists(tmp_path):
        os.remove(tmp_path)
    return False


def process_video_to_vertical(input_video, final_output_video, aspect_ratio=ASPECT_RATIO,
                              force_strategy=None, crop_overrides=None):
    """
    Core logic to reframe a horizontal video to a target aspect ratio using
    scene detection and Active Speaker Tracking (MediaPipe).
    aspect_ratio: width/height of the output (9/16 vertical, 1.0 square).
    force_strategy / crop_overrides pin layouts and scene crops by hand (v2
    engine only — the v1 loop below has no layout concept beyond its own
    classifier).
    """
    # v2 engine: analyze downscaled, render natively in ffmpeg. Any failure
    # falls back to the v1 frame loop below so a v2 edge case can't kill jobs.
    if os.environ.get("REFRAME_ENGINE", "v2").strip().lower() != "v1":
        try:
            import reframe_v2
            t0 = time.time()
            result = reframe_v2.render(input_video, final_output_video, aspect_ratio,
                                       force_strategy=force_strategy,
                                       crop_overrides=crop_overrides)
            print(f"   ⏱️ Reframe v2 total: {time.time() - t0:.1f}s")
            return result
        except Exception as e:
            # Only v2 honours hand-framed scenes and forced layouts. Falling
            # through to v1 would quietly return an automatically framed clip,
            # and the user would see their correction vanish with no reason
            # given — so surface the failure instead of discarding their input.
            if crop_overrides or force_strategy:
                raise RuntimeError(
                    f"manual framing needs the v2 reframe engine, which failed "
                    f"({type(e).__name__}: {e})") from e
            print(f"   ⚠️ Reframe v2 failed ({type(e).__name__}: {e}) — "
                  f"falling back to v1 frame loop")

    # The v1 loop stages its work next to the final file: a silent video track
    # first, then the source audio, muxed together at the end.
    stem = os.path.splitext(final_output_video)[0]
    silent_video_path = stem + ".v1video.mp4"
    audio_track_path = stem + ".v1audio.aac"
    for stale in (silent_video_path, audio_track_path, final_output_video):
        # isfile, not exists: a caller that hands us a directory should not
        # take an EACCES here, and must never have it deleted either.
        if os.path.isfile(stale):
            os.remove(stale)

    print(f"🎬 Processing clip: {input_video}")
    print("   Step 1: Detecting scenes...")
    scenes, fps = detect_scenes(input_video)
    
    if not scenes:
        # Scene detection found nothing: treat the whole video as one scene.
        print("   ❌ No scenes were detected. Using full video as one scene.")
        probe = cv2.VideoCapture(input_video)
        span = int(probe.get(cv2.CAP_PROP_FRAME_COUNT))
        probe.release()
        from scenedetect import FrameTimecode
        scenes = [(FrameTimecode(0, fps), FrameTimecode(span, fps))]

    print(f"   ✅ Found {len(scenes)} scenes.")

    print("\n   🧠 Step 2: Preparing Active Tracking...")
    original_width, original_height = get_video_resolution(input_video)
    
    # Same delivery floor as the v2 engine — a fallback render is still the clip
    # the user posts, so it must not ship sub-HD. The frame loop below already
    # resizes every cropped frame to these dims, so nothing else changes.
    from reframe_v2 import delivery_size
    OUTPUT_WIDTH, OUTPUT_HEIGHT = delivery_size(original_width, original_height,
                                                aspect_ratio)

    # Initialize Cameraman
    cameraman = SmoothedCameraman(OUTPUT_WIDTH, OUTPUT_HEIGHT, original_width, original_height, aspect_ratio=aspect_ratio)
    
    # --- New Strategy: Per-Scene Analysis ---
    print("\n   🤖 Step 3: Analyzing Scenes for Strategy (Single vs Group)...")
    scene_strategies = analyze_scenes_strategy(input_video, scenes)
    # scene_strategies is a list of 'TRACK' or 'General' corresponding to scenes
    
    print("\n   ✂️ Step 4: Processing video frames...")
    
    # Raw BGR frames stream down a pipe into ffmpeg, which encodes the silent
    # video track; the audio is muxed back in afterwards.
    encoder = subprocess.Popen(
        ['ffmpeg', '-y',
         '-f', 'rawvideo', '-pix_fmt', 'bgr24',
         '-video_size', f'{OUTPUT_WIDTH}x{OUTPUT_HEIGHT}',
         '-framerate', str(fps), '-i', 'pipe:0',
         *video_encode_args(QUALITY_FAST), '-an', silent_video_path],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    reader = cv2.VideoCapture(input_video)
    frame_total = int(reader.get(cv2.CAP_PROP_FRAME_COUNT))
    
    frame_number = 0
    current_scene_index = 0
    
    # Pre-calculate scene boundaries
    scene_boundaries = []
    for s_start, s_end in scenes:
        scene_boundaries.append((s_start.get_frames(), s_end.get_frames()))

    # Global tracker for single-person shots
    speaker_tracker = SpeakerTracker(cooldown_frames=30)

    # Per-stage wall time (server-side diagnostics; hidden from cloud logs).
    stage_seconds = {'detect': 0.0, 'write': 0.0}
    loop_started = time.time()

    with tqdm(total=frame_total, desc="   Processing", file=sys.stdout) as pbar:
        while reader.isOpened():
            ret, frame = reader.read()
            if not ret:
                break

            # Update Scene Index
            if current_scene_index < len(scene_boundaries):
                start_f, end_f = scene_boundaries[current_scene_index]
                if frame_number >= end_f and current_scene_index < len(scene_boundaries) - 1:
                    current_scene_index += 1
            
            # Determine Strategy for current frame based on scene
            current_strategy = scene_strategies[current_scene_index] if current_scene_index < len(scene_strategies) else 'TRACK'
            
            # Apply Strategy
            if current_strategy == 'GENERAL':
                # "Plano General" -> Blur Background + Fit Width
                output_frame = create_general_frame(frame, OUTPUT_WIDTH, OUTPUT_HEIGHT)
                
                # Reset cameraman/tracker so they don't drift while inactive
                cameraman.current_center_x = original_width / 2
                cameraman.target_center_x = original_width / 2
                
            else:
                # "Single Speaker" -> Track & Crop

                # Detect every Nth frame for performance (cameraman smooths in
                # between); the much heavier YOLO fallback gets its own stride.
                # Snap camera on scene change to avoid panning from previous scene position
                is_scene_start = (frame_number == scene_boundaries[current_scene_index][0])
                if is_scene_start and SCENE_CUT_RESET:
                    speaker_tracker.reset()
                    cameraman.begin_scene()

                # Always detect on a cut, whatever the stride: the new shot's
                # subject has to be found before the first frame is framed.
                if frame_number % DETECT_STRIDE == 0 or (is_scene_start and SCENE_CUT_RESET):
                    t_det = time.time()
                    candidates = detect_face_candidates(frame)
                    target_box = speaker_tracker.get_target(candidates, frame_number, original_width)
                    if target_box:
                        cameraman.update_target(target_box)
                    elif frame_number % YOLO_FALLBACK_STRIDE == 0 or (is_scene_start and SCENE_CUT_RESET):
                        person_box = detect_person_yolo(frame)
                        if person_box:
                            cameraman.update_target(person_box)
                    stage_seconds['detect'] += time.time() - t_det

                x1, y1, x2, y2 = cameraman.get_crop_box(force_snap=is_scene_start)

                # Crop
                if y2 > y1 and x2 > x1:
                    cropped = frame[y1:y2, x1:x2]
                    output_frame = cv2.resize(cropped, (OUTPUT_WIDTH, OUTPUT_HEIGHT), interpolation=cv2.INTER_LINEAR)
                else:
                    output_frame = cv2.resize(frame, (OUTPUT_WIDTH, OUTPUT_HEIGHT), interpolation=cv2.INTER_LINEAR)

            t_wr = time.time()
            encoder.stdin.write(output_frame.tobytes())
            stage_seconds['write'] += time.time() - t_wr
            frame_number += 1
            pbar.update(1)
    
    loop_total = time.time() - loop_started
    other = loop_total - stage_seconds['detect'] - stage_seconds['write']
    print(f"\n   ⏱️ Frame loop: {loop_total:.1f}s total — "
          f"detect {stage_seconds['detect']:.1f}s, "
          f"encode-wait {stage_seconds['write']:.1f}s, "
          f"decode+render {other:.1f}s ({frame_number} frames)")

    encoder.stdin.close()
    encode_log = encoder.stderr.read().decode()
    encoder.wait()
    reader.release()

    if encoder.returncode != 0:
        print("\n   ❌ FFmpeg frame processing failed.")
        print("   Stderr:", encode_log)
        return False

    print("\n   🔊 Step 5: Extracting audio...")
    try:
        subprocess.run(
            ['ffmpeg', '-y', '-i', input_video, '-vn', '-c:a', 'copy', audio_track_path],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError:
        print("\n   ❌ Audio extraction failed (maybe no audio?). Proceeding without audio.")

    print("\n   ✨ Step 6: Merging...")
    mux = ['ffmpeg', '-y', '-i', silent_video_path]
    if os.path.exists(audio_track_path):
        mux += ['-i', audio_track_path]
    mux += ['-c', 'copy', *METADATA_SCRUB, '-movflags', '+faststart', final_output_video]
    try:
        subprocess.run(mux, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        print(f"   ✅ Clip saved to {final_output_video}")
    except subprocess.CalledProcessError as e:
        print("\n   ❌ Final merge failed.")
        print("   Stderr:", e.stderr.decode())
        return False

    for leftover in (silent_video_path, audio_track_path):
        if os.path.exists(leftover):
            os.remove(leftover)

    return True

# --- Transcript checkpoint (survive a redeploy without paying twice) ---------
# A job interrupted by a container restart is re-run from its resume manifest
# (app.py) with the SAME output directory. Transcription is the slow, paid part
# of the pipeline that ran before the interruption, so the finished transcript
# is left in the job directory and picked up by the re-run instead of
# transcribing again. Same shape and same validation as --transcript.
TRANSCRIPT_CHECKPOINT = ".transcript_checkpoint.json"


def _checkpoint_source_key(input_video, duration):
    """What ties a checkpoint to ONE source. Not the path: a resumed cloud job
    re-downloads to the same name, and the CLI may be pointed at a different
    file in a directory where an earlier run died. Name plus duration is what
    both the server and a careful CLI user keep stable across the two runs."""
    return {"name": os.path.basename(input_video), "duration": round(float(duration), 1)}


def save_transcript_checkpoint(output_dir, transcript, input_video, duration):
    """Best effort: a failure here must never fail the job."""
    try:
        payload = {"source": _checkpoint_source_key(input_video, duration),
                   "transcript": transcript}
        with open(os.path.join(output_dir, TRANSCRIPT_CHECKPOINT), "w") as f:
            json.dump(payload, f)
    except Exception as e:
        print(f"⚠️ Could not save transcript checkpoint: {e}")


def load_transcript_checkpoint(output_dir, input_video, duration):
    """The transcript an interrupted run left behind for THIS source, or None.

    A checkpoint for a different source (a CLI run that died, then a new video
    processed in the same directory) is ignored, not reused."""
    path = os.path.join(output_dir, TRANSCRIPT_CHECKPOINT)
    if not os.path.isfile(path):
        return None
    try:
        with open(path) as f:
            payload = json.load(f)
        source = payload.get("source") or {}
        expected = _checkpoint_source_key(input_video, duration)
        if source.get("name") != expected["name"] \
                or abs(float(source.get("duration", -1)) - expected["duration"]) > 0.5:
            print("⏭️ Transcript checkpoint belongs to another source — ignoring it.")
            return None
        transcript = payload.get("transcript") or {}
        if not transcript.get("segments"):
            raise ValueError("checkpoint has no segments")
        return transcript
    except Exception as e:
        print(f"⚠️ Ignoring unusable transcript checkpoint ({e}).")
        return None


def clear_transcript_checkpoint(output_dir):
    try:
        os.remove(os.path.join(output_dir, TRANSCRIPT_CHECKPOINT))
    except FileNotFoundError:
        pass
    except Exception as e:
        print(f"⚠️ Could not remove transcript checkpoint: {e}")


def transcribe_video(video_path):
    print("🎙️  Transcribing video...")
    from transcribe_backends import transcribe_media

    transcript = transcribe_media(video_path)

    print(f"   Detected language '{transcript['language']}', "
          f"{len(transcript['segments'])} segments")
    for segment in transcript['segments']:
        # Print progress to keep user informed (and prevent timeouts feeling)
        print(f"   [{segment['start']:.2f}s -> {segment['end']:.2f}s] {segment['text']}")

    return transcript

def _run_gemini_stage(client, model_name, prompt, schema, provider=None):
    """One schema-enforced model call with transient-error backoff.
    Returns (parsed_dict, cost_analysis).

    With an OpenAI-compatible server configured (``llm_backend.active()``)
    the call goes there instead of Gemini and ``client`` is unused; the
    retry policy is shared because a local server has the same failure
    shapes (connection refused while the model loads, a truncated body,
    a 5xx from a busy vLLM).

    ``provider`` (um ``llm_cascade.Provider``) forca o destino desta
    tentativa: com ``base_url`` vai ao caminho compativel com OpenAI usando a
    chave daquele provedor, sem ``base_url`` vai ao Gemini. E o que permite a
    cascata reusar esta funcao como "uma tentativa", com o backoff que ela ja
    tinha, em vez de reimplementar retry por provedor. Sem ``provider``, o
    comportamento e o antigo: ``llm_backend.active()`` decide."""
    use_local = provider.base_url is not None if provider is not None else llm_backend.active()
    config = None if use_local else genai_types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=schema,
    )
    max_attempts = 3
    esperado = 0.0
    for attempt in range(1, max_attempts + 1):
        try:
            if use_local:
                if provider is not None:
                    return llm_backend.generate_json(
                        prompt, schema, model=model_name,
                        base_url_override=provider.base_url, api_key=provider.api_key(),
                        timeout=llm_cascade.timeout_para(provider),
                        extra_body=dict(provider.extra) or None)
                return llm_backend.generate_json(prompt, schema, model=model_name)
            response = client.models.generate_content(model=model_name, contents=prompt, config=config)
            # Policy blocks are deterministic — retrying only burns quota and
            # time, and the user deserves the real reason instead of a generic
            # "empty response" (prod 23-jul: PROHIBITED_CONTENT on every try).
            gemini_worker.raise_if_blocked(response)
            # Parsing lives inside the retry loop on purpose: Gemini sometimes
            # returns 200 with an empty body, which raises here rather than at
            # the call. Retrying that recovered every occurrence seen in prod
            # (22-jul-2026) — the same payload succeeds on the next attempt.
            parsed_obj = getattr(response, "parsed", None)
            if parsed_obj is not None:
                parsed = parsed_obj.model_dump() if hasattr(parsed_obj, "model_dump") else parsed_obj
            else:
                parsed = gemini_worker._parse_json_response_text(
                    gemini_worker._get_response_text(response))
            return parsed, gemini_worker._calculate_cost_analysis(response, model_name)
        except gemini_worker.GeminiBlockedError:
            raise  # deterministic policy block — never retry
        except Exception as e:
            msg = str(e)
            transient = any(tok in msg for tok in (
                '503', 'UNAVAILABLE', '429', 'RESOURCE_EXHAUSTED',
                '500', 'INTERNAL', 'overloaded', 'Deadline',
                'empty response body', 'did not contain a JSON object',
                'Failed to parse Gemini JSON response',
                # OpenAI-compatible servers: model still loading, busy, or a
                # small model that skipped a required field this time.
                'ConnectError', 'ReadTimeout', 'RemoteProtocolError', '502', '504',
                'validation error'))
            if attempt == max_attempts or not transient:
                raise
            who = (provider.label if provider is not None
                   else ("LLM server" if use_local else "Gemini"))
            # Um 429 costuma dizer quanto esperar ("try again in 20.4s"). A
            # paciencia com o provedor e a mesma de sempre (5 s + 10 s); a
            # dica so decide se ela vale a pena -- ver
            # llm_cascade.espera_antes_de_repetir.
            wait = llm_cascade.espera_antes_de_repetir(
                msg, attempt, esperado, max_attempts)
            if wait is None:
                dica = llm_cascade.espera_sugerida(msg)
                if dica is None:
                    # Ocupado sem dizer ate quando (o 503 "high demand" do
                    # Gemini), com outro provedor pronto: ver
                    # llm_cascade.erro_de_capacidade.
                    print(f"⏭️ {who} ocupado ({msg[:80]}); outro provedor "
                          f"atende agora.")
                else:
                    print(f"⏭️ {who}: o servidor pede {dica:.0f}s de espera; nao "
                          f"compensa esperar -- desistindo dele agora.")
                raise
            esperado += wait
            print(f"⚠️ {who} transient error (attempt {attempt}/{max_attempts}), retrying in {wait:.3g}s: {msg[:150]}")
            time.sleep(wait)


def _run_llm_stage(client, model_name, prompt, schema, duration_seconds=None):
    """A chamada de transcricao, atravessando a cascata de provedores gratuitos.

    `_run_gemini_stage` continua sendo **uma tentativa** contra **um**
    provedor, com o backoff que ja tinha; a cascata (`llm_cascade`) decide
    quem tenta, em que ordem e se ainda ha orcamento diario (ADR-004 e
    ADR-005). Esgotado um provedor, o proximo assume sem intervencao.

    Sem nenhum provedor da cascata configurado, cai no caminho antigo, para
    nao mudar o comportamento de quem so tem `LLM_BASE_URL` apontado para um
    servidor proprio.
    """
    if not llm_cascade.cascade(duration_seconds):
        parsed, cost = _run_gemini_stage(client, model_name, prompt, schema)
        job_metrics.add_llm(cost)
        return parsed, cost

    def _call(pr, sc, provider):
        return _run_gemini_stage(client, provider.model, pr, sc, provider=provider)

    parsed, cost = llm_cascade.run(prompt, schema, call=_call,
                                   duration_seconds=duration_seconds)
    job_metrics.add_llm(cost)
    return parsed, cost


def _run_stage_split(client, model_name, items, build_prompt, schema, key, costs, label,
                     duration_seconds=None):
    """Run a Gemini stage over ``items``; on a policy block, bisect.

    Google's prompt filter (PROHIBITED_CONTENT) fires on some COMBINATIONS of
    transcript windows that pass individually (27-aug-2026: windows 5+6 of a
    software walkthrough blocked 3/3, each alone fine, all three models).
    A block is deterministic for a given prompt, so instead of failing the
    job the batch is split in halves until the offending combination is
    isolated; a single item that still blocks is dropped with a log line.
    Returns the merged list found under ``key`` in each response."""
    if not items:
        return []
    prompt = build_prompt(items)
    try:
        parsed, cost = _run_llm_stage(client, model_name, prompt, schema,
                                      duration_seconds=duration_seconds)
        if cost:
            costs.append(cost)
        return list(parsed.get(key) or [])
    except gemini_worker.GeminiBlockedError as e:
        if len(items) == 1:
            print(f"   🚫 {label}: Gemini blocked window {items[0].get('id')} on its own; skipping it ({e})")
            return []
        mid = len(items) // 2
        print(f"   🚫 {label}: Gemini blocked a batch of {len(items)}; retrying as {mid} + {len(items) - mid}")
        return (_run_stage_split(client, model_name, items[:mid], build_prompt, schema, key, costs,
                                 label, duration_seconds=duration_seconds)
                + _run_stage_split(client, model_name, items[mid:], build_prompt, schema, key, costs,
                                   label, duration_seconds=duration_seconds))


def score_batch_size(duration_seconds=None):
    """Janelas de transcricao por chamada de score.

    ``LLM_SCORE_BATCH`` manda, se estiver setado. Sem ela, quem decide e o
    **contexto do primeiro provedor da cascata** para esta fonte, nao um
    booleano global: 8 no Gemini (1M), 6 em Groq e Cerebras (128k), 3 no
    Ollama (8k, onde um prompt truncado pontua lixo em silencio). Com a
    cascata vazia, cai na regra antiga do upstream.
    """
    raw = os.environ.get("LLM_SCORE_BATCH", "").strip()
    if raw:
        try:
            return max(1, int(raw))
        except ValueError:
            pass
    if llm_cascade.cascade(duration_seconds):
        return llm_cascade.batch_size_for(duration_seconds)
    return 3 if llm_backend.active() else 8


def get_viral_clips(transcript_result, video_duration, audio_path=None):
    """Two-pass clip selection: score transcript windows, then detail the best.

    Windowing gives even coverage on long videos (a single call over the whole
    transcript clusters picks near the start), and the cheap scoring pass keeps
    the expensive detail reasoning focused on the shortlist. Cuts are snapped to
    word boundaries so clips don't start/end mid-word.
    """
    language = str(transcript_result.get('language') or 'unknown')
    chain = llm_cascade.cascade(video_duration)
    if chain:
        # Cascata de provedores gratuitos (ADR-005): a ordem ja veio resolvida
        # pela duracao da fonte. O cliente do Gemini so e construido se houver
        # chave -- uma cascata de Groq + Ollama nao precisa de nenhuma, e era
        # aqui que o caminho antigo abortava exigindo GEMINI_API_KEY.
        gemini_key = os.getenv("GEMINI_API_KEY")
        client = genai.Client(api_key=gemini_key) if gemini_key else None
        model_name = chain[0].model
        ordem = " → ".join(f"{p.label}" for p in chain)
        print(f"\U0001f916  Analyzing with a cascata: {ordem} (2-pass: score → detail)...")
        if any(p.trains_on_data for p in chain):
            # Alerta de privacidade do Plano Tecnico, secao 3: o free tier do
            # Google treina com o que recebe fora da UE/UK/EEA, Brasil incluido.
            treina = ", ".join(p.label for p in chain if p.trains_on_data)
            print(f"   \u26a0\ufe0f  {treina}: free tier usa o conteudo enviado para treino.")
    elif llm_backend.active():
        # Self-hosted text model: no Google key needed for this stage.
        client = None
        model_name = llm_backend.model_name()
        print(f"\U0001f916  Analyzing with local LLM at {llm_backend.base_url()} (2-pass: score → detail)...")
    else:
        print("\U0001f916  Analyzing with Gemini (2-pass: score → detail)...")
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            print("❌ Error: nenhum provedor de LLM configurado. Defina ao menos uma "
                  "chave gratuita (GROQ_API_KEY, GEMINI_API_KEY, NVIDIA_API_KEY, "
                  "MISTRAL_API_KEY, OPENROUTER_API_KEY... -- a lista esta no "
                  ".env.example), suba um Ollama local, ou aponte LLM_BASE_URL "
                  "para um servidor compativel com OpenAI.")
            return None
        client = genai.Client(api_key=api_key)
        model_name = os.environ.get("GEMINI_MODEL") or 'gemini-3.1-flash-lite'
    print(f"\U0001f916  Model: {model_name} | language: {language}")

    # Full word list — ground truth for snapping cut points.
    words = []
    for segment in transcript_result['segments']:
        for word in segment.get('words', []):
            words.append({'w': word['word'], 's': word['start'], 'e': word['end']})

    try:
        # Scoring windows must be able to CONTAIN a max-length clip (the detail
        # prompt keeps clips inside their candidate window), so scale them with
        # the requested band — a user asking for 60-90s clips on the default
        # 90s windows would get clips squeezed against the window walls.
        min_secs, max_secs = clip_duration_bounds()
        windows = build_transcript_windows(
            transcript_result, video_duration,
            window_seconds=max(90, int(max_secs * 1.5)))
        print(f"   Built {len(windows)} scoring window(s).")

        # Pre-filtro heuristico (ADR-004). Corta por ORCAMENTO, nao por
        # qualidade: num video curto, onde tudo cabe no teto diario de tokens,
        # ele devolve a lista inteira e nao faz nada. Numa live de 4h, que
        # sozinha consome 60-75% do teto do Groq, ele escolhe as que cabem.
        _envelope = prefilter.envelope_from_wav(audio_path) if audio_path else None
        windows = prefilter.apply(windows, words, chain=chain, envelope=_envelope)
        costs = []

        # --- Pass 1: score windows in batches, keep the highest-scoring ---
        scored = []
        # Local models usually run with a 4-8k context (Ollama defaults to
        # 4096 unless OLLAMA_CONTEXT_LENGTH says otherwise) and 8 windows of
        # transcript do not fit; a silently truncated prompt scores garbage.
        SCORE_BATCH = score_batch_size(video_duration)
        def _payload(ws):
            return [{"id": w["id"], "start": w["start"], "end": w["end"], "text": w["text"]} for w in ws]

        def _score_prompt(ws):
            return gemini_worker.SCORE_PROMPT_TEMPLATE.format(
                video_duration=video_duration, language=language,
                windows_json=json.dumps(_payload(ws), ensure_ascii=False))

        for b in range(0, len(windows), SCORE_BATCH):
            scored.extend(_run_stage_split(
                client, model_name, windows[b:b + SCORE_BATCH], _score_prompt,
                gemini_worker.ScoreResponse, "windows", costs, "score",
                duration_seconds=video_duration))

        # Shortlist the top windows; scale with duration so long videos surface
        # more candidates without exploding the detail call.
        scored.sort(key=lambda w: w.get("score", 0), reverse=True)
        target = max(3, min(10, int(video_duration // 90) + 2))
        by_id = {w["id"]: w for w in windows}
        shortlist = [by_id[w["id"]] for w in scored[:target] if w.get("id") in by_id]
        if not shortlist:
            shortlist = windows[:target]  # scoring returned nothing usable
        print(f"   Shortlisted {len(shortlist)} window(s) for detail.")

        # --- Pass 2: detailed clip extraction on the shortlist ---
        min_clips, max_clips = clip_count_targets(len(shortlist))

        def _detail_prompt(ws):
            # A split batch keeps the full clip-count band: a short list can
            # still hold the best clips, and the model returns fewer anyway.
            return gemini_worker.DETAIL_PROMPT_TEMPLATE.format(
                video_duration=video_duration, language=language,
                min_clips=min_clips, max_clips=max_clips,
                min_secs=min_secs, max_secs=max_secs,
                windows_json=json.dumps(_payload(ws), ensure_ascii=False))

        shorts = _run_stage_split(client, model_name, shortlist, _detail_prompt,
                                  gemini_worker.DetailResponse, "shorts", costs, "detail",
                                  duration_seconds=video_duration)
        if len(shorts) > max_clips:
            # By score, never by position: the results arrive in transcript
            # order, so slicing kept the earliest clips and silently dropped
            # the back half of the video. See trim_to_best.
            dropped = len(shorts) - max_clips
            shorts = trim_to_best(shorts, max_clips)
            print(f"   Kept the {max_clips} best-scoring clip(s) of "
                  f"{max_clips + dropped}.")
        # Snap each proposed clip onto real word boundaries (+ a bit of silence).
        for s in shorts:
            ns, ne = snap_clip_to_words(s.get("start", 0), s.get("end", 0), words, video_duration,
                                        min_duration=min_secs, max_duration=max_secs)
            s["start"], s["end"] = ns, ne

        # Aggregate cost across both passes.
        cost_analysis = None
        if costs:
            # O modelo de QUEM RESPONDEU, e nao o primeiro da cascata
            # (22-set-2026): com o Groq em 404 o log dizia "llama-3.3-70b"
            # enquanto as tres respostas vinham do Gemini.
            respondeu = ", ".join(sorted({c.get("model") or model_name for c in costs}))
            cost_analysis = {
                "input_tokens": sum(c.get("input_tokens", 0) for c in costs),
                "output_tokens": sum(c.get("output_tokens", 0) for c in costs),
                "total_cost": sum(c.get("total_cost", 0) for c in costs),
                "model": respondeu,
            }
            print(f"\U0001f4b0 Total cost ({respondeu}, 2-pass, {len(costs)} calls): ${cost_analysis['total_cost']:.6f}")

        if not shorts:
            print("⚠️ 2-pass returned no clips.")
            return None

        result = {"shorts": shorts}
        if cost_analysis:
            result["cost_analysis"] = cost_analysis
        return result
    except gemini_worker.GeminiBlockedError as e:
        # Content-policy rejection: propagate so the job fails with the real
        # reason instead of a generic "no clips found".
        print(f"🚫 {e}")
        raise
    except Exception as e:
        print(f"❌ Gemini Error: {e}")
        return None


# --- Speech too sparse to clip by transcript -------------------------------
# The vision path used to fire only on a missing audio TRACK. A nursery-rhyme
# video or a dashcam drive has audio, so it went through transcription, came
# back as one segment ("Uh uh"), produced one scoring window and Gemini
# returned no clips — three failed jobs on 25-aug-2026, one user twice. Speech
# is ~120-160 words/min; below these floors there is nothing to clip by words.
MIN_SPEECH_WORDS_PER_MIN = float(os.environ.get("MIN_SPEECH_WORDS_PER_MIN", "5"))
MIN_SPEECH_WORDS = int(os.environ.get("MIN_SPEECH_WORDS", "8"))


def speech_is_sparse(transcript, duration):
    """True when the transcript is too thin to drive clip selection."""
    words = sum(len((seg.get("text") or "").split())
                for seg in (transcript or {}).get("segments", []))
    minutes = max(float(duration or 0) / 60.0, 1e-6)
    return words < MIN_SPEECH_WORDS or words / minutes < MIN_SPEECH_WORDS_PER_MIN


def get_visual_clips(video_path, video_duration, language="en"):
    """Clip a SILENT video by vision: Gemini watches the footage and picks the
    most engaging visual moments (no transcript). Returns the same
    {"shorts", "cost_analysis"} shape as get_viral_clips, or None."""
    print("🎥  Silent video — analyzing with Gemini vision (no transcript)...")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        if llm_backend.active():
            print("❌ This video has no usable speech, so it has to be clipped by "
                  "watching it, and that needs Gemini (a text-only LLM server "
                  "cannot see the footage). Add a GEMINI_API_KEY for silent videos.")
        else:
            print("❌ Error: GEMINI_API_KEY not found.")
        return None
    client = genai.Client(api_key=api_key)
    model_name = os.environ.get("GEMINI_MODEL") or 'gemini-3.1-flash-lite'
    print(f"🎥  Model: {model_name} | uploading {os.path.basename(video_path)}…")

    file_upload = None
    try:
        file_upload = client.files.upload(file=video_path)
        deadline = time.time() + 180
        while True:
            info = client.files.get(name=file_upload.name)
            state = str(getattr(getattr(info, "state", info), "name", "")).upper()
            if state == "ACTIVE":
                break
            if state == "FAILED":
                print("❌ Gemini could not process the video.")
                return None
            if time.time() > deadline:
                print("❌ Gemini video processing timed out.")
                return None
            time.sleep(2)

        # The vision path has no scoring windows to derive a count from, so the
        # env targets (user request) apply directly over the classic 3-15.
        def _env_int(name, default):
            try:
                return max(1, int(os.environ.get(name, "")))
            except ValueError:
                return default
        v_min_clips = _env_int("CLIP_TARGET_MIN", 3)
        v_max_clips = max(v_min_clips, _env_int("CLIP_TARGET_MAX", 15))
        v_min_secs, v_max_secs = clip_duration_bounds()
        prompt = gemini_worker.VISUAL_PROMPT_TEMPLATE.format(
            video_duration=video_duration, language=language,
            min_clips=v_min_clips, max_clips=v_max_clips,
            min_secs=v_min_secs, max_secs=v_max_secs)
        config = genai_types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=gemini_worker.VisualResponse,
        )
        response = client.models.generate_content(
            model=model_name, contents=[file_upload, prompt], config=config)
        gemini_worker.raise_if_blocked(response)
        parsed = json.loads(response.text)
        shorts = parsed.get("shorts") or []
        # Clamp to the real duration; drop anything degenerate.
        clean = []
        for s in shorts:
            s["start"] = max(0.0, float(s.get("start", 0)))
            s["end"] = min(float(video_duration), float(s.get("end", 0)))
            if s["end"] - s["start"] >= 1.0:
                clean.append(s)
        if not clean:
            print("⚠️ Vision pass returned no usable clips.")
            return None

        cost = gemini_worker._calculate_cost_analysis(response, model_name)
        if cost:
            print(f"💰 Vision cost ({model_name}): ${cost.get('total_cost', 0):.6f}")
        result = {"shorts": clean}
        if cost:
            result["cost_analysis"] = cost
        return result
    except gemini_worker.GeminiBlockedError as e:
        print(f"🚫 {e}")
        raise
    except Exception as e:
        print(f"❌ Gemini vision error: {e}")
        return None
    finally:
        if file_upload is not None:
            try:
                client.files.delete(name=file_upload.name)
            except Exception:
                pass


if __name__ == '__main__':
    linhas_inteiras.instalar()
    parser = argparse.ArgumentParser(description="AutoCrop-Vertical with Viral Clip Detection.")
    
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument('-i', '--input', type=str, help="Path to the input video file.")
    input_group.add_argument('-u', '--url', type=str, help="YouTube URL to download and process.")
    
    parser.add_argument('-o', '--output', type=str, help="Output directory or file (if processing whole video).")
    parser.add_argument('--keep-original', action='store_true', help="Keep the downloaded YouTube video.")
    parser.add_argument('--skip-analysis', action='store_true', help="Skip AI analysis and convert the whole video.")
    parser.add_argument('--format', type=str, default="auto", choices=["auto", "vertical", "horizontal", "square"],
                        help="Output aspect: vertical/auto (9:16), horizontal (keep 16:9), square (1:1).")
    parser.add_argument('--transcript', type=str,
                        help="Path to a precomputed transcript JSON (transcribe_media shape); skips transcription.")

    args = parser.parse_args()
    output_format = args.format

    script_start_time = time.time()
    job_metrics.reset()   # o diretorio e o nome-base chegam depois de resolvidos
    
    def _ensure_dir(path: str) -> str:
        """Create directory if missing and return the same path."""
        if path:
            os.makedirs(path, exist_ok=True)
        return path
    
    # 1. Get Input Video
    #
    # Camada de ingestao (Fase 1, §4): quem sabe buscar cada tipo de fonte e o
    # adapter, nao este bloco. O que sobrou aqui e a escolha do diretorio de
    # saida -- que e ergonomia de linha de comando, e por isso continua
    # diferente entre URL e arquivo local (num arquivo local, o padrao e a
    # pasta dele; numa URL, a pasta corrente).
    raw_source = args.url or args.input
    try:
        source = sources.resolve(raw_source)
    except sources.UnknownSource as e:
        print(f"❌ {e}")
        exit(1)
    source_info = source.probe(raw_source)
    print(f"🔌 Fonte: {source_info.label}")
    for _note in source_info.notes:
        print(f"   ⚠️  {_note}")

    if args.url:
        # For multi-clip runs, treat --output as an OUTPUT DIRECTORY (create it if needed).
        # For whole-video runs (--skip-analysis), --output can be a file path.
        if args.output and not args.skip_analysis:
            output_dir = _ensure_dir(args.output)
        else:
            # If output is a directory, use it; if it's a filename, use its directory; else default "."
            if args.output and os.path.isdir(args.output):
                output_dir = args.output
            elif args.output and not os.path.isdir(args.output):
                output_dir = os.path.dirname(args.output) or "."
            else:
                output_dir = "."
    else:
        if args.output and not args.skip_analysis:
            # For multi-clip runs, treat --output as an OUTPUT DIRECTORY (create it if needed).
            output_dir = _ensure_dir(args.output)
        else:
            # If output is a directory, use it; if it's a filename, use its directory; else default to input dir.
            if args.output and os.path.isdir(args.output):
                output_dir = args.output
            elif args.output and not os.path.isdir(args.output):
                output_dir = os.path.dirname(args.output) or os.path.dirname(args.input)
            else:
                output_dir = os.path.dirname(args.input)

    # Serie em partes (7.6): o documento na pasta do job diz que este video
    # vira Parte 1, 2, 3... em vez de passar pela deteccao de momentos. Lido
    # da PASTA e nao do ambiente: um job retomado depois de um reinicio volta
    # com o ambiente reconstruido do zero, e a serie viraria um job de cortes.
    serie_spec = None if args.skip_analysis else series.ler_spec(output_dir)
    if serie_spec:
        print(f"🧩 Serie em partes: cerca de "
              f"{float(serie_spec.get('duracao_parte_s') or series.ALVO_PADRAO_S):g}s "
              f"cada, na ordem, sem buraco.")
        # A live da Twitch no ar vira UM bloco gravado (bloco 1.5); numa serie,
        # do tamanho que a pessoa escolheu -- uma hora por padrao.
        if serie_spec.get("bloco_min"):
            os.environ["TWITCH_LIVE_BLOCK_MINUTES"] = str(int(serie_spec["bloco_min"]))

    # O whisper NAO carrega durante o download NESTE processo, e isso ja foi
    # tentado (23-set-2026): carregado numa thread de fundo enquanto o yt-dlp
    # baixava, o modelo subiu inteiro e a transcricao travou na primeira chamada
    # a placa, sem erro e sem log, na maquina do autor (RTX 3060, Docker
    # Desktop/WSL 2). Revertido no mesmo dia. Ver
    # `transcribe_backends._get_whisper_model`. O que corre em paralelo com o
    # download desde 24-set-2026 e outra coisa: a TRANSCRICAO, pelo modelo que
    # mora no processo residente (`asr_residente.py`) -- este processo nao
    # toca a placa enquanto o video baixa.

    # Um unico ponto de busca para as duas entradas: acima so se decide ONDE
    # gravar. `SourceNotReady` e a fonte reconhecida cujo tipo ainda nao tem
    # implementacao (hoje, a live da Twitch) -- e um erro de uso, com conserto
    # do lado de quem chamou, entao sai como mensagem e nao como traceback.
    #
    # **O audio primeiro** (`audio_primeiro.py`, 24-set-2026): numa fonte que
    # entrega audio e video separados, o `01_ingest` termina quando o AUDIO
    # chega, e o video continua baixando numa thread enquanto a transcricao
    # roda. Quem precisa do video de verdade chama `_esperar_video()`.
    baixando = None
    copia_do_audio = None
    with job_metrics.stage("01_ingest"):
        try:
            if (getattr(source, "audio_primeiro", False) and audio_primeiro.ligado()
                    and not args.skip_analysis and not args.transcript):
                baixando = audio_primeiro.DownloadEmParalelo(
                    lambda ao_audio: source.fetch(raw_source, output_dir, ao_audio=ao_audio),
                    output_dir).iniciar()
                copia_do_audio = baixando.aguardar_audio()
                if copia_do_audio is None:
                    # Formato de arquivo unico: nao havia o que adiantar.
                    fetched = baixando.aguardar_video()
                    baixando = None
            else:
                fetched = source.fetch(raw_source, output_dir)
        except sources.SourceNotReady as e:
            print(f"❌ {e}")
            exit(1)

    def _video_em_disco(fetched):
        global input_video, video_title
        input_video, video_title = fetched.path, fetched.title
        if not os.path.exists(input_video):
            print(f"❌ Input file not found: {input_video}")
            exit(1)
        # Primeiro ponto em que diretorio e titulo existem nos dois caminhos
        # (URL e arquivo local), entao e aqui que o coletor aprende onde gravar.
        job_metrics.set_destination(output_dir, video_title)

    def _esperar_video():
        """O video de verdade. Com o download em paralelo, espera ele terminar
        -- e essa espera e ingest, entao volta ao `01_ingest` sem mexer na
        barra. Sem download em paralelo, nao faz nada."""
        global baixando
        if baixando is None:
            return input_video
        t0 = time.monotonic()
        with job_metrics.retomar("01_ingest"):
            fetched = baixando.aguardar_video()
        esperei = time.monotonic() - t0
        depois = (baixando.t_fim or time.monotonic()) - (baixando.t_audio or baixando.t_inicio)
        job_metrics.fact("video_depois_do_audio_s", round(depois, 1))
        job_metrics.fact("espera_do_video_s", round(esperei, 1))
        baixando = None
        _video_em_disco(fetched)
        _info_video = audio_probe.probe(input_video)
        print(f"   📥 Video pronto {depois:.1f}s depois do audio"
              + (f" ({_info_video['width']}x{_info_video['height']})"
                 if _info_video.get("width") and _info_video.get("height") else "")
              + (f"; esperei {esperei:.1f}s por ele." if esperei >= 0.5
                 else ", baixado enquanto a transcricao rodava."))
        return input_video

    if baixando is None:
        _video_em_disco(fetched)
        fonte_do_audio = input_video
    else:
        # O video ainda esta a caminho. O nome previsto e a mesma expressao do
        # `download_youtube_video`, e serve de chave ao checkpoint da
        # transcricao -- que existe antes do video.
        input_video = baixando.caminho_previsto()
        video_title = baixando.titulo
        fonte_do_audio = copia_do_audio
        # Se a transcricao cair no caminho LOCAL na placa (residente fora do
        # ar), o CUDA so sobe depois de o download terminar: CUDA subindo
        # enquanto outra thread faz fork e o que travou em 23-set-2026.
        import transcribe_backends
        transcribe_backends.antes_de_carregar_na_placa = baixando.esperar_terminar

    # 2. Probe — o audio dirige, o video obedece (§4 do Plano Tecnico).
    #
    # Um `ffprobe` e, quando houver analise pela frente, um WAV 16k mono. Dali
    # em diante transcricao e deteccao leem so o audio: um MOV 4K de 10GB e um
    # MP4 720p de 800MB com a mesma live dentro passam a custar quase o mesmo,
    # porque o custo cresce com a duracao FALADA e nao com o tamanho do arquivo.
    #
    # Tudo aqui falha aberto. Sem probe ou sem extracao, `audio_path` continua
    # sendo o proprio video (ou o audio baixado antes dele) e o pipeline roda
    # como rodava.
    audio_path = fonte_do_audio
    with job_metrics.stage("02_probe"):
        media_info = audio_probe.probe(fonte_do_audio)
        if media_info.get("width") and media_info.get("height"):
            print(f"   📐 {media_info['width']}x{media_info['height']}"
                  + (f", {media_info['duration_s']:.0f}s" if media_info.get("duration_s") else "")
                  + (f", audio {media_info['audio_codec']}" if media_info.get("audio_codec") else ", sem audio"))
        if args.skip_analysis:
            # Converter o video inteiro nao le transcricao nenhuma; extrair o
            # audio aqui seria minutos de ffmpeg para nada.
            pass
        elif not media_info.get("has_audio"):
            print("   🔇 Fonte sem trilha de audio — a analise vai ser visual.")
        else:
            _wav = audio_probe.extract_wav(
                fonte_do_audio, os.path.join(output_dir, audio_probe.WAV_NAME))
            if _wav:
                audio_path = _wav
                _seg = audio_probe.wav_seconds(_wav) or 0
                _mb = os.path.getsize(_wav) / (1024 * 1024)
                _orig_mb = (media_info.get("size_bytes") or 0) / (1024 * 1024)
                print(f"   🎧 Audio extraido: {_seg:.0f}s, {_mb:.0f} MB"
                      + (f" (a fonte tem {_orig_mb:.0f} MB)"
                         if _orig_mb and fonte_do_audio == input_video else ""))
                job_metrics.fact("audio_mb", round(_mb, 1))
                if copia_do_audio:
                    # O WAV e o que se le daqui em diante. Nao conseguir
                    # apagar (o Windows segura arquivo aberto) so adia para o
                    # fim do job.
                    try:
                        os.remove(copia_do_audio)
                        copia_do_audio = None
                    except OSError:
                        pass

    # Layout choice is per SOURCE video, not per clip: one upload and one call
    # instead of one per clip, and the answer is a property of the material
    # ("this is a screencast"), which does not change between its own clips.
    # It runs before any render so the modules are switched on in time.
    def _escolher_layout():
        if not layout_picker.ENABLED:
            return
        try:
            _cap = cv2.VideoCapture(input_video)
            _fps = _cap.get(cv2.CAP_PROP_FPS) or 30.0
            _duration = int(_cap.get(cv2.CAP_PROP_FRAME_COUNT)) / _fps
            _w = int(_cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            _h = int(_cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            _cap.release()
            from reframe_v2 import source_already_fits  # imports main back
            # A source already shot vertical has no width to reorganise, and
            # the render passes it through whatever the model says. Asking
            # anyway costs a Gemini call per upload to be ignored.
            if _w and _h and source_already_fits(_w, _h, ASPECT_RATIO):
                print(f"   ↕️  Source is {_w}x{_h} — already vertical, no layout to pick.")
            else:
                layout_picker.pick_and_apply(input_video, _duration)
        except Exception as e:
            print(f"⚠️ Layout choice skipped ({e}) — using the default layout.")

    # Com o video a caminho, a escolha espera por ele: fica para depois da
    # deteccao, que so le o audio -- ainda antes de qualquer render.
    layout_pendente = baixando is not None
    if not layout_pendente:
        _escolher_layout()

    # 2. Decision: Analyze clips or process whole?
    if args.skip_analysis:
        print("⏩ Skipping analysis, processing entire video...")
        # --output is documented as "directory or file". When it names a
        # directory we still need a filename: passing the directory through
        # ends up in os.remove() on it further down and dies with EACCES.
        output_file = args.output
        if (not output_file or os.path.isdir(output_file)
                or output_file.endswith(("/", os.sep))):
            output_file = os.path.join(output_dir, f"{video_title}_vertical.mp4")
        render_clip(input_video, output_file, output_format)
    else:
        # Get duration (needed by both the transcript and the vision path).
        #
        # A do container, medida no estagio 02, vem primeiro: `frame_count/fps`
        # do OpenCV erra em video de taxa variavel e, quando o container nao
        # declara fps, divide por zero -- que derrubava o job inteiro no lugar
        # mais bobo possivel. O OpenCV fica de reserva para o caso de o ffprobe
        # nao ter respondido.
        duration = media_info.get("duration_s")
        if not duration:
            cap = cv2.VideoCapture(_esperar_video())
            fps = cap.get(cv2.CAP_PROP_FPS) or 0
            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            cap.release()
            duration = (frame_count / fps) if fps else 0
            if not duration:
                print("⚠️  Nao consegui medir a duracao da fonte.")
        # A duracao da fonte, para o tempo estimado no painel (7.2).
        progresso.fonte(duration, serie=bool(serie_spec))

        # 3. Transcribe — unless the video has no audio, in which case fall back
        # to Gemini vision (picks clips from the imagery instead of the speech).
        from transcribe_backends import NoAudioError
        transcript = None
        # Module handover (issue #68): another module already transcribed this
        # exact source with the same backend, so reuse its output. Any problem
        # with the file falls back to transcribing normally rather than failing.
        if args.transcript:
            try:
                with open(args.transcript, 'r') as f:
                    transcript = json.load(f)
                if not transcript.get('segments'):
                    raise ValueError("transcript has no segments")
                print(f"⏩ Reusing precomputed transcript "
                      f"({len(transcript['segments'])} segments) — skipping transcription.")
            except Exception as e:
                print(f"⚠️ Could not use precomputed transcript ({e}) — transcribing normally.")
                transcript = None
        if transcript is None:
            transcript = load_transcript_checkpoint(output_dir, input_video, duration)
            if transcript is not None:
                print(f"♻️ Reusing the transcript from the interrupted run "
                      f"({len(transcript['segments'])} segments) — skipping transcription.")
        if transcript is None:
            try:
                with job_metrics.stage("03_transcribe"):
                    # `audio_path` e o WAV do estagio 02 quando ele existe, e o
                    # proprio video quando nao existe.
                    transcript = transcribe_video(audio_path)
                save_transcript_checkpoint(output_dir, transcript, input_video, duration)
                # O download que corre em paralelo pode ter falhado enquanto a
                # transcricao rodava: melhor saber agora do que depois da
                # deteccao, que gasta cota de LLM.
                if baixando is not None:
                    baixando.levantar_se_falhou()
            except NoAudioError as e:
                print(f"🔇 {e} — switching to visual analysis.")

        # Music-only or wordless footage transcribes to a handful of words.
        # Clip it by what is on screen instead, like a video with no audio.
        if transcript is not None and speech_is_sparse(transcript, duration):
            n_words = sum(len((sg.get("text") or "").split()) for sg in transcript["segments"])
            print(f"🔇 Only {n_words} word(s) of speech in {duration:.0f}s — "
                  f"switching to visual analysis.")
            transcript = None

        # 4. Gemini Analysis (transcript-driven, or vision for silent videos)
        # A duracao FALADA e a grandeza que governa o custo, nao a do arquivo
        # (secao 4 do Plano Tecnico). Registrada antes da deteccao porque e o
        # denominador de "tokens por minuto falado", que a Fase 1 vai usar para
        # calibrar o pre-filtro.
        job_metrics.fact("source_seconds", round(float(duration or 0), 1))
        job_metrics.fact("spoken_seconds", job_metrics.spoken_seconds_from(transcript))
        # Enquanto a deteccao espera o LLM, o render se aquece: a sonda do NVENC
        # e o detector de cenas deixam de cair no primeiro corte (~7 s no log
        # de 165 s). A placa so sobe depois do download -- ver `aquecimento.py`.
        aquecimento.iniciar(baixando.esperar_terminar if baixando is not None else None)
        with job_metrics.stage("04_detect"):
            if serie_spec:
                # Nenhuma IA escolhe nada: as partes sao o video inteiro, na
                # ordem. A transcricao serve para cortar nas pausas e para a
                # legenda.
                clips_data = cortes_da_serie(serie_spec, duration, transcript,
                                             video_title, output_dir)
            elif transcript is not None:
                clips_data = get_viral_clips(transcript, duration, audio_path=audio_path)
            else:
                clips_data = get_visual_clips(_esperar_video(), duration)

        if not clips_data or 'shorts' not in clips_data:
            # Deliberately fail instead of reframing the whole video: that path
            # wrote no metadata.json, so app.py marked the job failed anyway
            # (app.py:1087) after burning GPU on a render nobody could see.
            raise RuntimeError(
                "Clip detection failed — the AI model did not return usable clips for this video.")
        else:
            print(f"🔥 Found {len(clips_data['shorts'])} clips!")

            # Daqui em diante tudo le o VIDEO: com o download em paralelo, e
            # aqui que ele e esperado (e a escolha de layout, que precisa dele,
            # acontece agora -- ainda antes de qualquer render).
            _esperar_video()
            if layout_pendente:
                _escolher_layout()

            # Save metadata. Silent videos have no transcript → no subtitles,
            # which is correct (there's no speech to caption).
            clips_data['transcript'] = transcript or {"language": "none", "segments": []}
            # The clip editor's re-render path needs to find the source video
            # again and reproduce the render settings, so record both. The
            # basename is enough — the file sits in the job dir (URL jobs with
            # --keep-original) or in uploads/ (upload jobs).
            clips_data['source_video'] = os.path.basename(input_video)
            clips_data['output_format'] = output_format
            metadata_file = os.path.join(output_dir, f"{video_title}_metadata.json")
            with open(metadata_file, 'w') as f:
                json.dump(clips_data, f, indent=2)
            print(f"   Saved metadata to {metadata_file}")

            # 5. Process clips in parallel: each worker cuts + renders one
            # clip. Renders are mostly ffmpeg subprocesses (parallelize well);
            # detector inference is serialized internally via DETECT_LOCK.
            def _process_one_clip(i, clip, reserva=False):
                start = clip['start']
                end = clip['end']
                if serie_spec and i in partes_prontas:
                    # Retomada de uma serie (7.6): esta parte terminou a cadeia
                    # inteira antes do reinicio, e o arquivo continua na pasta.
                    pronta = partes_prontas[i]
                    for chave in ("auto_hook", "layout_ranges", "recipe", "emojis"):
                        if pronta.get(chave) is not None:
                            clip[chave] = pronta[chave]
                    print(f"CLIP_READY {i} {pronta['arquivo']}")
                    return True
                print(f"\n🎬 Processing Clip {i+1}: {start}s - {end}s")
                print(f"   Title: {clip.get('video_title_for_youtube_short', 'No Title')}")

                clip_filename = f"{video_title}_clip_{i+1}.mp4"
                clip_temp_path = os.path.join(output_dir, f"temp_{clip_filename}")
                clip_final_path = os.path.join(output_dir, clip_filename)

                try:
                    # O estagio cobre a CADEIA INTEIRA do corte, e nao so o
                    # reenquadramento. Ate 16-set-2026 ele fechava logo apos o
                    # `render_clip`, entao a marca d'agua, o hook grounding (uma
                    # chamada de LLM por corte), o gancho e a legenda -- cada um
                    # um encode inteiro do clipe -- caiam fora de estagio
                    # nenhum. Ficavam no `fora_de_estagio_seconds` do relatorio,
                    # que ao mesmo tempo estava zerado por um `max(0, ...)`
                    # engolindo a parede inflada do render paralelo: as duas
                    # falhas se cancelavam e o numero saia plausivel e errado.
                    #
                    # Os `substage` medem cada passe por dentro SEM mexer na
                    # barra: ela so conhece os cinco nomes de PIPELINE_STAGES.
                    with job_metrics.stage("05_06_render"):
                        # ffmpeg cut — re-encoding for precision on strict seconds
                        progresso.fase(i + 1, "corte")
                        with job_metrics.substage("05_corte"):
                            cut_clip(input_video, clip_temp_path, start, end, i + 1)

                        progresso.fase(i + 1, "enquadramento")
                        with job_metrics.substage("06_reenquadra"):
                            if reserva:
                                success = parte_sem_reenquadrar(
                                    clip_temp_path, clip_final_path, output_format)
                            else:
                                success = render_clip(clip_temp_path, clip_final_path,
                                                      output_format)
                        # Layer order: watermark burns into the canonical (so any
                        # later hook replacement, which re-derives from it, keeps
                        # the branding), the hook is a derived hooked_ file, and
                        # captions go last on top of whichever is current. Each
                        # worker writes only its own clip dict, so the re-dump
                        # after the pool is race-free.
                        if success and os.environ.get("WATERMARK") == "1":
                            with job_metrics.substage("06_marca_dagua"):
                                apply_watermark(clip_final_path)
                        deliver_path = clip_final_path
                        # Legenda e gancho leem as palavras no tempo do arquivo
                        # que vao queimar: o do corte, ou o recorte sem silencios.
                        falas, falas_ini, falas_fim = transcript, start, end
                        # Remover silencios (7.2): um recorte automatico, no
                        # formato do editor de cortes, a partir do corte
                        # enquadrado -- que fica intacto no disco.
                        if success and config_silencios and transcript:
                            progresso.fase(i + 1, "silencios")
                            with job_metrics.substage("06_silencios"):
                                tirado = silencios.tirar(clip_final_path, transcript,
                                                         start, end, config_silencios)
                            if tirado:
                                deliver_path = tirado["arquivo"]
                                clip['recipe'] = {
                                    "v": 1, "segments": tirado["trechos"],
                                    "canonical_range": {"start": start, "end": end},
                                    "silencios": {"pausas": tirado["pausas"],
                                                  "antes_s": tirado["antes_s"],
                                                  "depois_s": tirado["depois_s"]}}
                                falas = recut.virtual_transcript(transcript, tirado["trechos"])
                                falas_ini, falas_fim = 0.0, recut.total_duration(tirado["trechos"])
                        # Which stretches were stacked (SPLIT): captions go on the
                        # seam there, and /api/subtitle needs it again later.
                        import layout_ranges as _layouts
                        clip['layout_ranges'] = _layouts.read(deliver_path)
                        # The hook was written from the transcript alone. When the
                        # render put this clip's meaning on the screen, rewrite hook
                        # and title from three of its frames BEFORE burning them.
                        # Numa serie o texto e "Parte N": nao ha gancho a
                        # reescrever pela imagem.
                        if success and not serie_spec and hook_grounding.wanted(
                                clip['layout_ranges'], falas_fim - falas_ini):
                            progresso.fase(i + 1, "gancho")
                            with job_metrics.substage("06_hook_grounding"):
                                hook_grounding.reground(deliver_path, clip, falas,
                                                        falas_ini, falas_fim)
                        if success and serie_spec:
                            # O "Parte N" no video, pelo documento da serie: no
                            # comeco, o tempo todo, ou nao.
                            segundos = series.segundos_do_rotulo(serie_spec)
                            if segundos is not None:
                                progresso.fase(i + 1, "gancho")
                                with job_metrics.substage("06_gancho"):
                                    hooked = auto_hook_clip(
                                        deliver_path, clip, seconds=segundos,
                                        style=serie_spec.get("estilo_rotulo"))
                                if hooked:
                                    deliver_path, clip['auto_hook'] = hooked
                        elif success and os.environ.get("AUTO_HOOK") == "1":
                            progresso.fase(i + 1, "gancho")
                            with job_metrics.substage("06_gancho"):
                                hooked = auto_hook_clip(deliver_path, clip)
                            if hooked:
                                deliver_path, clip['auto_hook'] = hooked
                        if success:
                            progresso.fase(i + 1, "legenda")
                            # Os emojis sugeridos (7.2) vao na mesma queima da
                            # legenda; o metadata so guarda que o corte os tem,
                            # e a troca de estilo depois os recalcula.
                            if emojis_ligados:
                                clip['emojis'] = True
                            with job_metrics.substage("06_legenda"):
                                captioned = auto_caption_clip(
                                    deliver_path, falas, falas_ini, falas_fim,
                                    split_ranges=_layouts.split_ranges(clip['layout_ranges']),
                                    emojis=emojis_ligados)
                            print(f"   ✅ Clip {i+1} ready: {clip_final_path}")
                            # Hand the API the file to actually serve for this clip.
                            # Without it the status poller guesses the clean reframe
                            # name, so a job in flight showed every clip stripped of
                            # its hook and captions until the WHOLE job finished and
                            # the result got rebuilt through _canonical_clip_file.
                            # Printed only after the full chain (reframe, watermark,
                            # hook, captions) so the file is complete when it is
                            # announced, never one that ffmpeg is still writing.
                            print(f"CLIP_READY {i} "
                                  f"{os.path.basename(captioned or deliver_path)}")
                            if serie_spec:
                                series.marcar_pronta(
                                    output_dir, i, captioned or deliver_path, len(shorts),
                                    extra={"auto_hook": clip.get("auto_hook"),
                                           "layout_ranges": clip.get("layout_ranges"),
                                           "recipe": clip.get("recipe"),
                                           "emojis": clip.get("emojis")})
                    return success
                finally:
                    if os.path.exists(clip_temp_path):
                        os.remove(clip_temp_path)

            clip_workers = max(int(os.environ.get("CLIP_WORKERS", "3")), 1)
            shorts = clips_data['shorts']
            # Remover silencios (7.2): pedido pelo job ou pelo template.
            config_silencios = silencios.config_do_job()
            if config_silencios:
                print(f"🤫 Remover silêncios: pausas acima de "
                      f"{config_silencios['pausa_max_s'] * 1000:.0f} ms ficam com "
                      f"esse tamanho (silêncio = abaixo de {config_silencios['limiar_db']:g} dB).")
            # Emojis sugeridos na legenda (7.2): pedidos pelo job ou pelo template.
            emojis_ligados = emojis.ligado_no_job()
            if emojis_ligados:
                print("😀 Emojis na legenda: ligados (um a cada "
                      f"{emojis.SEGUNDOS_POR_EMOJI:g} s de corte, no máximo).")
            # As partes que um job anterior desta mesma serie ja deixou prontas
            # (retomada depois de um reinicio): nao se renderiza de novo.
            partes_prontas = series.prontas(output_dir) if serie_spec else {}
            if partes_prontas:
                print(f"♻️ Serie: {len(partes_prontas)} de {len(shorts)} partes ja "
                      f"estavam prontas; seguindo das que faltam.")
            falharam = []
            with ThreadPoolExecutor(max_workers=min(clip_workers, len(shorts))) as pool:
                futures = {pool.submit(_process_one_clip, i, clip): i
                           for i, clip in enumerate(shorts)}
                for future in as_completed(futures):
                    i = futures[future]
                    try:
                        if not future.result():
                            falharam.append(i)
                    except Exception as e:
                        print(f"   ❌ Clip {i+1} failed: {type(e).__name__}: {e}")
                        falharam.append(i)

            if serie_spec:
                # Numa serie, um corte que falha e um BURACO: a Parte 4 sai e a
                # 3 nao existe. Cada parte que falhou tem mais duas chances,
                # uma de cada vez (sem os outros workers disputando a placa): a
                # cadeia de sempre, e depois a reserva sem reenquadramento.
                faltando = []
                for i in sorted(falharam):
                    print(f"\n🔁 Parte {i+1} falhou; tentando de novo, sozinha.")
                    ok = False
                    for reserva in (False, True):
                        try:
                            ok = _process_one_clip(i, shorts[i], reserva=reserva)
                        except Exception as e:
                            print(f"   ❌ Parte {i+1}: {type(e).__name__}: {e}")
                            ok = False
                        if ok:
                            break
                        if not reserva:
                            print(f"   ↪️ Parte {i+1}: montando sem o enquadramento "
                                  f"inteligente, para a serie nao ficar com buraco.")
                    if not ok:
                        faltando.append(i + 1)
                clips_data['serie']['faltando'] = faltando
                if faltando:
                    print(f"⚠️ Serie: {len(shorts) - len(faltando)} de {len(shorts)} "
                          f"partes prontas. Faltam: "
                          f"{', '.join(str(n) for n in faltando)} -- nem a tentativa "
                          f"sem o enquadramento saiu; o erro de cada uma esta acima.")
                else:
                    print(f"🧩 Serie pronta: {len(shorts)} partes, na ordem.")

            # Persist per-clip render results added by the workers (auto_hook)
            # so the editor can see what is already burned into each clip.
            if serie_spec or any('auto_hook' in c or 'hook_grounding' in c or 'recipe' in c
                                 or 'emojis' in c
                                 for c in shorts):
                with open(metadata_file, 'w') as f:
                    json.dump(clips_data, f, indent=2)

    # Clean up original if requested
    if args.url and not args.keep_original and os.path.exists(input_video):
        os.remove(input_video)
        print(f"🗑️  Cleaned up downloaded video.")
    # O WAV do estagio 02 e intermediario, nao entregavel: numa live de 4h sao
    # ~460 MB parados no diretorio do job. Quem resume um job interrompido nao
    # perde nada com isso -- o que evita retranscrever e o
    # `.transcript_checkpoint.json`, nao este arquivo.
    if audio_path != input_video and os.path.exists(audio_path) and not args.keep_original:
        os.remove(audio_path)
    # A copia do audio baixado antes do video, quando o WAV nao saiu dela.
    if copia_do_audio and os.path.exists(copia_do_audio):
        try:
            os.remove(copia_do_audio)
        except OSError as e:
            print(f"⚠️ Nao consegui apagar {os.path.basename(copia_do_audio)} ({e}).")
    # The job finished: a later run in this directory must transcribe afresh.
    if not args.skip_analysis:
        clear_transcript_checkpoint(output_dir)

    total_time = time.time() - script_start_time
    print(f"\n⏱️  Total execution time: {total_time:.2f}s")

    # Custo do job: por estagio, em segundos e em tokens. O resumo vai para o
    # stdout, que E o log do job que o app.py captura, e o dict vai para
    # <base>.timings.json -- com a forma que a coluna jobs.timings_json da
    # secao 7 vai ter quando a tabela nascer (Fase 0.5).
    job_metrics.fact("clips", len(clips_data.get("shorts") or []) if isinstance(clips_data, dict) else 0)
    resumo = job_metrics.summary_line()
    if resumo:
        print("\n" + resumo)
    job_metrics.write()
