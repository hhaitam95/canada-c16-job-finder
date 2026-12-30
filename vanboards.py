"""Keep Built In Vancouver's directory cursor independent of Toronto's."""
import json
import re
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
from discovery import due

BASE = 'https://builtinvancouver.org'


def discover(get, now, directory, state):
    """Update the shared directory and state in place. Vancouver keys are absolute."""
    if not due(state.get('vancouver_directory'), now, 24):
        return
    start = state.get('vancouver_next', 2)
    found = {}
    failures = []
    for page in [1, *range(start, start + 4)]:
        try:
            doc = BeautifulSoup(get(f'{BASE}/companies?page={page}').content, 'html.parser')
            for link in doc.select('a[href]'):
                url = urlsplit(urljoin(BASE, link['href']))
                if url.hostname != 'builtinvancouver.org' or not re.fullmatch(r'/company/[\w-]+/?', url.path):
                    continue
                name = ' '.join(link.stripped_strings)
                if 1 < len(name) < 85 and not re.search(r'\b(view|jobs|profile|learn more)\b', name, re.I):
                    found.setdefault(BASE + url.path.rstrip('/'), name)
        except Exception as exc:
            failures.append(page)
            print('::warning::Vancouver directory', page, type(exc).__name__)
    if not found:
        print('::warning::No Vancouver employer directory cards verified')
        return
    if found.keys() - directory.keys():
        for key, name in found.items():
            directory.setdefault(key, name)
        Path('employers.json').write_text(json.dumps(directory, ensure_ascii=False, indent=1) + '\n')
    if not failures:
        state.update(vancouver_directory=now.isoformat(), vancouver_next=start + 4 if start < 98 else 2)
