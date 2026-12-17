import numpy as np
from PIL import Image

from app import picfix, posts


def test_flow_corner_sparkle_comes_off_a_place_picture():
    """Flow's sparkle on a 1216x832 place picture is taken off by reverse alpha, the picture under it back."""
    rng = np.random.default_rng(3)
    yy, xx = np.mgrid[0:832, 0:1216]   # a smooth painted-ground stand-in (noise is no picture: the edge filter smooths it)
    base = np.stack([60 + xx / 20, 70 + yy / 15, 80 + (xx + yy) / 40], -1).astype(np.float32) + rng.random((832, 1216, 3)) * 4
    a = posts._star(64, .55)
    a = np.asarray(a, np.float32) if not isinstance(a, np.ndarray) else a
    h, w = a.shape
    x0, y0 = 1080, 650
    marked = base.copy()
    marked[y0:y0 + h, x0:x0 + w] = marked[y0:y0 + h, x0:x0 + w] * (1 - a[..., None]) + 255 * a[..., None]
    out, found = picfix.unstar(Image.fromarray(marked.round().astype(np.uint8)))
    assert found
    got = np.asarray(out, np.float32)[y0:y0 + h, x0:x0 + w]
    was = np.abs(marked[y0:y0 + h, x0:x0 + w] - base[y0:y0 + h, x0:x0 + w]).mean()
    assert np.abs(got - base[y0:y0 + h, x0:x0 + w]).mean() < was / 4


def test_a_picture_without_the_sparkle_is_left_as_it_is():
    im = Image.new("RGB", (1216, 832), (120, 110, 90))
    out, found = picfix.unstar(im)
    assert not found and out is im
