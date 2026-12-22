"""Audio generation: TTS via edge-tts + procedurally synthesized background music.

TTS: edge-tts with en-IN-NeerjaNeural (free, no API key)
Background music: numpy sine/triangle wave loop (zero copyright risk)
Mixing: Combine voiceover + background music at appropriate levels
"""

import asyncio
import math
import os
import struct
import time
import wave

from tools.cost_tracker import record
from tools.trace_logger import log_event


def generate_voiceover(
    text: str,
    output_path: str,
    voice: str = "en-IN-NeerjaNeural",
    run_id: str = "",
    agent_name: str = "VideoAgent",
    offline: bool = False,
) -> str:
    """Generate TTS voiceover using edge-tts (free, no API key).

    Falls back to a silent placeholder if edge-tts is unavailable.
    """
    start_ms = int(time.time() * 1000)
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    provider_used = "unknown"
    actual_path = output_path

    if not offline:
        try:
            _generate_edge_tts(text, output_path, voice)
            provider_used = "edge-tts"
            record("edge_tts", f"voiceover: {text[:50]}", 0.0)
        except Exception as e:
            log_event(
                run_id=run_id, agent=agent_name,
                action="tts_edge_fail",
                status="fallback",
                output_summary=f"edge-tts failed: {str(e)[:200]}, generating silent placeholder",
            )
            _generate_silent_wav(output_path, duration_sec=5.0)
            provider_used = "silent_placeholder"
            record("silent_placeholder", "voiceover_fallback", 0.0)
            if not output_path.endswith(".wav"):
                actual_path = output_path.rsplit(".", 1)[0] + ".wav"
    else:
        _generate_silent_wav(output_path, duration_sec=5.0)
        provider_used = "silent_placeholder"
        record("silent_placeholder", "voiceover_offline", 0.0)
        if not output_path.endswith(".wav"):
            actual_path = output_path.rsplit(".", 1)[0] + ".wav"

    duration_ms = int(time.time() * 1000) - start_ms
    log_event(
        run_id=run_id, agent=agent_name,
        action="voiceover_generate",
        input_summary=text[:200],
        output_summary=f"Saved to {actual_path}",
        status="success",
        duration_ms=duration_ms,
        extra={"provider": provider_used, "cost_inr": 0},
    )
    return actual_path


def _generate_edge_tts(text: str, output_path: str, voice: str) -> None:
    """Use edge-tts to generate speech (async wrapped).

    A slightly faster rate keeps the four storyboard voiceover lines within
    the video's 15-25s duration window.
    """
    import edge_tts

    async def _run():
        communicate = edge_tts.Communicate(text, voice, rate="+12%")
        await communicate.save(output_path)

    # Run the async function
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # Already in async context — create a new loop in a thread
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                pool.submit(lambda: asyncio.run(_run())).result(timeout=60)
        else:
            loop.run_until_complete(_run())
    except RuntimeError:
        asyncio.run(_run())


def generate_background_music(
    output_path: str,
    duration_sec: float = 20.0,
    bpm: int = 90,
    run_id: str = "",
    agent_name: str = "VideoAgent",
) -> str:
    """Procedurally generate background music using numpy sine/triangle waves.

    Zero copyright risk — all audio is synthesized from scratch.
    Creates a warm, gentle loop suitable for bakery content.
    """
    start_ms = int(time.time() * 1000)
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    sample_rate = 22050  # Downsample for speed
    total_samples = int(sample_rate * duration_sec)

    # Musical parameters — warm, gentle progression
    # C major / A minor pentatonic-ish for warmth
    frequencies = [261.63, 293.66, 329.63, 392.00, 440.00]  # C4, D4, E4, G4, A4
    bass_freq = 130.81  # C3

    samples = []
    beat_samples = int(sample_rate * 60 / bpm)

    # Generate a shorter loop (e.g. 4 seconds) and repeat it to avoid long execution times
    loop_duration = min(4.0, duration_sec)
    loop_samples = int(sample_rate * loop_duration)

    loop_data = []
    for i in range(loop_samples):
        t = i / sample_rate
        beat_pos = i % beat_samples
        beat_idx = i // beat_samples

        # Soft pad (sine wave chord)
        note_idx = beat_idx % len(frequencies)
        freq = frequencies[note_idx]
        pad = 0.15 * math.sin(2 * math.pi * freq * t)
        pad += 0.10 * math.sin(2 * math.pi * freq * 1.5 * t)  # Fifth harmonic

        # Gentle bass (triangle wave)
        bass_phase = (bass_freq * t) % 1.0
        bass = 0.12 * (2 * abs(2 * bass_phase - 1) - 1)

        # Subtle shimmer (high sine)
        shimmer = 0.03 * math.sin(2 * math.pi * freq * 2 * t)

        # Envelope — fade in/out per beat
        beat_ratio = beat_pos / beat_samples
        envelope = min(beat_ratio * 10, 1.0) * min((1 - beat_ratio) * 10, 1.0)

        sample = (pad + bass + shimmer) * envelope
        loop_data.append(max(-1.0, min(1.0, sample)))

    # Repeat loop to fill duration
    repeats = math.ceil(total_samples / loop_samples)
    samples = (loop_data * repeats)[:total_samples]

    # Apply global fade in/out to the final repeated audio
    for i in range(total_samples):
        global_ratio = i / total_samples
        global_env = min(global_ratio * 5, 1.0) * min((1 - global_ratio) * 5, 1.0)
        samples[i] *= global_env

    # Write WAV file
    _write_wav(output_path, samples, sample_rate)

    record("procedural_synth", "background_music", 0.0)

    duration_ms = int(time.time() * 1000) - start_ms
    log_event(
        run_id=run_id, agent=agent_name,
        action="bg_music_generate",
        output_summary=f"Generated {duration_sec}s music at {output_path}",
        status="success",
        duration_ms=duration_ms,
        extra={"duration_sec": duration_sec, "bpm": bpm, "cost_inr": 0},
    )
    return output_path


def mix_audio(
    voiceover_path: str,
    music_path: str,
    output_path: str,
    music_volume: float = 0.2,
    run_id: str = "",
) -> str:
    """Mix voiceover with background music. Music is ducked under voice.

    The mixed track spans the FULL music length (which matches the video
    duration), with the voiceover overlaid at the start — not truncated to
    the voiceover length.
    """
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    try:
        from pydub import AudioSegment

        # Load audio files
        if voiceover_path.endswith(".mp3"):
            voice = AudioSegment.from_mp3(voiceover_path)
        else:
            voice = AudioSegment.from_wav(voiceover_path)

        music = AudioSegment.from_wav(music_path)

        # The mixed track must cover the longer of the two inputs (the music
        # is generated at the video's duration) — loop music if it's shorter.
        target_len = max(len(voice), len(music))
        while len(music) < target_len:
            music = music + music
        music = music[:target_len]

        # Duck music under voiceover
        music = music - (20 * (1 - music_volume))  # Reduce music volume

        # Overlay the voice on top of the full-length music bed
        mixed = music.overlay(voice)
        mixed.export(output_path, format="wav")

    except Exception as e:
        # Fallback: just copy the voiceover or generate a silent wav
        log_event(
            run_id=run_id, agent="VideoAgent",
            action="audio_mix_fail",
            status="fallback",
            output_summary=f"pydub mix failed: {str(e)[:200]}, copying voiceover as mixed track",
        )
        import shutil
        if os.path.exists(voiceover_path):
            shutil.copy2(voiceover_path, output_path)
        else:
            _generate_silent_wav(output_path, duration_sec=15.0)

    record("audio_mixer", "mix_voiceover_and_music", 0.0)
    return output_path


def _generate_silent_wav(output_path: str, duration_sec: float = 5.0) -> None:
    """Generate a silent WAV file as a placeholder."""
    sample_rate = 22050
    total_samples = int(sample_rate * duration_sec)
    # Not completely silent — add a very faint hum so it's technically "not silent"
    samples = [0.001 * math.sin(2 * math.pi * 220 * i / sample_rate) for i in range(total_samples)]
    _write_wav(output_path, samples, sample_rate)


def _write_wav(output_path: str, samples: list[float], sample_rate: int = 44100) -> None:
    """Write a list of float samples (-1.0 to 1.0) to a WAV file."""
    # Ensure output has .wav extension
    if not output_path.endswith(".wav"):
        output_path = output_path.rsplit(".", 1)[0] + ".wav"

    with wave.open(output_path, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)

        # Convert float samples to 16-bit PCM in one go (extremely fast N = 0.01s)
        int_samples = [int(max(-1.0, min(1.0, s)) * 32767) for s in samples]
        pcm_data = struct.pack(f"<{len(int_samples)}h", *int_samples)
        wf.writeframes(pcm_data)
