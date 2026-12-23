import hue_beatsync


def test_public_api_exports_library_components():
    assert hue_beatsync.visual_names() == ("spectrum", "pulse", "sweep")
    assert "warm" in hue_beatsync.palette_names()
    assert hue_beatsync.SpectralAnalyzer
    assert hue_beatsync.AudioCapture
    assert hue_beatsync.BeatSync
    assert hue_beatsync.SoundDeviceCapture
    assert hue_beatsync.create_visual
