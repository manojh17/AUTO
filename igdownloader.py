
import os
import asyncio
import tempfile
import logging
from pathlib import Path
from typing import Tuple, List

from pyrogram import Client, filters
from pyrogram.types import Message
import yt_dlp

# -------------- CONFIG ----------------
API_ID = 12854871            # your Telegram API ID
API_HASH = "22243531d2908439e7935c1d8c5966e1" # your Telegram API hash
BOT_TOKEN = "8236546353:AAFb2L3OAKsrbXULgvAfwKCC20G_Db1MM8I"  # BotFather token

# Optional: directory to store downloads temporarily
TMP_DIR = Path(tempfile.gettempdir()) / "insta_dl_bot"
TMP_DIR.mkdir(parents=True, exist_ok=True)

# Initialize Pyrogram client
bot = Client("insta_no_login_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

# Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# -------------- YT-DLP HELPERS --------------

def ytdlp_download(url: str, out_dir: str) -> Tuple[List[str], str]:
    """
    Downloads media for a public Instagram URL using yt-dlp.
    Returns (list_of_filepaths, caption_text_or_empty).
    This runs in a thread (blocking).
    """
    ydl_opts = {
        "outtmpl": os.path.join(out_dir, "%(id)s.%(ext)s"),
        "noplaylist": False,       # allow playlist/album handling
        "quiet": True,
        "no_warnings": True,
        "skip_download": False,
        "writesubtitles": False,
        "writeinfojson": True,     # save metadata json (to retrieve caption)
        "restrictfilenames": False,
        "no_color": True,
        # prefer best video quality (let yt-dlp pick best)
        "format": "bestvideo+bestaudio/best",
        # avoid large ffmpeg merging logs
        "merge_output_format": "mp4",
    }

    downloaded_files = []
    caption = ""

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        # This will download either a single post or an album (treated as playlist)
        info = ydl.extract_info(url, download=True)

        # info may be a playlist (album) or single entry
        entries = []
        if "entries" in info and info["entries"]:
            entries = info["entries"]
        else:
            entries = [info]

        for entry in entries:
            # the info JSON file saved will have the same base name as downloaded file
            # find the actual filename yt-dlp produced:
            # yt-dlp provides 'requested_downloads' or 'files' in entry; fallback to id/ext
            filename = None
            if entry.get("requested_downloads"):
                # requested_downloads often gives the final filename
                filename = entry["requested_downloads"][0].get("file")
            # fallback: build from id and ext
            if not filename:
                ext = entry.get("ext") or "mp4"
                id_ = entry.get("id") or entry.get("original_url", "")[-10:]
                candidate = Path(out_dir) / f"{id_}.{ext}"
                if candidate.exists():
                    filename = str(candidate)
                else:
                    # find any file in out_dir that starts with id_
                    for f in Path(out_dir).iterdir():
                        if str(f.stem).startswith(str(id_)):
                            filename = str(f)
                            break

            # try to pick a downloaded file from entry['files'] if available
            if not filename and entry.get("_filename"):
                filename = entry["_filename"]

            if filename and Path(filename).exists():
                downloaded_files.append(filename)
            else:
                # fallback: find recent files in out_dir (best-effort)
                # (this is defensive; normally yt-dlp returns proper filenames)
                files = sorted(Path(out_dir).iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
                if files:
                    downloaded_files.append(str(files[0]))

            # try to gather caption from metadata
            if not caption:
                # caption/text is usually in 'description' or 'title'
                caption = (entry.get("description") or entry.get("title") or "").strip()

    return downloaded_files, caption or ""

# -------------- BOT HANDLERS ----------------

@bot.on_message(filters.command("start"))
async def start(_, msg: Message):
    await msg.reply_text("🚀 Send a public Instagram post/reel/album URL and I'll download media + caption (no IG login required).")

@bot.on_message(filters.text & ~filters.command("start"))
async def handle_instagram(_, msg: Message):
    url = msg.text.strip().split()[0]
    if "instagram.com" not in url and "instagr.am" not in url:
        await msg.reply_text("❌ Please send a valid Instagram post/reel/album URL (public).")
        return

    status = await msg.reply_text("⏳ Preparing download...")

    # create a fresh temp dir per task to avoid collisions
    task_dir = TMP_DIR / f"task_{msg.id}"

    task_dir.mkdir(parents=True, exist_ok=True)

    try:
        # run blocking yt-dlp in a thread pool to avoid blocking the event loop
        loop = asyncio.get_event_loop()
        files, caption = await loop.run_in_executor(None, ytdlp_download, url, str(task_dir))

        if not files:
            await status.edit_text("❌ Could not extract media from that URL. Make sure the post is public and valid.")
            return

        await status.edit_text(f"⬇️ Downloaded {len(files)} item(s). Sending to you...")

        # send files (try photos first for images)
        for fp in files:
            try:
                lower = fp.lower()
                # Telegram has media-specific methods
                if lower.endswith((".jpg", ".jpeg", ".png", ".webp")):
                    # send as photo (caption only on first item to avoid repetition)
                    await msg.reply_photo(fp, caption=caption if files.index(fp) == 0 else None)
                elif lower.endswith((".mp4", ".mov", ".mkv")):
                    await msg.reply_video(fp, caption=caption if files.index(fp) == 0 else None)
                else:
                    # unknown extension, send as document
                    await msg.reply_document(fp, caption=caption if files.index(fp) == 0 else None)
            except Exception as send_err:
                logger.exception("Error sending file %s: %s", fp, send_err)
                # attempt to send as document as fallback
                try:
                    await msg.reply_document(fp, caption=caption if files.index(fp) == 0 else None)
                except Exception:
                    # if sending fails, note it
                    await msg.reply_text(f"⚠️ Failed to send file: {Path(fp).name}")

        await status.delete()

    except Exception as e:
        logger.exception("Download error: %s", e)
        await status.edit_text(f"❌ Error while downloading: {e}")
    finally:
        # cleanup downloaded files & task dir
        try:
            for f in task_dir.iterdir():
                try:
                    f.unlink()
                except Exception:
                    pass
            task_dir.rmdir()
        except Exception:
            pass

# -------------- RUN BOT ----------------

if __name__ == "__main__":
    print("🤖 Insta downloader bot (no login) is starting...")
    bot.run()
