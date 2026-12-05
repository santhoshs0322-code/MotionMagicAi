"""Run inside the API image with a persistent /demo mount; no user data is used."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from urllib.parse import urlsplit

import requests

ROOT = Path('/demo')
ENDPOINT = 'https://queue.fal.run/fal-ai/pixverse/v6/text-to-video'
PROMPT = ('A cinematic wide shot of an original magical floating island above soft clouds at sunset, '
          'a luminous purple crystal palace, flowing cyan and magenta light ribbons, sparkling waterfalls, '
          'camera slowly gliding forward, rich violet and deep blue colors, realistic beautiful lighting, '
          'smooth natural movement, no people, no text, no logos, no cuts.')


def save(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value), encoding='utf-8')
    temporary.replace(path)


def checked_url(value, queue=False):
    parsed = urlsplit(value)
    host = parsed.hostname or ''
    allowed = host == 'queue.fal.run' if queue else (host.endswith('.fal.media') or host == 'storage.googleapis.com')
    if parsed.scheme != 'https' or parsed.port not in (None, 443) or parsed.username or not allowed:
        raise RuntimeError('Unexpected provider URL; stopped without downloading.')
    return value


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    key = os.environ.get('MOTION_AI_FAL_KEY', '').strip()
    if not key:
        raise RuntimeError('MOTION_AI_FAL_KEY is missing in the API environment.')
    if not shutil.which('ffmpeg'):
        raise RuntimeError('ffmpeg is required in the API image.')
    record, intent = ROOT/'request.json', ROOT/'submission-started.json'
    headers = {'Authorization': 'Key '+key}
    if record.exists():
        request = json.loads(record.read_text())
    else:
        # Keep an intent before the only paid POST. An ambiguous submission is never retried.
        with intent.open('x') as target:
            json.dump({'endpoint': ENDPOINT, 'prompt': PROMPT, 'seconds': 5}, target)
        response = requests.post(ENDPOINT, headers=headers, json={
            'prompt': PROMPT, 'aspect_ratio': '16:9', 'resolution': '720p', 'duration': 5,
            'generate_audio_switch': False, 'generate_multi_clip_switch': False,
            'enable_safety_checker': True,
        }, timeout=(10, 60), allow_redirects=False)
        if response.status_code not in (200, 201, 202):
            raise RuntimeError('Provider submission rejected: HTTP '+str(response.status_code)+'. No automatic resubmission.')
        request = response.json()
        checked_url(request['status_url'], True)
        checked_url(request['response_url'], True)
        save(record, request)
    result_file = ROOT/'result.json'
    if result_file.exists():
        result = json.loads(result_file.read_text())
    else:
        deadline = time.monotonic()+900
        while True:
            response = requests.get(checked_url(request['status_url'], True), headers=headers, timeout=(10, 30), allow_redirects=False)
            response.raise_for_status()
            status = response.json().get('status')
            print('Sample generation:', status, flush=True)
            if status == 'COMPLETED':
                break
            if status not in ('IN_QUEUE', 'IN_PROGRESS'):
                raise RuntimeError('Unexpected provider status; saved request retained.')
            if time.monotonic() >= deadline:
                raise RuntimeError('Still processing. Rerun to resume this same request without paying again.')
            time.sleep(5)
        response = requests.get(checked_url(request['response_url'], True), headers=headers, timeout=(10, 30), allow_redirects=False)
        response.raise_for_status()
        result = response.json()
        save(result_file, result)
    sample = ROOT/'output-original.mp4'
    if not sample.exists():
        partial = ROOT/'output-download.tmp'
        with requests.get(checked_url(result['video']['url']), stream=True, timeout=(10, 60), allow_redirects=False) as response:
            response.raise_for_status()
            total = 0
            with partial.open('wb') as target:
                for block in response.iter_content(64*1024):
                    total += len(block)
                    if total > 100*1024*1024:
                        raise RuntimeError('Sample exceeds the 100 MB download limit.')
                    target.write(block)
        partial.replace(sample)
    intro = Path('/app/studio/static/motion_web/studio-intro.mp4')
    original = ROOT/'intro-original.mp4'
    if not original.exists():
        shutil.copyfile(intro, original)
    # Original generated result comes first, followed by the existing product tour.
    filters = ('[0:v]scale=960:540:force_original_aspect_ratio=decrease,pad=960:540:(ow-iw)/2:(oh-ih)/2,'
               'setsar=1,fps=24,trim=duration=5,setpts=PTS-STARTPTS[a];'
               '[1:v]scale=960:540,setsar=1,fps=24,setpts=PTS-STARTPTS[b];[a][b]concat=n=2:v=1:a=0[out]')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(sample), '-i', str(original),
                    '-filter_complex', filters, '-map', '[out]', '-an', '-c:v', 'libx264', '-crf', '25',
                    '-pix_fmt', 'yuv420p', '-threads', '2', '-movflags', '+faststart', str(ROOT/'studio-intro.mp4')], check=True)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-ss', '1', '-i', str(sample),
                    '-frames:v', '1', '-vf', 'scale=960:540:force_original_aspect_ratio=decrease,pad=960:540:(ow-iw)/2:(oh-ih)/2',
                    '-quality', '82', str(ROOT/'studio-intro-poster.webp')], check=True)
    print('Sample ready. Publish the two files in /demo, then rebuild the API image.', flush=True)


if __name__ == '__main__':
    try:
        main()
    except FileExistsError:
        raise SystemExit('A submission was started without a saved response. Check fal request history before another paid submission.')
