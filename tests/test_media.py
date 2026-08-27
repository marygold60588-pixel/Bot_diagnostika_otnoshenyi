import pytest

from app.services.media import CONTACT_POINTS, MediaService


class FakeMessage:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    async def answer(self, text, **kwargs):
        self.calls.append(("text", {"text": text, **kwargs}))

    async def answer_video(self, media, caption=None, **kwargs):
        self.calls.append(("video", {"caption": caption, **kwargs}))

    async def answer_animation(self, media, caption=None, **kwargs):
        self.calls.append(("animation", {"caption": caption, **kwargs}))

    async def answer_photo(self, media, caption=None, **kwargs):
        self.calls.append(("photo", {"caption": caption, **kwargs}))

    async def answer_document(self, media, caption=None, **kwargs):
        self.calls.append(("document", {"caption": caption, **kwargs}))

    async def answer_audio(self, media, caption=None, **kwargs):
        self.calls.append(("audio", {"caption": caption, **kwargs}))

    async def answer_voice(self, media, caption=None, **kwargs):
        self.calls.append(("voice", {"caption": caption, **kwargs}))


@pytest.mark.asyncio
async def test_send_text_sets_protect_content():
    msg = FakeMessage()
    await MediaService.send_text(msg, "материал")
    kind, payload = msg.calls[0]
    assert kind == "text"
    assert payload["protect_content"] is True


@pytest.mark.asyncio
async def test_send_contact_protects_all_media_kinds(tmp_path, monkeypatch):
    asset = tmp_path / "asset.bin"
    asset.write_bytes(b"x")
    monkeypatch.setattr(MediaService, "resolve_path", staticmethod(lambda _pid: asset))

    kinds = ("video", "animation", "photo", "document", "audio", "voice")
    for kind in kinds:
        monkeypatch.setitem(
            CONTACT_POINTS,
            "intro",
            {"kind": kind, "file": "asset.bin", "caption": None, "sound": None},
        )
        msg = FakeMessage()
        sent = await MediaService.send_contact(msg, "intro")
        assert sent is True
        assert msg.calls[0][0] == kind
        assert msg.calls[0][1]["protect_content"] is True
