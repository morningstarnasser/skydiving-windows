"""Keep the fast path equivalent to the original screen and model selection paths."""
import threading

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from conftest import wait_until
from iris import agents, capture


@pytest.mark.parametrize('calm', [False, True])
def test_first_visible_editor_accepts_keys_and_quick_reopen(iris, calm):
    panel = iris.start().panel
    panel.calm = calm
    panel.open_composer()
    panel.close_composer()
    panel.open_composer()
    wait_until(lambda: panel.editor.isVisible() and panel.isActiveWindow())
    assert panel.editor.hasFocus()
    QTest.keyClick(iris.qt.focusWidget(), Qt.Key.Key_A)
    assert panel.editor.toPlainText() == 'a'


def test_composer_warms_catalogue_once_without_blocking_editor(iris, monkeypatch):
    started, release, calls = threading.Event(), threading.Event(), []

    def fetch(timeout=5):
        calls.append(timeout)
        started.set()
        return ['claude/test'] if release.wait(4) else []

    monkeypatch.setattr(agents, '_lists', {})
    monkeypatch.setattr(agents, '_fetch_proxy_routes', fetch)
    app = iris.start(agent='direct', models={'direct': 'claude/test'})
    try:
        app.toggle_composer()
        wait_until(lambda: started.is_set() and app.panel.editor.hasFocus(), 2)
        agents.warm_proxy_routes()
    finally:
        release.set()
    assert agents.resolve_model(app.cfg, 'direct') == ('claude/test', '')
    assert calls == [1]


@pytest.mark.parametrize('angle,point', [(None, (75, 40)), (0, (75, 40)), (90, (50, 65)), (-90, (50, 15))])
def test_ocr_points_rotate_around_image_center(angle, point):
    from iris import sight
    assert sight._ocr_point(75, 40, 100, 80, angle) == pytest.approx(point)


def test_failed_warmup_does_not_cache_an_empty_list(monkeypatch):
    started = threading.Event()

    def fetch(timeout=5):
        started.set()
        return [] if timeout == 1 else ['claude/test']

    monkeypatch.setattr(agents, '_lists', {})
    monkeypatch.setattr(agents, '_fetch_proxy_routes', fetch)
    agents.warm_proxy_routes()
    assert started.wait(2)
    assert agents.proxy_routes(60) == ['claude/test']


@pytest.mark.parametrize('display,expected', [(0, (1600, 900)), ('all', (2400, 1200))])
def test_capture_fallback_keeps_coordinates_and_size(tmp_path, monkeypatch, display, expected):
    from PIL import Image, ImageGrab
    import pywintypes

    calls = []
    area = dict(left=-1920, top=-400, width=3200, height=1800 if display == 0 else 1600,
                screens=1 if display == 0 else 3)
    monkeypatch.setattr(capture, 'area', lambda selected: area)

    def fail(*args):
        raise pywintypes.error(5, 'BitBlt', 'test')

    def grab(bbox, all_screens):
        calls.append((bbox, all_screens))
        return Image.new('RGB', (area['width'], area['height']), 'blue')

    monkeypatch.setattr(capture, '_windows_image', fail)
    monkeypatch.setattr(ImageGrab, 'grab', grab)
    shot = capture.grab(tmp_path / 'fallback.jpg', display)
    assert calls == [((-1920, -400, 1280, area['height'] - 400), True)]
    assert (shot.width, shot.height) == expected
    assert shot.to_screen(0, 0) == (-1920, -400)
    assert shot.to_screen(shot.width, 0) == (1280, -400)
    with Image.open(shot.path) as saved:
        assert saved.size == expected and saved.getpixel((0, 0))[2] > 245


def test_native_capture_uses_selected_region_on_worker_thread(qt):
    from concurrent.futures import ThreadPoolExecutor
    from PySide6.QtWidgets import QWidget
    from conftest import pump

    card = QWidget()
    card.setStyleSheet('background: #2da3ec;')
    card.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
    card.setGeometry(100, 100, 160, 120)
    card.show()
    try:
        pump(200)
        center = card.mapToGlobal(card.rect().center())
        ratio = card.devicePixelRatioF()
        x, y = round(center.x() * ratio), round(center.y() * ratio)
        with ThreadPoolExecutor(1) as worker:
            for size in [(81, 65), (41, 33)]:
                img = worker.submit(capture._windows_image, x - 40, y - 32, 81, 65, size).result(3)
                assert img.size == size
                assert img.getpixel((size[0] // 2, size[1] // 2)) == (45, 163, 236)
    finally:
        card.close()
