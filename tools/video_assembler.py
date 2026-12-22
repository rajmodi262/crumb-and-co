"""Video assembler — creates short-form vertical videos from stills + audio.

Input: list of images + audio + captions
Output: 15-25s vertical video (1080x1920, mp4, h264)
Method: ffmpeg subprocess → MoviePy (optional, only if installed) → minimal
        single-image ffmpeg fallback
Features: 3-5 frames, burned-in captions, crossfade transitions
"""

import os
import subprocess
import time
from typing import Optional

from tools.cost_tracker import record
from tools.trace_logger import log_event


def create_storyboard(
    plan_row: dict,
    output_dir: str,
    run_id: str = "",
) -> dict:
    """Create a storyboard document from a content plan row.

    Returns storyboard dict and writes storyboard.md to the output dir.
    """
    os.makedirs(output_dir, exist_ok=True)

    from tools.brand_context import get_brand
    brand = get_brand()

    topic = plan_row.get("topic", "Video Content")
    hook = plan_row.get("hook", "")
    content_idea = plan_row.get("content_idea", "")
    caption_direction = plan_row.get("caption_direction", "")
    cta = plan_row.get("cta", "DM us to order")

    # Create 4-frame storyboard
    storyboard = {
        "title": topic,
        "duration_sec": 20,
        "resolution": "1080x1920",
        "frames": [
            {
                "frame": 1,
                "duration_sec": 5,
                "visual": f"Opening shot — {hook}",
                "caption": hook,
                "voiceover": f"{hook}. Welcome to {brand['name']}.",
                "transition": "fade_in",
            },
            {
                "frame": 2,
                "duration_sec": 5,
                "visual": f"Product showcase — {content_idea[:80]}",
                "caption": content_idea[:60] if content_idea else "Made with love",
                "voiceover": caption_direction[:100] if caption_direction else "Every treat is baked fresh, same day, in our Pune kitchen.",
                "transition": "crossfade",
            },
            {
                "frame": 3,
                "duration_sec": 5,
                "visual": "Close-up detail / process shot",
                "caption": "100% Eggless • Baked Fresh Same-Day",
                "voiceover": "One hundred percent eggless. No compromise on taste. Baked fresh, same day.",
                "transition": "crossfade",
            },
            {
                "frame": 4,
                "duration_sec": 5,
                "visual": "Brand card with CTA",
                "caption": cta,
                "voiceover": f"{cta}. {brand['name']}, {brand['city']}.",
                "transition": "fade_out",
            },
        ],
    }

    # Write storyboard.md
    md_lines = [
        f"# Storyboard: {topic}\n",
        f"**Duration:** {storyboard['duration_sec']}s | **Resolution:** {storyboard['resolution']}\n",
        f"**Hook:** {hook}\n",
        "",
    ]
    for frame in storyboard["frames"]:
        md_lines.extend([
            f"## Frame {frame['frame']} ({frame['duration_sec']}s) — {frame['transition']}",
            f"- **Visual:** {frame['visual']}",
            f"- **Caption:** {frame['caption']}",
            f"- **Voiceover:** {frame['voiceover']}",
            "",
        ])

    storyboard_path = os.path.join(output_dir, "storyboard.md")
    with open(storyboard_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))

    return storyboard


def assemble_video(
    frame_images: list[str],
    audio_path: str,
    output_path: str,
    captions: Optional[list[str]] = None,
    frame_duration: float = 5.0,
    resolution: str = "1080x1920",
    run_id: str = "",
    agent_name: str = "VideoAgent",
    intro_clip: Optional[str] = None,
) -> str:
    """Assemble a video from still images + audio using ffmpeg.

    Args:
        frame_images: List of image file paths (3-5 frames)
        audio_path: Path to the mixed audio file
        output_path: Where to save the final mp4
        captions: List of caption strings (one per frame)
        frame_duration: Seconds per frame
        resolution: Video resolution as "WxH"
        run_id: Current run ID
        agent_name: Calling agent name
        intro_clip: Optional real AI video clip to open the reel with — the
            remaining storyboard beats use Ken Burns stills after it

    Returns:
        Path to the assembled video
    """
    start_ms = int(time.time() * 1000)
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    width, height = resolution.split("x")

    try:
        # Tier 1: cinematic assembly (real intro clip if provided + Ken Burns
        # zoompan stills + crossfades + caption fades)
        _assemble_cinematic_ffmpeg(
            frame_images, audio_path, output_path,
            captions or [], frame_duration,
            int(width), int(height),
            intro_clip=intro_clip,
        )
        provider = "ffmpeg_hybrid_real" if intro_clip else "ffmpeg_cinematic"
    except Exception as e_cine:
        log_event(
            run_id=run_id, agent=agent_name,
            action="video_cinematic_fail",
            status="fallback",
            output_summary=f"Cinematic assembly failed: {str(e_cine)[:200]}, trying simple ffmpeg",
        )
        try:
            # Tier 2: simple concat slideshow
            _assemble_with_ffmpeg(
                frame_images, audio_path, output_path,
                captions or [], frame_duration,
                int(width), int(height),
            )
            provider = "ffmpeg"
        except (subprocess.CalledProcessError, FileNotFoundError, Exception) as e:
            log_event(
                run_id=run_id, agent=agent_name,
                action="video_ffmpeg_fail",
                status="fallback",
                output_summary=f"ffmpeg failed: {str(e)[:200]}, trying MoviePy",
            )
            try:
                _assemble_with_moviepy(
                    frame_images, audio_path, output_path,
                    captions or [], frame_duration,
                    int(width), int(height),
                )
                provider = "moviepy"
            except Exception as e2:
                log_event(
                    run_id=run_id, agent=agent_name,
                    action="video_moviepy_fail",
                    status="fallback",
                    output_summary=f"MoviePy failed: {str(e2)[:200]}, creating minimal video",
                )
                _create_minimal_video(
                    frame_images, output_path,
                    frame_duration, int(width), int(height),
                )
                provider = "ffmpeg_minimal"

    record("video_assembler", f"video: {os.path.basename(output_path)}", 0.0)

    duration_ms = int(time.time() * 1000) - start_ms
    log_event(
        run_id=run_id, agent=agent_name,
        action="video_assemble",
        output_summary=f"Assembled {len(frame_images)} frames → {output_path}",
        status="success",
        duration_ms=duration_ms,
        extra={"provider": provider, "frames": len(frame_images), "cost_inr": 0},
    )
    return output_path


def _find_drawtext_font() -> Optional[str]:
    """Find a usable TTF font for ffmpeg's drawtext filter.

    On Windows ffmpeg has no fontconfig default, so drawtext fails with
    "Fontconfig error: Cannot load default config file" unless an explicit
    fontfile is provided. Returns None if no known font exists.
    """
    candidates = [
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/calibri.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/TTF/DejaVuSans.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def _ffmpeg_filter_path(path: str) -> str:
    """Escape a file path for use inside an ffmpeg filter option value."""
    return os.path.abspath(path).replace("\\", "/").replace(":", "\\:")


def _assemble_cinematic_ffmpeg(
    frame_images: list[str],
    audio_path: str,
    output_path: str,
    captions: list[str],
    frame_duration: float,
    width: int,
    height: int,
    intro_clip: Optional[str] = None,
) -> None:
    """Cinematic assembly: Ken Burns motion + crossfades + fading captions.

    Each still gets a slow zoompan (alternating push-in / lateral pan) computed
    on a 2x-upscaled source to avoid subpixel jitter, scenes are joined with
    xfade crossfades, and captions fade in/out with an alpha ramp. Total
    duration is preserved: n_frames * frame_duration.

    When intro_clip is provided (a real AI-generated video, usually landscape),
    it opens the reel with a blur-padded portrait treatment, and the stills
    fill the remaining runtime.
    """
    n_stills = len(frame_images)
    if n_stills == 0 and not intro_clip:
        raise RuntimeError("No frame images provided")

    fps = 25
    total = frame_duration * max(n_stills, 1)

    # Probe the intro clip's duration (if any)
    intro_d = 0.0
    if intro_clip:
        if not os.path.exists(intro_clip):
            raise RuntimeError(f"intro clip missing: {intro_clip}")
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", intro_clip],
            capture_output=True, text=True, timeout=30,
        )
        intro_d = float(probe.stdout.strip() or 0)
        if intro_d <= 0.5:
            raise RuntimeError("intro clip has no usable duration")
        intro_d = min(intro_d, total - 2.0)  # leave room for the stills

    # Segment durations: [intro?, still, still, ...] summing (with crossfade
    # overlaps) to exactly `total`.
    n_segs = n_stills + (1 if intro_clip else 0)
    fade = 0.6 if n_segs > 1 else 0.0
    still_budget = total + (n_segs - 1) * fade - intro_d
    still_d = still_budget / n_stills if n_stills else 0.0
    still_frames = max(int(round(still_d * fps)), fps)

    src_w, src_h = width * 2, height * 2  # oversample for smooth zoompan

    chains = []
    seg_durs: list[float] = []
    input_idx = 0

    if intro_clip:
        # Blur-padded portrait treatment for the (landscape) real AI clip:
        # blurred cover fill behind, sharp fit-width clip centered on top.
        chains.append(
            f"[{input_idx}:v]split=2[bgsrc][fgsrc];"
            f"[bgsrc]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},boxblur=22:2,setsar=1[bgb];"
            f"[fgsrc]scale={width}:-2,setsar=1[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,fps={fps},format=yuv420p[v0]"
        )
        seg_durs.append(intro_d)
        input_idx += 1

    for j in range(n_stills):
        seg_i = len(seg_durs)
        variant = j % 3
        if variant == 0:  # slow push-in, centered
            zp = (
                "zoompan=z='min(zoom+0.0009,1.15)'"
                ":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            )
        elif variant == 1:  # constant zoom, lateral pan left→right
            zp = (
                f"zoompan=z=1.12"
                f":x='(iw-iw/zoom)*on/{still_frames}':y='ih/2-(ih/zoom/2)'"
            )
        else:  # faster push-in, centered
            zp = (
                "zoompan=z='min(zoom+0.0013,1.2)'"
                ":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            )
        chains.append(
            f"[{input_idx}:v]scale={src_w}:{src_h}:force_original_aspect_ratio=increase,"
            f"crop={src_w}:{src_h},{zp}:d={still_frames}:s={width}x{height}:fps={fps},"
            f"setsar=1,format=yuv420p[v{seg_i}]"
        )
        seg_durs.append(still_d)
        input_idx += 1

    # Crossfade chain (offsets from cumulative visible durations)
    n = len(seg_durs)
    if n == 1:
        last_label = "v0"
    else:
        prev = "v0"
        for k in range(1, n):
            offset = sum(seg_durs[:k]) - k * fade
            out = f"x{k}" if k < n - 1 else "xv"
            chains.append(
                f"[{prev}][v{k}]xfade=transition=fade:duration={fade}:offset={offset:.3f}[{out}]"
            )
            prev = out
        last_label = "xv"

    # Captions with alpha fade — via textfile to avoid any escaping issues.
    # Caption i belongs to segment i (intro clip included).
    concat_dir = os.path.dirname(output_path)
    caption_files: list[str] = []
    font_file = _find_drawtext_font()
    draw_filters = []
    if font_file is not None:
        font_arg = _ffmpeg_filter_path(font_file)
        for i, caption in enumerate(captions[:n]):
            if not caption:
                continue
            caption_file = os.path.join(concat_dir, f"caption_{i}.txt")
            with open(caption_file, "w", encoding="utf-8") as cf:
                cf.write(caption)
            caption_files.append(caption_file)
            seg_start = sum(seg_durs[:i]) - i * fade
            s = max(seg_start + 0.3, 0.0)
            e = min(seg_start + seg_durs[i] - 0.3, total)
            alpha = (
                f"if(lt(t\\,{s + 0.4:.2f})\\,(t-{s:.2f})/0.4\\,"
                f"if(gt(t\\,{e - 0.4:.2f})\\,({e:.2f}-t)/0.4\\,1))"
            )
            draw_filters.append(
                f"drawtext=textfile='{_ffmpeg_filter_path(caption_file)}'"
                f":fontfile='{font_arg}'"
                f":fontsize=42:fontcolor=white"
                f":borderw=2:bordercolor=black@0.6"
                f":box=1:boxcolor=black@0.35:boxborderw=18"
                f":x=(w-text_w)/2:y=h-220"
                f":alpha='{alpha}'"
                f":enable='between(t,{s:.2f},{e:.2f})'"
            )

    if draw_filters:
        chains.append(f"[{last_label}]{','.join(draw_filters)}[vout]")
        last_label = "vout"

    filter_complex = ";".join(chains)

    cmd = ["ffmpeg", "-y"]
    if intro_clip:
        cmd.extend(["-i", intro_clip])
    for img in frame_images:
        cmd.extend(["-i", img])

    has_audio = bool(audio_path) and os.path.exists(audio_path)
    audio_input_idx = input_idx
    if has_audio:
        cmd.extend(["-stream_loop", "-1", "-i", audio_path])

    cmd.extend([
        "-filter_complex", filter_complex,
        "-map", f"[{last_label}]",
    ])
    if has_audio:
        cmd.extend(["-map", f"{audio_input_idx}:a", "-c:a", "aac", "-b:a", "128k"])

    cmd.extend([
        "-c:v", "libx264",
        "-preset", "fast",
        "-pix_fmt", "yuv420p",
        "-r", str(fps),
        "-t", str(total),
        output_path,
    ])

    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=300)
    except subprocess.CalledProcessError as e:
        stderr_tail = (e.stderr or b"").decode("utf-8", errors="replace")[-400:]
        raise RuntimeError(f"cinematic ffmpeg failed: {stderr_tail}") from e
    finally:
        for temp_file in caption_files:
            try:
                os.remove(temp_file)
            except OSError:
                pass


def _assemble_with_ffmpeg(
    frame_images: list[str],
    audio_path: str,
    output_path: str,
    captions: list[str],
    frame_duration: float,
    width: int,
    height: int,
) -> None:
    """Assemble video using raw ffmpeg subprocess calls."""
    # Create a concat file for ffmpeg
    concat_dir = os.path.dirname(output_path)
    concat_file = os.path.join(concat_dir, "concat_list.txt")

    with open(concat_file, "w", encoding="utf-8") as f:
        for img_path in frame_images:
            abs_path = os.path.abspath(img_path).replace("\\", "/")
            f.write(f"file '{abs_path}'\n")
            f.write(f"duration {frame_duration}\n")
        # Repeat last frame (ffmpeg concat demuxer quirk)
        if frame_images:
            abs_path = os.path.abspath(frame_images[-1]).replace("\\", "/")
            f.write(f"file '{abs_path}'\n")

    # Build ffmpeg command
    total_duration = frame_duration * len(frame_images)

    # Build filter for captions. fps=25 expands the sparse concat frames into a
    # constant-frame-rate stream so the video track truly spans the full
    # duration (otherwise the stream ends at the last frame's timestamp).
    filter_parts = [
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=F4E7D8,"
        f"setsar=1,fps=25"
    ]

    # Add caption drawtext filters. drawtext needs an explicit fontfile
    # (mandatory on Windows); captions are passed via textfile= so no
    # character escaping issues can break the filter graph. If no font is
    # available, skip burned-in captions rather than failing the whole video.
    font_file = _find_drawtext_font()
    caption_files: list[str] = []
    if font_file is not None:
        font_arg = _ffmpeg_filter_path(font_file)
        for i, caption in enumerate(captions):
            if not caption:
                continue
            caption_file = os.path.join(concat_dir, f"caption_{i}.txt")
            with open(caption_file, "w", encoding="utf-8") as cf:
                cf.write(caption)
            caption_files.append(caption_file)
            start_time = i * frame_duration
            end_time = (i + 1) * frame_duration
            filter_parts.append(
                f"drawtext=textfile='{_ffmpeg_filter_path(caption_file)}'"
                f":fontfile='{font_arg}'"
                f":fontsize=36:fontcolor=white"
                f":borderw=2:bordercolor=black"
                f":x=(w-text_w)/2:y=h-120"
                f":enable='between(t,{start_time},{end_time})'"
            )

    filter_str = ",".join(filter_parts)

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", concat_file,
    ]

    # Add audio if available
    has_audio = bool(audio_path) and os.path.exists(audio_path)
    if has_audio:
        # Loop the audio so short mixes still cover the full video duration;
        # -t below trims the output back to the exact video length.
        cmd.extend(["-stream_loop", "-1", "-i", audio_path])

    cmd.extend([
        "-vf", filter_str,
        "-c:v", "libx264",
        "-preset", "fast",
        "-pix_fmt", "yuv420p",
        "-t", str(total_duration),
    ])

    if has_audio:
        cmd.extend([
            "-c:a", "aac",
            "-b:a", "128k",
        ])

    cmd.append(output_path)

    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=120)
    finally:
        # Clean up temp filter inputs
        for temp_file in [concat_file, *caption_files]:
            try:
                os.remove(temp_file)
            except OSError:
                pass


def _assemble_with_moviepy(
    frame_images: list[str],
    audio_path: str,
    output_path: str,
    captions: list[str],
    frame_duration: float,
    width: int,
    height: int,
) -> None:
    """Assemble video using MoviePy."""
    from moviepy.editor import (
        AudioFileClip,
        CompositeVideoClip,
        ImageClip,
        TextClip,
        concatenate_videoclips,
    )

    clips = []
    for i, img_path in enumerate(frame_images):
        clip = ImageClip(img_path, duration=frame_duration)
        clip = clip.resize((width, height))

        # Add caption overlay
        if i < len(captions) and captions[i]:
            try:
                txt = TextClip(
                    captions[i],
                    fontsize=36,
                    color="white",
                    stroke_color="black",
                    stroke_width=2,
                    size=(width - 100, None),
                    method="caption",
                )
                txt = txt.set_duration(frame_duration)
                txt = txt.set_position(("center", height - 150))
                clip = CompositeVideoClip([clip, txt])
            except Exception:
                pass  # Skip caption if TextClip fails

        clips.append(clip)

    video = concatenate_videoclips(clips, method="compose")

    # Add audio
    if audio_path and os.path.exists(audio_path):
        try:
            audio = AudioFileClip(audio_path)
            if audio.duration > video.duration:
                audio = audio.subclip(0, video.duration)
            video = video.set_audio(audio)
        except Exception:
            pass

    video.write_videofile(
        output_path,
        fps=24,
        codec="libx264",
        audio_codec="aac",
        preset="fast",
        logger=None,
    )


def _create_minimal_video(
    frame_images: list[str],
    output_path: str,
    frame_duration: float,
    width: int,
    height: int,
) -> None:
    """Create a minimal video using just ffmpeg and a single image."""
    if not frame_images:
        raise RuntimeError("No frame images provided")

    # Use just the first image as a simple slideshow
    img = frame_images[0]
    total_duration = frame_duration * len(frame_images)

    cmd = [
        "ffmpeg", "-y",
        "-loop", "1",
        "-i", img,
        "-vf", f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
               f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=F4E7D8",
        "-c:v", "libx264",
        "-t", str(total_duration),
        "-pix_fmt", "yuv420p",
        "-preset", "ultrafast",
        output_path,
    ]
    subprocess.run(cmd, check=True, capture_output=True, timeout=60)
