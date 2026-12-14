"""Concat segments, build the narration track from reality.mp4, duck the score under it, mux."""
import json, os, subprocess
from pathlib import Path
D = Path(__file__).parent; FF = os.path.expanduser('~/.local/bin/ffmpeg'); CLIP = os.path.expanduser('~/Downloads/reality.mp4')
TL = json.load(open(D / 'timeline.json'))
lst = D / 'concat.txt'; lst.write_text(''.join(f"file '{D / 'seg' / (s['id'] + '.mp4')}'\n" for s in TL['segments']))
subprocess.run([FF, '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(lst), '-c', 'copy', str(D / 'video.mp4')], check=True)

ins, chains, t = [], [], 0.0
for s in TL['segments']:
    if s.get('src') is not None:
        i = len(ins) // 6
        ins += ['-ss', str(s['src']), '-t', str(s['dur']), '-i', CLIP]
        ms = int(t * 1000)
        chains.append(f"[{i}:a]aresample=48000,pan=stereo|c0=c0|c1=c0,highpass=f=110,lowpass=f=9000,"
                      f"acompressor=threshold=-24dB:ratio=4:attack=5:release=120:makeup=6,"
                      f"afade=t=in:d=0.08,afade=t=out:st={s['dur'] - 0.25}:d=0.25,adelay={ms}|{ms}[n{i}]")
    t += s['dur']
vo = json.load(open(D / 'vo.json'))
base = len(ins) // 6
for k, l in enumerate(vo):
    ins += ['-i', l['file']]
    ms = int(l['start'] * 1000)
    chains.append(f"[{base + k}:a]aresample=48000,"
                  f"bass=g=3:f=110,equalizer=f=3000:t=q:w=1:g=2,highpass=f=60,"
                  f"acompressor=threshold=-20dB:ratio=4:attack=3:release=150:makeup=4,"
                  f"aecho=0.8:0.6:45:0.07,pan=stereo|c0=c0|c1=c0,volume=1.35,adelay={ms}|{ms}[n{base + k}]")
n = len(chains)
music_i = base + len(vo)
fc = (';'.join(chains) + ';' + ''.join(f'[n{i}]' for i in range(n)) + f'amix=inputs={n}:normalize=0,apad=whole_dur={t},volume=1.6[vox];'
      f'[vox]asplit[v1][v2];'
      f'[{music_i}:a]aresample=48000,volume=0.9[mus];'
      f'[mus][v1]sidechaincompress=threshold=0.03:ratio=6:attack=30:release=450:makeup=1[duck];'
      f'[duck][v2]amix=inputs=2:normalize=0,alimiter=limit=0.95,loudnorm=I=-15:TP=-1.5:LRA=11[a]')
subprocess.run([FF, '-v', 'error', '-y'] + ins + ['-i', str(D / 'score.wav'), '-filter_complex', fc, '-map', '[a]',
                '-t', str(t), '-c:a', 'pcm_s16le', str(D / 'audio.wav')], check=True)
out = Path(os.path.expanduser('~/Downloads/Reality-Check-trailer.mp4'))
subprocess.run([FF, '-v', 'error', '-y', '-i', str(D / 'video.mp4'), '-i', str(D / 'audio.wav'), '-map', '0:v', '-map', '1:a',
                '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', '-shortest', str(out)], check=True)
print('wrote', out, round(t, 1), 's')
