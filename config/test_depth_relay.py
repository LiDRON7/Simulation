import numpy as np

from depth_relay import corrupt, corrupt_depth, ghost_pixels


def test_bad_matches_are_scattered_over_the_frame_and_the_range():
    width, height = 64, 40
    sky = np.full((width * height, 3), np.inf, dtype=np.float32)
    out = corrupt(sky, width, height, 0.02, np.random.default_rng(0))
    fake = np.flatnonzero(np.isfinite(out).all(axis=1))
    assert len(fake) == round(0.02 * width * height)
    assert ((out[fake, 0] >= 0.35) & (out[fake, 0] <= 20.0)).all()
    assert (out[fake, 2] > 0).any() and (out[fake, 2] < 0).any()  # above and below the optical axis
    assert np.array_equal(corrupt(sky, width, height, 0, None, noise=0), sky)  # all off: untouched


def test_ghost_patch_and_image_errors():
    width, height = 64, 40
    clear = np.full(width * height, 15.0, dtype=np.float32)
    image, _ = corrupt_depth(clear, width, height, 0.0, np.random.default_rng(0), noise=0.0, ghost_m=1.5)
    patch = ghost_pixels(width, height)
    assert (image[patch] == 1.5).all() and (np.delete(image, patch) == 15.0).all()
    assert 0.08 < len(patch) / (width * height) < 0.1  # the middle 30 % x 30 %
    cloud = np.column_stack((clear, np.zeros_like(clear), np.zeros_like(clear)))
    out = corrupt(cloud, width, height, 0.0, np.random.default_rng(0), noise=0.0, ghost_m=1.5)
    assert (out[patch, 0] == 1.5).all()
