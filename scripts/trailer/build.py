"""Build the Reality Check trailer: one ffmpeg render per segment, then concat + audio mix."""
import json, os, subprocess, sys, hashlib
from pathlib import Path

D = Path(__file__).parent
SEG = D / 'seg'; SEG.mkdir(exist_ok=True)
TXT = D / 'txt'; TXT.mkdir(exist_ok=True)
FF = os.path.expanduser('~/.local/bin/ffmpeg')
RC = Path(os.path.expanduser('~/reality-check'))
CLIP = os.path.expanduser('~/Downloads/reality.mp4')
WEB = D / 'web'
FC = '/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf'
FA = '/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf'
W, H, FPS = 1920, 1080, 30
TL = json.load(open(D / 'timeline.json'))
DUR = {s['id']: s['dur'] for s in TL['segments']}
SRC = {s['id']: s.get('src') for s in TL['segments']}

def tf(text):
    text = text.replace('·', '|')
    p = TXT / (hashlib.md5(text.encode()).hexdigest()[:10] + '.txt'); p.write_text(text); return str(p)

def dt(text, size, x, y, a, b=None, font=FC, color='white', slide=0, box=None, spacing=0, shadow=True, fade=0.35):
    b = 9999 if b is None else b
    alpha = f"if(lt(t,{a}),0,if(lt(t,{a}+{fade}),(t-{a})/{fade},if(lt(t,{b}-0.3),1,if(lt(t,{b}),({b}-t)/0.3,0))))"
    xs = f"{x}+{slide}*pow(max(0,1-(t-{a})/0.7),3)" if slide else str(x)
    o = [f"fontfile='{font}'", f"textfile='{tf(text)}'", f"fontsize={size}", f"fontcolor={color}",
         f"x='{xs}'", f"y='{y}'", f"alpha='{alpha}'", f"enable='between(t,{a},{b})'"]
    if spacing: o.append(f'line_spacing={spacing}')
    if shadow: o += ['shadowcolor=black@0.65', 'shadowx=0', 'shadowy=5']
    if box: o += ['box=1', f'boxcolor={box}', 'boxborderw=16']
    return 'drawtext=' + ':'.join(o)

def flash(t, d=0.1): return f"drawbox=x=0:y=0:w=iw:h=ih:color=white@0.85:t=fill:enable='between(t,{t},{t + d})'"
GRAIN = 'noise=alls=5:allf=t,vignette=PI/5'
def bars(h=110): return f'drawbox=x=0:y=0:w=iw:h={h}:color=black:t=fill,drawbox=x=0:y=ih-{h}:w=iw:h={h}:color=black:t=fill'

def caption(lines, y=None):
    """lines: [(a, b, text)] narration subtitles, bottom centre."""
    y = y or H - 128
    return [dt(t, 40, '(w-text_w)/2', y, a, b, font=FA, box='black@0.55', shadow=False, fade=0.15) for a, b, t in lines]

def tag(text, a=0.2, color='0xE5484D', y=52):
    return dt(text, 30, 60, y, a, None, font=FA, box=f'{color}@0.92', shadow=False)

def run(name, inputs, fc, dur, out_label='[v]'):
    out = SEG / f'{name}.mp4'
    cmd = [FF, '-v', 'error', '-y'] + inputs + ['-filter_complex', fc, '-map', out_label, '-t', str(dur), '-r', str(FPS),
           '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-an', str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: print(name, 'FAILED\n', r.stderr[-3000:]); sys.exit(1)
    print('built', name)

def cover(lbl_in, lbl_out, extra=''):
    return f"{lbl_in}scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}{(',' + extra) if extra else ''}{lbl_out}"

def kenburns(d, z=0.06):
    return f"scale=w='{W}*(1+{z}*t/{d})':h=-2:eval=frame,crop={W}:{H}"

# ---------------------------------------------------------------- segments
def cold():
    d = DUR['cold']
    look = "setpts=1.6*PTS,eq=brightness=-0.10:contrast=1.12:saturation=0.65"
    fc = (f"[0:v]{look},scale={W}:-2,crop={W}:{H},trim=0:8,setpts=PTS-STARTPTS[a];"
          f"[1:v]{look},scale={W}:-2,crop={W}:{H},trim=0:8,setpts=PTS-STARTPTS[b];"
          f"[a][b]concat=n=2:v=1[c];[c]{kenburns(d, 0.08)},fade=in:st=0:d=1.2,{GRAIN},{bars()},"
          + ','.join([
              dt('AI-GENERATED FORECAST · FASTPAN2 WORLD MODEL', 26, 'w-text_w-60', 140, 0.6, None, font=FA, color='0xFFE07A', shadow=False),
              dt('EVERY SELF-DRIVING CAR', 120, '(w-text_w)/2', '(h-text_h)/2', 0.8, 3.8, slide=0),
              dt('EVERY DELIVERY ROBOT', 120, '(w-text_w)/2', '(h-text_h)/2', 4.2, 7.6),
              dt('IS IMAGINING THE NEXT FIVE SECONDS.', 104, '(w-text_w)/2', '(h-text_h)/2', 8.4, 11.6),
              dt('BUT WHO CHECKS IF IT IS RIGHT?', 120, '(w-text_w)/2', '(h-text_h)/2', 12.2, 15.7, color='0xFF6B64'),
          ]) + '[v]')
    run('cold', ['-i', str(RC / 'web/about/forecast.mp4'), '-i', str(RC / 'web/about/forecast-robot.mp4')], fc, d)

def logo_card(name, d, sub_lines, big=230, flash_in=True, fade_out=None):
    """REALITY CHECK with a purple glow."""
    y = 'h/2-190'
    fc = (f"color=c=0x07080b:s={W}x{H}:d={d}:r={FPS}[bg];[bg]"
          + dt('REALITY CHECK', big, '(w-text_w)/2', y, 0.0, None, color='0x8F6BFF', shadow=False, fade=0.6) + ",gblur=sigma=28,"
          + dt('REALITY CHECK', big, '(w-text_w)/2', y, 0.0, None, color='white', fade=0.3) + ','
          + ','.join(dt(t, s, '(w-text_w)/2', yy, a, None, font=f, color=c) for t, s, yy, a, f, c in sub_lines)
          + f",scale=w='{W}*(1+0.10*exp(-3*t))':h=-2:eval=frame,crop={W}:{H},{GRAIN},{bars()}"
          + (',fade=in:st=0:d=0.35:color=white' if flash_in else '')
          + (f',fade=out:st={fade_out}:d={d - fade_out}' if fade_out else '') + '[v]')
    run(name, [], fc, d)

def title():
    logo_card('title', DUR['title'], [
        ('WORLD MODELS, CHECKED AGAINST THE REAL STREET', 48, 'h/2+90', 1.0, FA, '0xC9CFDB')])

def end():
    d = DUR['end']
    logo_card('end', d, [
        ('FILM THE STREET.  CHECK THE FUTURE.', 62, 'h/2+80', 1.2, FC, '0x5EE39A'),
        ('Phone app  ·  Team dashboard  ·  Live map  ·  What-if replays', 34, 'h/2+175', 2.4, FA, '0xC9CFDB'),
        ('FastPAN2 world model  ·  built and filmed live in San Francisco', 28, 'h/2+235', 3.2, FA, '0x8D95A7'),
        ('Generated clips are illustrations, not evidence. Rewards shown are pilot estimates.', 24, 'h-170', 3.8, FA, '0x6D7588'),
    ], fade_out=d - 2.6)

def chapter(name, num, head, sub, still):
    d = DUR[name]
    fc = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},gblur=sigma=40,eq=brightness=-0.32:saturation=1.3,"
          f"{kenburns(d, 0.05)},"
          + dt(num, 360, 150, 'h/2-260', 0.0, None, color='0xA98BFF@0.35', shadow=False, fade=0.3) + ','
          + dt(head, 150, 160, 'h/2-40', 0.15, None, slide=-80) + ','
          + dt(sub, 44, 168, 'h/2+120', 0.5, None, font=FA, color='0xC9CFDB', slide=-60) + ','
          + f"drawbox=x=160:y=ih/2-70:w=180:h=8:color=0xA98BFF:t=fill,"
          + f"{GRAIN},fade=in:st=0:d=0.25:color=white,fade=out:st={d - 0.3}:d=0.3[v]")
    run(name, ['-loop', '1', '-t', str(d), '-i', still], fc, d)

def phone(name, head, sub, caps, side, chip='LIVE · SAN FRANCISCO'):
    d, s = DUR[name], SRC[name]
    fgx = 230 if side == 'left' else W - 230 - 536
    tx = 870 if side == 'left' else 150
    nl = head.count('\n') + 1; hy = 400 - (nl - 2) * 70
    fc = (f"[0:v]split[a][b];"
          f"[a]scale={W}:-2,crop={W}:{H},gblur=sigma=36,eq=brightness=-0.22:saturation=1.25[bg];"
          f"[b]scale=-2:940,pad=iw+8:ih+8:4:4:color=0xEEEEEE[fg];"
          f"[bg][fg]overlay=x={fgx}:y=(H-h)/2,"
          + ','.join([tag(chip),
                      f"drawbox=x={tx}:y={hy - 30}:w=150:h=8:color=0xA98BFF:t=fill",
                      dt(head, 128, tx, hy, 0.25, None, slide=90 if side == 'left' else -90, spacing=4),
                      dt(sub, 40, tx + 4, hy + nl * 132 + 36, 0.7, None, font=FA, color='0xC9CFDB', spacing=12)]
                     + caption(caps)) + f",{GRAIN}[v]")
    run(name, ['-ss', str(s), '-t', str(d + 0.2), '-i', CLIP], fc, d)

def web(name, src, ss, speed, head, sub, chip, chip_color='0x4AA3FF', z=0.05):
    d = DUR[name]
    fc = (f"[0:v]setpts=PTS/{speed},scale={W}:{H},{kenburns(d, z)},"
          f"drawbox=x=0:y=ih-340:w=iw:h=90:color=0x07080b@0.6:t=fill,drawbox=x=0:y=ih-250:w=iw:h=250:color=0x07080b@1.0:t=fill,"
          f"drawbox=x=90:y=ih-205:w=8:h=128:color=0xA98BFF:t=fill,"
          + ','.join([tag(chip, color=chip_color, y='h-312'),
                      dt(head, 92, 125, 'h-212', 0.2, None, slide=-60),
                      dt(sub, 38, 128, 'h-108', 0.55, None, font=FA, color='0xC9CFDB')])
          + f",{GRAIN}[v]")
    run(name, ['-ss', str(ss), '-i', str(WEB / src)], fc, d)

def whatifs():
    d = DUR['whatifs']
    fc = (f"[0:v]setpts=1.6*PTS,split[a][b];"
          f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},gblur=sigma=30,eq=brightness=-0.3[bg];"
          f"[b]scale={W - 120}:-2[fg];[bg][fg]overlay=x=60:y=(H-h)/2+30,"
          + ','.join([tag('AI-GENERATED · WHAT-IF REPLAYS', color='0x7C5CFF'),
                      dt('SAME MOMENT. DIFFERENT DECISIONS.', 104, '(w-text_w)/2', 150, 0.2, None),
                      dt('BRAKE AT 1 s  ·  CLEAR', 40, 90, 'h/2-165', 0.9, None, font=FA, color='0x5EE39A'),
                      dt('BRAKE AT 2 s  ·  CLEAR', 40, 90 + 600, 'h/2-165', 1.3, None, font=FA, color='0x5EE39A'),
                      dt('LANE LEFT  ·  CLEAR', 40, 90 + 1200, 'h/2-165', 1.7, None, font=FA, color='0x5EE39A'),
                      dt('Same start frame, same seed — only the driver\'s action changes', 38, '(w-text_w)/2', 'h-190', 1.2, None, font=FA, color='0xC9CFDB')])
          + f",{GRAIN}[v]")
    run('whatifs', ['-i', str(RC / 'web/about/whatifs.mp4')], fc, d)

def verdict():
    d = DUR['verdict']
    pw = 900
    rows = [('MATCH', 'the person moves aside', '0x5EE39A'), ('MATCH', 'crossing agents appear', '0x5EE39A'),
            ('MISS', 'a car crossed the robot\'s path — the AI imagined none', '0xFF6B64'),
            ('MATCH', 'the robot keeps moving', '0x5EE39A'), ('MATCH', 'it crosses the road', '0x5EE39A')]
    parts = [tag('THE VERDICT · MONTGOMERY ST, SAN FRANCISCO', color='0xE5484D'),
             dt('AI IMAGINED', 44, 60, 175, 0.2, None, font=FA, color='white', box='0x7C5CFF@0.95', shadow=False),
             dt('REALITY', 44, 60 + pw + 40, 175, 0.5, None, font=FA, color='black', box='0x5EE39A@0.95', shadow=False),
             dt('MATCH SCORE', 40, 70, 760, 4.0, None, font=FA, color='0xC9CFDB'),
             dt('67', 210, 62, 800, 4.0, None, color='0xF0B43A', fade=0.08),
             flash(4.0, 0.1)]
    for i, (k, t, c) in enumerate(rows):
        a = 5.6 + i * 0.7
        parts.append(dt(k, 38, 400, 790 + i * 54, a, None, font=FA, color=c, fade=0.15))
        parts.append(dt(t, 38, 540, 790 + i * 54, a, None, font=FA, color='white', fade=0.15))
    slow = f'setpts={d / 5.0:.3f}*PTS'
    fc = (f"color=c=0x0b0d11:s={W}x{H}:d={d}:r={FPS}[bg];"
          f"[0:v]{slow},scale={pw}:-2,pad=iw+6:ih+6:3:3:color=0x7C5CFF[l];"
          f"[1:v]{slow},scale={pw}:-2,pad=iw+6:ih+6:3:3:color=0x5EE39A[r];"
          f"[bg][l]overlay=x=60:y=230[t1];[t1][r]overlay=x={60 + pw + 40}:y=230,"
          + ','.join(parts) + f",{GRAIN},fade=in:st=0:d=0.2[v]")
    run('verdict', ['-i', str(RC / 'web/about/forecast-robot.mp4'), '-i', str(RC / 'data/20261213-152003-bd26/real.mp4')], fc, d)

def montage():
    d = DUR['montage']; cuts = [25.0, 63.0, 67.5, 90.5, 97.0]
    ins, chains = [], []
    for i, s in enumerate(cuts):
        ins += ['-ss', str(s), '-t', '1.25', '-i', CLIP]
        chains.append(f"[{i}:v]scale={W}:-2,crop={W}:{H},trim=0:1.2,setpts=PTS-STARTPTS,eq=contrast=1.15:saturation=1.2[m{i}]")
    fc = (';'.join(chains) + ';' + ''.join(f'[m{i}]' for i in range(len(cuts))) + f'concat=n={len(cuts)}:v=1[c];[c]'
          + f"{kenburns(d, 0.08)},drawbox=x=0:y=0:w=iw:h=ih:color=black@0.35:t=fill,"
          + ','.join([flash(i * 1.2, 0.07) for i in range(len(cuts))]
                     + [dt('FILM THE STREET.', 190, '(w-text_w)/2', '(h-text_h)/2', 0.1, 3.0, fade=0.1),
                        dt('CHECK THE FUTURE.', 190, '(w-text_w)/2', '(h-text_h)/2', 3.05, None, color='0x5EE39A', fade=0.1)])
          + f",{GRAIN},{bars()}[v]")
    run('montage', ins, fc, d)

# ---------------------------------------------------------------- stills for chapter cards
def still(src, t, out):
    subprocess.run([FF, '-v', 'error', '-y', '-ss', str(t), '-i', src, '-frames:v', '1', str(out)], check=True)

BUILD = {
    'cold': cold, 'title': title,
    'hero': lambda: web('hero', 'about_hero.webm', 2.0, 2.0, 'A WORLD MODEL IMAGINES THE FUTURE', 'FastPAN2 sees one real frame — and generates the next seconds', 'HOW IT WORKS', '0x7C5CFF'),
    'whatifs': whatifs,
    'ch1': lambda: chapter('ch1', '01', 'THE PHONE APP', 'Recorded live on the street in San Francisco', str(D / 'st_ch1.png')),
    'p_intro': lambda: phone('p_intro', 'ANYONE CAN\nCOLLECT', 'Car, bike, sidewalk-robot\nor delivery-robot view',
                             [(0.0, 3.0, 'As you can see, this is the app which I created'),
                              (3.0, 9.0, 'You can record a video to train the data for the car, or the sidewalk robots, or delivery robots'),
                              (9.0, 14.0, 'And for the bikes — so let\'s say I record this one, open the camera')], 'left'),
    'p_agent': lambda: phone('p_agent', 'AN AGENT\nGUIDES EVERY\nSHOT', 'Live directions, tilt and pace\nhints, a mini-map character', [
                             (0.0, 4.0, 'If I start recording, it gives the agent guiding you'),
                             (4.0, 8.0, 'and it gives the direction — where to go, how to record the video'),
                             (8.0, 11.0, 'As you can see, I am recording this video')], 'right'),
    'p_upload': lambda: phone('p_upload', 'UPLOADED\nIN ONE TAP', 'GPS location attached\nautomatically', [
                             (0.0, 5.0, 'So you can create this video and train it'),
                             (5.0, 9.0, 'and it will directly upload to my application'),
                             (9.0, 13.0, 'So if I go there — it is uploaded')], 'left'),
    'p_street': lambda: phone('p_street', 'FILM THE\nREAL STREET', 'Real traffic. Real signals.\nReal people.', [
                             (0.0, 3.0, 'We are waiting for the signal'),
                             (3.0, 7.0, 'As you can see, it will see all the cars going on there'),
                             (7.0, 10.0, 'This is happening in the real world'),
                             (10.0, 12.5, 'The agent is recording')], 'right'),
    'phones': lambda: web('phones', 'about_phones.webm', 2.0, 3.0, 'EARN FOR EVERY CLIP', 'Rewards and bounties for the scenes the model gets wrong  ·  pilot estimates', 'PHONE APP · REWARDS', '0x2FD07F'),
    'p_select': lambda: phone('p_select', 'CAR. BIKE.\nROBOT.', 'Pick the view, record\n8 to 20 seconds', [
                             (0.0, 3.0, 'You can do this in 10 seconds'),
                             (3.0, 6.0, 'Select it for bike or car, and upload it'),
                             (6.0, 8.0, 'So it has been uploaded here')], 'left'),
    'p_sees': lambda: phone('p_sees', 'EVERY AGENT\nIN VIEW', 'Signals, vehicles, pedestrians\nbecome questions for the AI', [
                             (0.0, 6.0, 'It learns all the signals and all the cars in the environment'),
                             (6.0, 8.3, 'and all the people')], 'right'),
    'p_mont': lambda: phone('p_mont', 'PINNED TO\nTHE BLOCK', 'Montgomery St,\nSan Francisco', [
                             (0.0, 2.2, 'This is happening live on Montgomery Street'),
                             (2.2, 5.0, 'So I upload this video — and it has been uploaded'),
                             (5.0, 8.6, 'with the location, Montgomery Street, right here')], 'left'),
    'ch2': lambda: chapter('ch2', '02', 'THE VERDICT', 'What the AI imagined, against what really happened', str(D / 'st_ch2.png')),
    'verdict': verdict,
    'sfmap': lambda: web('sfmap', 'sfmap.webm', 2.5, 1.2, 'EVERY CLIP ON THE LIVE MAP', 'Scored, geolocated, tagged with OpenStreetMap road context', 'WEB · SF LIVE MAP'),
    'ch3': lambda: chapter('ch3', '03', 'FOR AV & ROBOT TEAMS', 'Where does the model fail — and what should we film next?', str(D / 'st_ch3.png')),
    'hub': lambda: web('hub', 'hub.webm', 1.5, 1.0, 'ONE LINK FOR EVERYTHING', 'Live KPIs, open bounties, every tool in one hub', 'WEB · HUB'),
    'teams': lambda: web('teams', 'teams.webm', 2.0, 1.6, 'SEE WHERE THE MODEL FAILS', 'Miss rate per question  ·  scenario x conditions heatmap  ·  failure explorer', 'WEB · TEAM DASHBOARD'),
    'chat': lambda: web('chat', 'chat.webm', 2.5, 2.2, 'ASK THE DATA', 'An analyst assistant grounded in every scored clip', 'WEB · ANALYST ASSISTANT'),
    'biz': lambda: web('biz', 'about_biz.webm', 2.0, 2.4, 'SELL THE SCORING LAYER', 'How often the model\'s crash / no-crash call matched reality', 'BUSINESS CASE', '0xF0B43A'),
    'uses': lambda: web('uses', 'about_uses.webm', 1.5, 3.0, 'AV TEAMS  ·  ROBOT FLEETS  ·  INSURERS', 'Scenario ideation  ·  what-happens-next  ·  driver coaching', 'USE CASES', '0xF0B43A'),
    'montage': montage, 'end': end,
}

if __name__ == '__main__':
    still(CLIP, 63.0, D / 'st_ch1.png'); still(str(RC / 'data/20261213-152003-bd26/real.mp4'), 2.0, D / 'st_ch2.png'); still(str(WEB / 'teams.webm'), 6.0, D / 'st_ch3.png')
    only = sys.argv[1:]
    for s in TL['segments']:
        if not only or s['id'] in only: BUILD[s['id']]()
