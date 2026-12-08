#!/usr/bin/env python3
"""Makes Gazebo's exact depth look like the real OAK-D before the autonomy sees it.

The real stereo depth arrives 100-200 ms late, gets noisier with distance squared and has bad matches: single
pixels at a random depth anywhere in the frame (sky, sun, grass). Gazebo cannot make stereo mismatches, so this adds
them to both the cloud (/oakd/depth/points_raw -> /oakd/depth/points, read by the map) and the image
(/oakd/depth/image_raw -> /oakd/depth/image, read by the obstacle check).

ROS parameters, changeable mid-flight with `ros2 param set /depth_relay ...` (sim_scenarios.sh does):
  speckle  fraction of pixels turned into bad matches (env DEPTH_SPECKLE, default 0.02; 0 = exact old depth)
  noise    depth sigma per m^2 of range (default 0.005: about 2 % at 4 m, the OAK-D 400P spec)
  ghost_m  > 0 puts a patch of false depth this far away in the middle of the view, following the camera: sun glare,
           a smear on the lens, something that is not there. 0 = off.
DEPTH_DELAY_S (env): added latency, default 0.15 s of sim time.
"""
import math
import os

import numpy as np

HFOV = 1.396  # oakd_depth horizontal_fov in models/widow/model.sdf
NEAR_M, FAR_M = 0.35, 20.0  # the stereo's range at 640x400
NOISE_PER_M2 = 0.005
GHOST = 0.3  # the ghost covers the middle 30 % of rows and columns


def ghost_pixels(width, height):
    """Flat indices of the middle GHOST x GHOST patch of a width x height frame."""
    rows = np.arange(int(height * (0.5 - GHOST / 2)), int(height * (0.5 + GHOST / 2)))
    cols = np.arange(int(width * (0.5 - GHOST / 2)), int(width * (0.5 + GHOST / 2)))
    return (rows[:, None] * width + cols[None, :]).ravel()


def corrupt_depth(depth, width, height, fraction, rng, noise=NOISE_PER_M2, ghost_m=0.0):
    """Return a copy of a depth image (metres, flat or 2-D) with stereo-like errors, and the pixels replaced."""
    out = np.array(depth, dtype=np.float32).reshape(-1)
    finite = np.isfinite(out) & (out > 0)
    if noise > 0:
        out[finite] *= (1 + rng.normal(0, 1, finite.sum()) * noise * out[finite]).astype(np.float32)
    count = int(round(fraction * width * height))
    pixels = rng.choice(width * height, count, replace=False) if count else np.zeros(0, int)
    out[pixels] = rng.uniform(NEAR_M, FAR_M, count)
    if ghost_m > 0:
        patch = ghost_pixels(width, height)
        out[patch] = ghost_m
        pixels = np.concatenate([pixels, patch])
    return out, pixels


def corrupt(xyz, width, height, fraction, rng, noise=NOISE_PER_M2, ghost_m=0.0):
    """Return a copy of an organised FLU cloud (N, 3), N = width * height, with the same errors as corrupt_depth."""
    out = np.array(xyz, dtype=np.float32).reshape(-1, 3)
    if fraction <= 0 and ghost_m <= 0 and noise <= 0:
        return out
    forward = out[:, 0].copy()
    new, pixels = corrupt_depth(forward, width, height, fraction, rng, noise, ghost_m)
    # Range errors move each point along its own ray, so the bearing stays the same.
    finite = np.isfinite(forward) & (forward > 0)
    out[finite] *= (new[finite] / forward[finite])[:, None]
    rows, cols = np.divmod(pixels, width)
    focal = (width / 2) / math.tan(HFOV / 2)
    d = new[pixels]
    out[pixels, 0] = d
    out[pixels, 1] = d * ((width - 1) / 2 - cols) / focal  # left
    out[pixels, 2] = d * ((height - 1) / 2 - rows) / focal  # up
    return out


def main():
    from collections import deque

    import rclpy
    from rclpy.node import Node
    from rclpy.parameter import Parameter
    from sensor_msgs.msg import Image, PointCloud2

    delay = float(os.environ.get("DEPTH_DELAY_S", "0.15"))
    rclpy.init()
    node = Node("depth_relay", parameter_overrides=[Parameter("use_sim_time", value=True)])
    node.declare_parameter("speckle", float(os.environ.get("DEPTH_SPECKLE", "0.02")))
    node.declare_parameter("noise", NOISE_PER_M2)
    node.declare_parameter("ghost_m", 0.0)

    def knobs():
        return [float(node.get_parameter(k).value) for k in ("speckle", "noise", "ghost_m")]

    pubs = {"cloud": node.create_publisher(PointCloud2, "/oakd/depth/points", 5),
            "image": node.create_publisher(Image, "/oakd/depth/image", 5)}
    queue = deque()
    rng = np.random.default_rng()

    def later(kind, msg):
        queue.append((node.get_clock().now().nanoseconds + delay * 1e9, kind, msg))

    def on_cloud(msg):
        speckle, noise, ghost = knobs()
        if speckle > 0 or noise > 0 or ghost > 0:
            offsets = {f.name: f.offset for f in msg.fields}
            buf = np.frombuffer(bytes(msg.data), dtype=np.uint8).copy()
            n = msg.width * msg.height
            cols = [np.ndarray((n,), "<f4", buf, offsets[k], (msg.point_step,)) for k in "xyz"]
            new = corrupt(np.stack(cols, axis=1), msg.width, msg.height, speckle, rng, noise, ghost)
            for i, col in enumerate(cols):
                col[:] = new[:, i]
            msg.data = buf.tobytes()
        later("cloud", msg)

    def on_image(msg):
        speckle, noise, ghost = knobs()
        if msg.encoding == "32FC1" and (speckle > 0 or noise > 0 or ghost > 0):
            depth = np.frombuffer(bytes(msg.data), dtype="<f4")
            msg.data = corrupt_depth(depth, msg.width, msg.height, speckle, rng, noise, ghost)[0].tobytes()
        later("image", msg)

    def flush():
        now = node.get_clock().now().nanoseconds
        while queue and queue[0][0] <= now:
            _, kind, msg = queue.popleft()
            pubs[kind].publish(msg)

    node.create_subscription(PointCloud2, "/oakd/depth/points_raw", on_cloud, 5)
    node.create_subscription(Image, "/oakd/depth/image_raw", on_image, 5)
    node.create_timer(0.01, flush)
    node.get_logger().info(f"depth relay: speckle {knobs()[0]:.3f}, delay {delay:.2f} s")
    rclpy.spin(node)


if __name__ == "__main__":
    main()
