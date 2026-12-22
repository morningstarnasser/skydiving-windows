"""Real agents through the whole application: python -m pytest -m live

Needs the agents' own sign-ins and network. Pointer and keyboard are recorded, not moved.
Each agent gets a real screenshot plus a request that can only be answered through Iris's
reply format; a second request checks that the agent can read a picture.
"""
import pathlib, tempfile

import pytest
from PIL import Image, ImageDraw, ImageFont

from conftest import wait_until
from iris import agents

pytestmark = pytest.mark.live
READY = {a['id'] for a in agents.detect(refresh=True) if a['logged_in']}
AGENTS = ['direct', 'codex', 'claude', 'agy']


def _models():
    from iris import config
    return dict(config.DEFAULTS['models'])


@pytest.mark.parametrize('agent', AGENTS)
def test_agent_answers_through_iris_and_marks_the_screen(iris, agent):
    if agent not in READY:
        pytest.skip(f'{agent} is not signed in on this PC')
    app = iris.start(agent=agent, custom_cmd='', models=_models(), agent_timeout=150, max_steps=3)
    task = iris.run('Antworte mit dem einen Wort Hallo. Zeichne ausserdem einen Kreis mit Radius 40 um den '
                    'Punkt 200,200 und beende dann die Aufgabe.', timeout=320)
    assert task[3] == 'fertig', task
    assert 'hallo' in (task[6] or '').lower(), task[6]
    circles = [s for s in app.overlay.shapes if s['shape'] == 'circle']
    assert len(circles) == 1, 'the agent must have used @draw circle'
    assert iris.input.calls == [], 'nothing should have been clicked or typed'


@pytest.mark.parametrize('agent', AGENTS)
def test_agent_reads_a_picture(agent):
    if agent not in READY:
        pytest.skip(f'{agent} is not signed in on this PC')
    work = pathlib.Path(tempfile.mkdtemp(prefix=f'iris-live-{agent}-'))
    img = Image.new('RGB', (900, 300), '#241028')
    ImageDraw.Draw(img).text((70, 90), 'MANGO 4718', fill='#FF8FC0', font=ImageFont.truetype('arialbd.ttf', 110))
    img.save(work / 'screen.jpg')
    model = agents.model_for({'models': _models()}, agent) or None
    rc, out, err = agents.run(agent, 'The attached picture, also saved as screen.jpg in the current directory, shows '
                              'two words. Reply with exactly those words and nothing else.',
                              model=model, image=work / 'screen.jpg', workdir=work, timeout=200)
    assert rc == 0 and 'MANGO' in out.upper() and '4718' in out, (rc, out[-200:], err[-300:])
