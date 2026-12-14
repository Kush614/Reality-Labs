"""Trailer narrator: one TTS line per slot, fitted to the slot, placed by absolute start time."""
import json, os, subprocess, sys
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

D = Path(__file__).parent; VO = D / 'vo'; VO.mkdir(exist_ok=True)
load_dotenv(os.path.expanduser('~/reality-check/.env'))
FF = os.path.expanduser('~/.local/bin/ffmpeg'); FP = os.path.expanduser('~/.local/bin/ffprobe')
TL = json.load(open(D / 'timeline.json')); S = {}; t = 0.0
for s in TL['segments']: S[s['id']] = t; t += s['dur']

# (segment, offset into segment, latest end offset, line)
LINES = [
    ('cold', 0.7, 4.0, 'Every self-driving car...'),
    ('cold', 4.2, 7.8, 'every delivery robot...'),
    ('cold', 8.3, 11.9, 'is imagining the next five seconds.'),
    ('cold', 12.2, 15.8, 'But who checks... if it is right?'),
    ('title', 0.6, 4.6, 'Reality Check.'),
    ('hero', 0.4, 7.8, 'A world model sees one real frame of the street... and imagines what happens next.'),
    ('whatifs', 0.3, 7.8, 'Same moment. Different decisions. Every possible future... played out.'),
    ('ch1', 0.2, 2.9, 'It starts on the street.'),
    ('phones', 0.3, 7.8, 'Every clip earns a reward. And the moments the model gets wrong... pay the most.'),
    ('ch2', 0.3, 2.9, 'Then... the verdict.'),
    ('verdict', 0.5, 3.8, 'The AI imagined the road ahead.'),
    ('verdict', 4.1, 5.6, 'Reality answered.'),
    ('verdict', 6.0, 11.8, 'It saw the person step aside. It never saw the car coming.'),
    ('sfmap', 0.3, 7.8, 'Every clip... scored, and pinned to the block it came from.'),
    ('ch3', 0.2, 2.9, 'And for the teams building the future...'),
    ('hub', 0.4, 7.6, 'One link. Every tool.'),
    ('teams', 0.4, 11.6, 'See exactly where the model fails. Which questions. Which streets. Which conditions.'),
    ('chat', 0.4, 9.6, 'Ask the data anything... and get answers grounded in every clip.'),
    ('biz', 0.3, 8.8, 'Generating the future is easy. Knowing when it was right... is everything.'),
    ('uses', 0.2, 5.8, 'For AV teams. Robot fleets. Insurers.'),
    ('montage', 0.15, 2.9, 'Film the street.'),
    ('montage', 3.1, 5.9, 'Check the future.'),
    ('end', 0.8, 4.5, 'Reality Check.'),
]
STYLE = ("Voice: a warm, deep, natural human movie-trailer narrator, like a real voice actor in a modern tech film trailer. "
         "Delivery: natural conversational rhythm at a confident, energetic pace; smooth and fluid, not robotic, not over-enunciated. "
         "Short natural pauses only at ellipses. Emotion: intrigue at the start, rising excitement and pride later.")

def dur(p): return float(subprocess.run([FP, '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(p)], capture_output=True, text=True).stdout)

def main():
    c = OpenAI(); out = []
    for i, (seg, off, end, text) in enumerate(LINES):
        raw = VO / f'{i:02d}_raw2.wav'
        if not raw.exists():
            r = c.audio.speech.create(model='gpt-4o-mini-tts', voice='onyx', input=text, instructions=STYLE, response_format='wav')
            raw.write_bytes(r.content)
        # trim silence at both ends
        trimmed = VO / f'{i:02d}.wav'
        subprocess.run([FF, '-v', 'error', '-y', '-i', str(raw), '-af',
                        'silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse',
                        str(trimmed)], check=True)
        d, slot = dur(trimmed), end - off
        tempo = max(1.07, d / slot)
        if tempo > 1.0:
            fitted = VO / f'{i:02d}_fit.wav'
            subprocess.run([FF, '-v', 'error', '-y', '-i', str(trimmed), '-af', f'atempo={min(tempo, 1.35):.3f}', str(fitted)], check=True)
            trimmed = fitted
        out.append({'file': str(trimmed), 'start': round(S[seg] + off, 3), 'dur': round(dur(trimmed), 2), 'slot': slot, 'tempo': round(tempo, 2), 'text': text})
        print(f"{S[seg] + off:7.2f}  {dur(trimmed):5.2f}/{slot:4.1f}s  x{tempo:.2f}  {text}")
    json.dump(out, open(D / 'vo.json', 'w'), indent=1)

if __name__ == '__main__': main()
