#!/usr/bin/env python3
"""오늘의 3문장 원어민 음성을 다시 만들어 학습기 HTML 안에 넣습니다.

사용법:
    python3 work/eng_pages/tools/refresh_audio.py                 # work/eng_pages/index.html
    python3 work/eng_pages/tools/refresh_audio.py <파일경로>

매일 문장을 바꾼 뒤 이 스크립트를 한 번 돌리면, 앱 안 미리보기처럼
기기 음성(speechSynthesis)이 막히는 곳에서도 '천천히 듣기 / 보통 듣기 /
세 문장 이어 듣기'에서 소리가 납니다.

- 문장은 HTML 의 `id: "daily"` 세트 `sentences` 배열에서 `en:` 값으로 읽습니다.
- 음성: edge-tts en-US-JennyNeural, 보통 -5% / 천천히 -35%
- ffmpeg 로 48kbps · 24kHz · mono 로 줄여 넣습니다(파일 크기 절약).
- `US` 는 '유에스'로 읽히도록 음성에서만 `U.S.` 로 바꿔 읽습니다(화면 표시는 그대로).
"""
import base64
import os
import re
import subprocess
import sys
import tempfile

VOICE = "en-US-JennyNeural"
RATES = {"normal": "-5%", "slow": "-35%"}
START = "  var AUDIO = {"
END = "\n  };\n"


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def daily_sentences(html):
    """`id: "daily"` 세트의 문장(en)만 순서대로 뽑습니다."""
    start = html.find('id: "daily"')
    if start < 0:
        raise SystemExit("daily 세트를 찾지 못했어요.")
    # 다음 세트(`id: "..."`)가 시작되기 전까지만 봅니다.
    # (예전에는 400자 안의 `]`로 끝을 판단했는데, tip이 길면 다음 세트 문장까지 새어 들어갔어요.)
    nxt = html.find('id: "', start + len('id: "daily"'))
    seg = html[start:nxt] if nxt > 0 else html[start:start + 12000]
    en_block = seg[seg.find("sentences: ["):]
    out = re.findall(r'\n\s*en: "(.*?)",', en_block)
    if not out:
        raise SystemExit("문장(en)을 읽지 못했어요.")
    return out


def tts_text(en):
    """화면 표시는 그대로, 읽기만 자연스럽게."""
    t = en
    t = re.sub(r"\bUS\b", "U.S.", t)
    t = re.sub(r"\bUK\b", "U.K.", t)
    return t


def make_clip(text, rate, workdir):
    import asyncio
    import edge_tts

    raw = os.path.join(workdir, "raw.mp3")
    opt = os.path.join(workdir, "opt.mp3")
    asyncio.run(edge_tts.Communicate(text, VOICE, rate=rate).save(raw))
    subprocess.run(
        [ffmpeg_exe(), "-y", "-loglevel", "error", "-i", raw,
         "-codec:a", "libmp3lame", "-b:a", "48k", "-ar", "24000", "-ac", "1",
         "-map_metadata", "-1", "-write_xing", "0", opt],
        check=True)
    with open(opt, "rb") as f:
        return "data:audio/mpeg;base64," + base64.b64encode(f.read()).decode()


def build_block(sentences, workdir):
    rows = []
    for i, en in enumerate(sentences):
        clips = {kind: make_clip(tts_text(en), rate, workdir) for kind, rate in RATES.items()}
        rows.append(
            '    "daily-%d": {\n      for: "%s",\n      slow: "%s",\n      norm: "%s"\n    }'
            % (i, en.replace('"', '\\"'), clips["slow"], clips["normal"]))
    return "  var AUDIO = {\n" + ",\n".join(rows) + "\n  };\n"


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "index.html")
    html = open(path, encoding="utf-8").read()
    sentences = daily_sentences(html)
    print("문장 %d개: %s" % (len(sentences), " / ".join(sentences)))

    with tempfile.TemporaryDirectory() as td:
        block = build_block(sentences, td)

    i = html.find(START)
    if i < 0:
        print("AUDIO 블록이 없어 새로 넣습니다.")
        anchor = "  /* ---------------- 원어민 음성"
        j = html.find(anchor)
        if j < 0:
            anchor = "  /* ---------------- 소리 내어 읽기"
            j = html.find(anchor)
        if j < 0:
            raise SystemExit("넣을 자리를 찾지 못했어요.")
        html = html[:j] + block + "\n" + html[j:]
    else:
        k = html.find(END, i)
        if k < 0:
            raise SystemExit("AUDIO 블록의 끝을 찾지 못했어요.")
        html = html[:i] + block + html[k + len(END):]

    open(path, "w", encoding="utf-8").write(html)
    print("완료:", path, len(html.encode()), "bytes")


if __name__ == "__main__":
    main()
