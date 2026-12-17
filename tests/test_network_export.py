from io import BytesIO

import pytest
from PIL import Image

from src.services.ai_context import prepare_ai_summary_context


def tile(color, size=(4, 3)):
    output = BytesIO()
    with Image.new("RGBA", size, color) as image:
        image.save(output, format="PNG")
    output.seek(0)
    return output, "tile.png"


def test_stitched_download(client):
    colors = ["red", "green", "blue", (0, 0, 0, 0)]
    response = client.post("/api/export/network/png",
                           data={"scale": 2, "tile": [tile(c) for c in colors]})
    assert response.mimetype == "image/png"
    with Image.open(BytesIO(response.data)) as image:
        assert image.size == (8, 6)
        assert image.getpixel((1, 4)) == (0, 0, 255)
        assert image.getpixel((6, 5)) == (255, 255, 255)


def test_bad_tile_rejected(client):
    for extra in [[], [(BytesIO(b"invalid"), "x.png")], [tile("red", (5, 3))]]:
        data = {"scale": 2, "tile": [tile("blue") for _ in range(3)] + extra}
        assert client.post("/api/export/network/png", data=data).status_code == 400


def test_missing_snapshot_does_not_switch_to_live_data(client):
    with pytest.raises(ValueError, match="重新选择"):
        prepare_ai_summary_context({"cache_id": "a" * 24, "type": "group", "filename": "demo.txt"})
