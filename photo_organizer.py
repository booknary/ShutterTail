"""Shared, conservative photo classifications for search and review."""
from photo_map import bird_category, matching_provenance


def species_names(group, suggestions=False):
    names = list(group.get('labels', []))
    for target in group.get('targets', []):
        names.extend(target.get('manual', []))
        if suggestions:
            for suggestion in target.get('suggestions', []):
                names.extend(c.get('name', '') for c in suggestion.get('candidates', []))
    return sorted({part.strip() for name in names if isinstance(name, str)
                   for part in name.split('|') if part.strip()})


def review_flags(group):
    flags = []
    if group.get('bird_presence') == 'nonbird':
        return flags
    targets = group.get('targets', [])
    if (targets or group.get('bird_presence') == 'bird') and not species_names(group):
        flags.append('unlabeled')
    unresolved = [t for t in targets if not t.get('manual') and any(
        s.get('candidates') for s in t.get('suggestions', []))]
    if unresolved:
        flags.append('pending')
    disagreements = []
    for target in targets:
        manual = {n.strip().casefold() for value in target.get('manual', []) for n in value.split('|') if n.strip()}
        top = {n.strip().casefold() for s in target.get('suggestions', []) if s.get('candidates')
               for n in str(s['candidates'][0].get('name') or '').split('|') if n.strip()}
        if manual and top and not manual.intersection(top):
            disagreements.append(target['id'])
    if disagreements:
        flags.append('disagreement')
    # A deliberate review acknowledgement is tied to the actual suggestions/manual values.
    if group.get('review_ack') == review_signature(group):
        flags = [flag for flag in flags if flag != 'disagreement']
    return flags


def review_signature(group):
    import hashlib
    import json
    value = [(t.get('id'), t.get('manual'), t.get('suggestions')) for t in group.get('targets', [])]
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def public_group(group):
    from copy import deepcopy
    result = deepcopy(group)
    for key in ('signatures', 'excluded_boxes', 'local_detection_cache', 'image_identities'):
        result.pop(key, None)
    result.update(map_category=bird_category(group), gps_provenance=matching_provenance(group),
                  review_flags=review_flags(group), rating=group.get('rating', 0), favorite=bool(group.get('favorite')))
    return result
