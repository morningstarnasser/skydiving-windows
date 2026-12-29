"""Overlay lifetime."""
from conftest import pump, wait_until


def test_drawings_disappear_after_six_seconds_without_input(iris):
    app = iris.start()
    iris.plan('@draw circle 120,130,24\n@draw box 277,508,740,766 green\n@done')
    iris.run('Markiere die Stelle.')
    assert app.overlay.isVisible() and len(app.overlay.shapes) == 2
    pump(5000)
    assert app.overlay.isVisible() and len(app.overlay.shapes) == 2
    wait_until(lambda: not app.overlay.shapes and not app.overlay.isVisible(), 2, 'automatic removal')


def test_group_timeout_restarts_and_preserves_notes_and_review(iris):
    overlay = iris.start().overlay
    overlay._drawing_timer.setInterval(600)
    overlay.add_shape(dict(shape='arrow', x=20, y=30, x2=60, y2=75))
    pump(400)
    overlay.add_shape(dict(shape='label', x=60, y=75, text='Hier'))
    overlay.add_shape(dict(shape='note', text='Merken', size=30))
    overlay.add_shape(dict(shape='review', x=120, y=210, r=16, text='Senden'))
    pump(340)
    assert len(overlay.shapes) == 4
    wait_until(lambda: len(overlay.shapes) == 2, 1)
    assert [s['shape'] for s in overlay.shapes] == ['note', 'review'] and overlay.isVisible()
    overlay.end_review()
    overlay.add_shape(dict(shape='line', x=20, y=30, x2=60, y2=75))
    overlay.erase()
    assert not overlay._drawing_timer.isActive() and not overlay.isVisible()
