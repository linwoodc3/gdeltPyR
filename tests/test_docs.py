"""Guard the docs: README assets exist, notebooks parse, citation info is current."""
import json
import re
from pathlib import Path

import gdelt

ROOT = Path(__file__).resolve().parent.parent


def test_readme_images_and_links_are_absolute_so_pypi_can_show_them():
    """PyPI shows the README without the repo around it, so relative paths break."""
    text = (ROOT / 'README.md').read_text(encoding='utf-8')
    relative = re.findall(r'src="(?!https?://)([^"]+)"', text)
    relative += re.findall(r'\]\((?!https?://|#|mailto:)([^)]+)\)', text)
    assert relative == []


def test_readme_repo_links_point_at_files_that_exist():
    text = (ROOT / 'README.md').read_text(encoding='utf-8')
    prefix = r'https://(?:github\.com/linwoodc3/gdeltPyR/blob|raw\.githubusercontent\.com/linwoodc3/gdeltPyR)/master/'
    for path in re.findall(prefix + r'([^)"#\s]+)', text):
        assert (ROOT / path).is_file(), path


def test_readme_has_no_stale_coming_soon():
    assert 'coming soon' not in (ROOT / 'README.md').read_text().lower()


def test_example_notebooks_are_valid():
    books = sorted((ROOT / 'examples').glob('*.ipynb'))
    assert len(books) >= 3
    for book in books:
        nb = json.loads(book.read_text(encoding='utf-8'))
        assert nb['nbformat'] == 4 and nb['cells'], book.name


def test_citation_file_matches_package_version():
    cff = (ROOT / 'CITATION.cff').read_text()
    assert f'version: {gdelt.__version__}' in cff
    assert gdelt.__version__ in (ROOT / 'docs' / 'CITING.md').read_text()


def test_the_package_has_no_stray_print_calls():
    """0.1.14 shipped a debugging print('here') that ran on every import."""
    import ast
    for path in sorted((ROOT / 'gdelt').glob('*.py')):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        calls = [node.lineno for node in ast.walk(tree)
                 if isinstance(node, ast.Call)
                 and getattr(node.func, 'id', '') == 'print']
        assert not calls, '{} prints on line(s) {}'.format(path.name, calls)


def test_markdown_has_no_double_braces_that_break_the_github_pages_build():
    """Jekyll reads '{{' as the start of a template variable and fails the site build."""
    root = Path(__file__).resolve().parents[1]
    bad = [str(p.relative_to(root)) for p in list(root.glob('*.md')) + list((root / 'docs').rglob('*.md'))
           if '{{' in p.read_text(encoding='utf-8')]
    assert bad == []
