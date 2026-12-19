import json
import os
import tempfile
import numpy as np
from typing import List, Optional
from vistle.config import VistleConfig, TEMPLATES_DIR

class TemplateStore:
    """
    Saves and loads numerical MFCC templates.
    Strict privacy: only feature matrices are persisted; raw audio is NEVER saved.
    """
    @staticmethod
    def save(phrase_id: str, sample_mfccs: List[np.ndarray], *, ignored=()):
        """
        Saves a list of 2D MFCC arrays (one per enrollment recording) to disk.
        """
        os.makedirs(TEMPLATES_DIR, exist_ok=True)
        path = VistleConfig.template_path(phrase_id)
        # Convert numpy arrays to nested lists of floats
        data = {
            "phrase_id": phrase_id,
            "samples": [mfcc.tolist() for mfcc in sample_mfccs]
        }
        if ignored:
            data["ignored"] = [x.tolist() for x in ignored]
        # Write a temp file in the same folder, flush it to disk, then swap it in.
        # A crash or power cut mid-save leaves the old template intact instead of
        # a half-written file the user would have to record again.
        tmp_fd, tmp_path = tempfile.mkstemp(dir=TEMPLATES_DIR, prefix=f".{phrase_id}.", suffix=".tmp")
        try:
            with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
                json.dump(data, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, path)
        except BaseException:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise
        print(f"[Vistle TemplateStore] Saved {len(sample_mfccs)} templates for {phrase_id}")

    @staticmethod
    def load(phrase_id: str) -> Optional[List[np.ndarray]]:
        return TemplateStore.load_bank(phrase_id)[0]

    @staticmethod
    def load_bank(phrase_id: str):
        """
        Loads 2D MFCC arrays for a given phrase ID.
        """
        path = VistleConfig.template_path(phrase_id)
        if not os.path.exists(path):
            return None, []
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            valid_templates = []
            for sample in data.get("samples", []):
                arr = np.array(sample, dtype=np.float32)
                if arr.ndim == 2 and arr.shape[0] > 0 and arr.shape[1] in (13, 39):
                    valid_templates.append(arr)
            ignored = []
            for sample in (data.get("ignored") or [])[:12]:
                try:
                    arr = np.asarray(sample, dtype=np.float32)
                    if (arr.ndim == 2 and 20 <= len(arr) <= 340 and
                            arr.shape[1] == 39 and np.isfinite(arr).all()):
                        ignored.append(arr)
                except (TypeError, ValueError):
                    continue
            return valid_templates or None, ignored
        except Exception as e:
            print(f"[Vistle TemplateStore] Failed to load template for {phrase_id}: {e}")
            return None, []

    @staticmethod
    def delete(phrase_id: str):
        path = VistleConfig.template_path(phrase_id)
        if os.path.exists(path):
            try:
                os.remove(path)
                print(f"[Vistle TemplateStore] Deleted template for {phrase_id}")
            except Exception as e:
                print(f"[Vistle TemplateStore] Failed to delete template {phrase_id}: {e}")

    @staticmethod
    def exists(phrase_id: str) -> bool:
        return os.path.exists(VistleConfig.template_path(phrase_id))
