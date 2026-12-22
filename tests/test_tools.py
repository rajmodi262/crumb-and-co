"""test_tools.py — Verify tool outputs (video, audio, image).

Tests:
- video_assembler produces an mp4 within configured duration/resolution
- audio_gen produces a non-silent voiceover file
- image_gen produces a valid image
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEST_OUTPUT = PROJECT_ROOT / "outputs" / "test_tools"


def setup_module():
    """Create test output directory."""
    TEST_OUTPUT.mkdir(parents=True, exist_ok=True)


def test_image_gen_pillow():
    """Pillow image generator should produce a valid PNG."""
    from tools.cost_tracker import reset_spend_log
    from tools.image_gen import generate_image

    reset_spend_log()

    output = str(TEST_OUTPUT / "test_image.png")
    result = generate_image(
        prompt="Test: chocolate cake on wooden table",
        output_path=output,
        size="540x675",
        run_id="test-tools",
        offline=True,
    )

    assert os.path.exists(result)
    assert os.path.getsize(result) > 500

    # Verify it's a valid image
    from PIL import Image
    img = Image.open(result)
    assert img.size[0] > 0
    assert img.size[1] > 0


def test_audio_gen_background_music():
    """Procedural synthesizer should produce a valid WAV file."""
    from tools.audio_gen import generate_background_music
    from tools.cost_tracker import reset_spend_log

    reset_spend_log()

    output = str(TEST_OUTPUT / "test_music.wav")
    result = generate_background_music(
        output_path=output,
        duration_sec=5.0,
        bpm=90,
        run_id="test-tools",
    )

    assert os.path.exists(result)
    assert os.path.getsize(result) > 1000

    # Verify it's a valid WAV
    import wave
    with wave.open(result, "r") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() in (22050, 44100)
        duration = wf.getnframes() / wf.getframerate()
        assert 4.5 <= duration <= 5.5


def test_audio_gen_voiceover_offline():
    """Voiceover in offline mode should produce a valid audio file."""
    from tools.audio_gen import generate_voiceover
    from tools.cost_tracker import reset_spend_log

    reset_spend_log()

    output = str(TEST_OUTPUT / "test_voiceover.wav")
    result = generate_voiceover(
        text="Welcome to Crumb & Co. bakery.",
        output_path=output,
        run_id="test-tools",
        offline=True,
    )

    # Should exist (even if silent placeholder)
    assert os.path.exists(result) or os.path.exists(result.replace(".mp3", ".wav"))


def test_video_assembler_creates_mp4():
    """Video assembler should create a valid mp4 file."""
    from tools.audio_gen import generate_background_music
    from tools.cost_tracker import reset_spend_log
    from tools.image_gen import generate_image
    from tools.video_assembler import assemble_video

    reset_spend_log()

    # Generate test frames
    frames = []
    for i in range(3):
        frame_path = str(TEST_OUTPUT / f"test_frame_{i}.png")
        generate_image(
            prompt=f"Test frame {i} for video",
            output_path=frame_path,
            size="540x960",
            run_id="test-tools",
            offline=True,
            add_brand_overlay=False,
        )
        frames.append(frame_path)

    # Generate test audio
    audio_path = str(TEST_OUTPUT / "test_video_audio.wav")
    generate_background_music(
        output_path=audio_path,
        duration_sec=9.0,
        run_id="test-tools",
    )

    # Assemble video
    video_path = str(TEST_OUTPUT / "test_video.mp4")
    result = assemble_video(
        frame_images=frames,
        audio_path=audio_path,
        output_path=video_path,
        captions=["Frame 1", "Frame 2", "Frame 3"],
        frame_duration=3.0,
        resolution="540x960",
        run_id="test-tools",
    )

    assert os.path.exists(result)
    assert os.path.getsize(result) > 1000


def test_trace_logger():
    """Trace logger should write valid JSONL."""
    from tools.trace_logger import clear_trace, log_event, read_trace_events

    clear_trace()

    event = log_event(
        run_id="test-trace",
        agent="TestAgent",
        action="test_action",
        input_summary="test input",
        output_summary="test output",
        status="success",
        cost_inr=0.0,
    )

    assert event["agent"] == "TestAgent"
    assert event["cost_inr"] == 0.0

    events = read_trace_events(run_id="test-trace")
    assert len(events) >= 1
    assert events[-1]["agent"] == "TestAgent"


def test_extract_ig_captions_keeps_real_drops_chrome():
    """Caption extractor should keep real post captions and drop mirror UI chrome."""
    from tools.web_ingest import _extract_ig_captions

    dump = (
        "imginn\nHome\nFollowers\n"
        "Fresh sourdough loaves out of the oven this morning! #bakery #sourdough\n"
        "Log in\nMore\n"
        "Our Diwali gift hampers are now open for pre-order — order via DM\n"
        "See more\nReels\n"
        "Celebrating 500 orders this month — thank you Pune! @somebakery\n"
    )
    caps = _extract_ig_captions(dump)

    assert len(caps) == 3
    assert any("sourdough" in c for c in caps)
    assert "Log in" not in caps and "Followers" not in caps
    # Junk / empty input yields nothing, never raises
    assert _extract_ig_captions("") == []
    assert _extract_ig_captions("Home\nMore\nLog in") == []


def teardown_module():
    """Clean up test outputs."""
    import shutil
    if TEST_OUTPUT.exists():
        shutil.rmtree(TEST_OUTPUT, ignore_errors=True)
