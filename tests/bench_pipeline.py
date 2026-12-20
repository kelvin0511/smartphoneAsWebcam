"""Micro-benchmark: per-frame cost of the phone-frame -> virtual-cam pipeline.

Run: uv run python tests/bench_pipeline.py
"""

import time
import tracemalloc

import av
import numpy as np

from phonecam import frame_processor as fp


def make_frame(w, h):
    arr = np.random.randint(0, 255, (h, w, 3), dtype=np.uint8)
    return av.VideoFrame.from_ndarray(arr, format="rgb24").reformat(format="yuv420p")


def bench(label, fn, n=120):
    fn()
    tracemalloc.start()
    t0 = time.perf_counter()
    c0 = time.process_time()
    for _ in range(n):
        fn()
    wall = (time.perf_counter() - t0) / n * 1000
    cpu = (time.process_time() - c0) / n * 1000
    peak = tracemalloc.get_traced_memory()[1] / 1e6
    tracemalloc.stop()
    print(f"{label:<38} wall {wall:6.2f} ms  cpu {cpu:6.2f} ms  peak alloc {peak:6.1f} MB")


if __name__ == "__main__":
    for (sw, sh) in ((1920, 1080), (1280, 720)):
        frame = make_frame(sw, sh)
        for rot in (0, 90):
            tf = fp.FrameTransform(rotation=rot, mirror=True)

            def old():
                rgb = frame.to_ndarray(format="rgb24")
                return fp.process_rgb_frame(rgb, 1280, 720, tf)

            bench(f"old  {sw}x{sh} rot{rot}", old)
            if hasattr(fp, "FramePipeline"):
                pipe = fp.FramePipeline(1280, 720)
                bench(f"new  {sw}x{sh} rot{rot}", lambda: pipe.process(frame, tf))
