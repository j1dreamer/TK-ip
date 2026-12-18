"""Read equipment requirements for each hero promotion stage from game data."""
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

MOB_PATH = Path('/opt/loltk/Server/servermanager/config/mob.xml')


def equipment_for_hero(job_id, item_names, mob_path=MOB_PATH):
    if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id < 1:
        raise ValueError('Invalid hero ID')
    root = ElementTree.parse(mob_path).getroot()
    stages = {}
    for mob in root.findall('m'):
        if mob.get('job') != str(job_id):
            continue
        ev_text = mob.get('ev', '')
        if not ev_text.isdigit() or not 0 <= int(ev_text) <= 99:
            continue
        ev = int(ev_text)
        if ev in stages:
            raise ValueError(f'Multiple entries for hero {job_id}, stage {ev}')
        counts = Counter()
        for slot in range(7):
            value = mob.get(f'eq{slot}', '')
            if not value or value == '0':
                continue
            if not value.isdigit() or int(value) not in item_names:
                raise ValueError(f'Unknown item in hero {job_id}, stage {ev}')
            counts[int(value)] += 1
        stages[ev] = [{'item_id': item_id, 'name': item_names[item_id], 'quantity': count}
                      for item_id, count in sorted(counts.items())]
    if not stages:
        raise ValueError(f'No equipment stages found for hero {job_id}')
    return [{'stage': ev, 'items': stages[ev]} for ev in sorted(stages)]
