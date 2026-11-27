import sqlite3
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from .algorithms import BloomFilter, normalize_url


class Blocklist:
    """SQLite exact lookups: never retain the full blacklist as a Python set."""
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.execute('CREATE TABLE IF NOT EXISTS threats (key TEXT PRIMARY KEY)')
        self.rebuild()

    def rebuild(self):
        self.count = self.db.execute('SELECT COUNT(*) FROM threats').fetchone()[0]
        self.bloom = BloomFilter(self.count)
        for (key,) in self.db.execute('SELECT key FROM threats'):
            self.bloom.add(key)

    def import_file(self, path):
        imported = 0
        with open(path, encoding='utf-8-sig') as source:
            for line in source:
                value = line.strip()
                if not value or value.startswith('#'):
                    continue
                if value.startswith('domain:'):
                    host = urlsplit(normalize_url(value[7:]) or '').hostname
                    key = 'domain:' + host if host else None
                elif value.startswith(('http://', 'https://')) or ('/' in value and not value.startswith('/')):
                    key = normalize_url(value)
                else:
                    continue
                if key:
                    imported += self.db.execute('INSERT OR IGNORE INTO threats VALUES (?)', (key,)).rowcount
        self.db.commit()
        self.rebuild()
        return imported

    @staticmethod
    def _lookup_candidates(url):
        parsed = urlsplit(url)
        host = parsed.hostname or ''
        if not host:
            return []
        host_variants = [host, host[4:]] if host.startswith('www.') else [host, 'www.' + host]
        port_suffix = ''
        if parsed.port and not (
            (parsed.scheme == 'http' and parsed.port == 80)
            or (parsed.scheme == 'https' and parsed.port == 443)
        ):
            port_suffix = ':' + str(parsed.port)
        candidates = []
        for scheme in (parsed.scheme, 'http' if parsed.scheme == 'https' else 'https'):
            for h in host_variants:
                netloc = f'[{h}]' if ':' in h else h
                candidates.append(urlunsplit((scheme, netloc + port_suffix, parsed.path, parsed.query, '')))
        candidates.append('domain:' + host)
        if host.startswith('www.'):
            candidates.append('domain:' + host[4:])
        return list(dict.fromkeys(candidates))

    def lookup(self, raw):
        url = normalize_url(raw)
        if not url:
            return {'matched': False, 'bloom_positive': False}
        candidates = self._lookup_candidates(url)
        positive = False
        for key in candidates:
            if key in self.bloom:
                positive = True
                if self.db.execute('SELECT 1 FROM threats WHERE key=?', (key,)).fetchone():
                    return {'matched': True, 'bloom_positive': True, 'key': key}
        return {'matched': False, 'bloom_positive': positive}
