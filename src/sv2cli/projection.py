"""Small stdout projections for CLI and batch results."""
import argparse
import re


def parse(text):
    """Compile e.g. tracks.name,tracks.mixer.mute before a command can write."""
    tree = {}
    for field in text.split(','):
        parts = field.strip().split('.')
        node = tree
        for i, part in enumerate(parts):
            if not re.fullmatch(r'[\w-]+', part) or i >= 12:
                raise argparse.ArgumentTypeError('Use comma-separated field paths such as tracks.name,tracks.notes')
            last = i == len(parts) - 1
            if part in node and (last or node[part] is None):
                raise argparse.ArgumentTypeError('Select a field only once, either whole or by subfields')
            node = node.setdefault(part, None if last else {})
    return tree


def project(obj, tree):
    if tree is None or obj is None:
        return obj
    if isinstance(obj, list):
        return [project(item, tree) for item in obj]
    if not isinstance(obj, dict):
        return None
    return {key: project(obj.get(key), branch) for key, branch in tree.items()}
