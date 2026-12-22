"""Scripted stand-in for an agent CLI, driven by the JSON file named in IRIS_FAKE_PLAN.

Plan: {"replies": ["text", {"text": "...", "sleep": 2}], "exit": 0}
Each call answers with the next reply (the last one repeats) and stores the prompt it
received as prompt_N.md plus meta_N.json next to the plan, so tests can inspect them.
"""
import json, os, pathlib, sys, time

sys.stdout.reconfigure(encoding='utf-8')
sys.stdin.reconfigure(encoding='utf-8')
plan_path = pathlib.Path(os.environ['IRIS_FAKE_PLAN'])
plan = json.loads(plan_path.read_text(encoding='utf-8'))
box = plan_path.parent
n = len(list(box.glob('prompt_*.md'))) + 1
(box / f'prompt_{n}.md').write_text(sys.stdin.read(), encoding='utf-8')
image = pathlib.Path(os.environ.get('IRIS_IMAGE') or 'missing')
(box / f'meta_{n}.json').write_text(json.dumps({
    'pid': os.getpid(), 'image': str(image), 'image_bytes': image.stat().st_size if image.is_file() else 0,
    'cwd': os.getcwd()}), encoding='utf-8')
replies = plan.get('replies') or ['']
reply = replies[min(n, len(replies)) - 1]
if isinstance(reply, dict):
    time.sleep(reply.get('sleep', 0))
    reply = reply.get('text', '')
sys.stdout.write(reply)
sys.stdout.flush()
sys.exit(plan.get('exit', 0))
