"""Looking for a newer release and installing it. Nothing is installed without the user's click.

The check asks GitHub for the latest release of this project and sends nothing about this PC or its user: no
identifier, no version, no settings. The setup file is only started after its SHA-256 matched the one the release
states. The file is not code-signed, so the checksum proves an intact download, not who built it.
"""
import hashlib, json, os, pathlib, re, subprocess, sys, urllib.request

from . import __version__

REPO = 'morningstarnasser/skydiving-windows'        # '' switches the whole feature off
ASSET = 'SkydivingWindows-Setup.exe'
_AGENT = 'desktop-assistant-update-check'           # GitHub wants a User-Agent; this one says nothing about the PC


def _token():
    """Access token for the releases, '' for a public repository."""
    return ''


def number(version):
    """'v2.10.1' -> (2, 10, 1), so that 2.10 counts as newer than 2.9."""
    return tuple(int(part) for part in re.findall(r'\d+', str(version))[:4])


class _NoAuthOnRedirect(urllib.request.HTTPRedirectHandler):
    """A download is redirected to a storage host with its own signed address; the token must not follow it there."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            new.headers.pop('Authorization', None)
            new.unredirected_hdrs.pop('Authorization', None)
        return new


def _open(url, accept, timeout):
    headers = {'User-Agent': _AGENT, 'Accept': accept}
    token = _token()
    if token:
        headers['Authorization'] = 'Bearer ' + token
    opener = urllib.request.build_opener(_NoAuthOnRedirect)
    return opener.open(urllib.request.Request(url, headers=headers), timeout=timeout)


def _fetch_json(url):
    with _open(url, 'application/vnd.github+json', 8) as r:
        return json.load(r)


def latest(fetch=_fetch_json):
    """The latest release as {'version', 'page', 'url', 'size', 'sha256'}, or None if it cannot be read.

    The checksum comes from GitHub's own digest of the file, or else from the release text, where each release of
    this project states it.
    """
    if not REPO:
        return None
    try:
        data = fetch(f'https://api.github.com/repos/{REPO}/releases/latest')
        asset = next(a for a in data.get('assets', []) if a.get('name') == ASSET)
        digest = str(asset.get('digest') or '')
        sha = digest[7:] if digest.startswith('sha256:') else ''
        if not re.fullmatch(r'[0-9a-fA-F]{64}', sha):
            found = re.findall(r'\b[0-9a-fA-F]{64}\b', data.get('body') or '')
            sha = found[0] if len(set(f.lower() for f in found)) == 1 else ''
        version = str(data['tag_name']).lstrip('vV')
        if not number(version):
            return None
        return {'version': version, 'page': data.get('html_url') or f'https://github.com/{REPO}/releases/latest',
                'url': asset['url'], 'size': int(asset.get('size') or 0), 'sha256': sha.lower()}
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        return None


def newer(info, current=__version__):
    return bool(info) and number(info['version']) > number(current)


def can_install():
    """Only the installed program can replace itself; a copy run from source is updated with git."""
    return bool(getattr(sys, 'frozen', False))


def download(info, folder, opener=None):
    """Fetch the setup file into folder and return its path. Raises ValueError unless size and SHA-256 match."""
    if not info.get('sha256'):
        raise ValueError('Das Release nennt keine Prüfsumme.')
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.iterdir():                       # earlier downloads
        if old.is_file():
            old.unlink(missing_ok=True)
    part = folder / (ASSET + '.part')
    sha, size = hashlib.sha256(), 0
    source = (opener or (lambda url: _open(url, 'application/octet-stream', 30)))(info['url'])
    try:
        with source as r, open(part, 'wb') as out:
            while chunk := r.read(1 << 20):
                out.write(chunk)
                sha.update(chunk)
                size += len(chunk)
    except OSError:
        part.unlink(missing_ok=True)
        raise
    if sha.hexdigest() != info['sha256'] or (info.get('size') and size != info['size']):
        part.unlink(missing_ok=True)
        raise ValueError('Die Prüfsumme der heruntergeladenen Datei stimmt nicht.')
    target = folder / f"{pathlib.Path(ASSET).stem}-{info['version']}.exe"
    os.replace(part, target)
    return target


def install(path):
    """Start the setup without questions. It ends the running program, replaces it and starts the new one."""
    subprocess.Popen([str(path), '/S'], close_fds=True, creationflags=0x00000008 | 0x00000200)    # detached, own group
