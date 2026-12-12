"""Indexed filtering and bounded map queries over the rebuildable library index."""
import json
import math
from pathlib import Path
from photo_organizer import species_names, review_flags, public_group
from photo_map import bird_category, matching_provenance


def initialize(db):
    with db:
        db.execute('''CREATE TABLE IF NOT EXISTS search_photos (
            id TEXT PRIMARY KEY, folder TEXT NOT NULL, name TEXT NOT NULL, capture TEXT NOT NULL,
            date TEXT NOT NULL, category TEXT NOT NULL, rating INTEGER NOT NULL, favorite INTEGER NOT NULL,
            review TEXT NOT NULL, lat REAL, lon REAL, route TEXT NOT NULL)''')
        db.execute('CREATE INDEX IF NOT EXISTS search_date ON search_photos(date,capture,id)')
        db.execute('CREATE INDEX IF NOT EXISTS search_position ON search_photos(lat,lon)')
        db.execute('CREATE INDEX IF NOT EXISTS search_folder ON search_photos(folder)')
        db.execute('CREATE TABLE IF NOT EXISTS search_species (id TEXT NOT NULL, name TEXT NOT NULL, norm TEXT NOT NULL, confirmed INTEGER NOT NULL, PRIMARY KEY(id,name))')
        db.execute('CREATE INDEX IF NOT EXISTS species_name ON search_species(norm,confirmed,id)')
        # Stream legacy records once; do not materialize an entire old library in memory.
        for identity, folder, data in db.execute('SELECT id,folder,data FROM photos WHERE id NOT IN (SELECT id FROM search_photos)'):
            index_group(db, identity, folder, json.loads(data))


def index_group(db, identity, folder, group):
    info = group.get('map_info', {})
    gps = info.get('gps') if info.get('mappable') else None
    if not gps or len(gps) != 2 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in gps):
        gps = (None, None)
    provenance = matching_provenance(group) or {}
    row = (identity, folder, group['name'].casefold(), str(group.get('capture', '')),
           info.get('date') or '', bird_category(group), group.get('rating', 0), int(bool(group.get('favorite'))),
           '|'.join(review_flags(group)), *gps, provenance.get('track', ''))
    db.execute('INSERT OR REPLACE INTO search_photos VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', row)
    db.execute('DELETE FROM search_species WHERE id=?', (identity,))
    confirmed = set(species_names(group))
    db.executemany('INSERT INTO search_species VALUES (?,?,?,?)',
                   [(identity, name, name.casefold(), int(name in confirmed)) for name in species_names(group, True)])


def conditions(db, options):
    clauses, values = [], []
    if options.get('folder'):
        clauses.append('p.folder=?'); values.append(str(Path(options['folder']).resolve()))
    category = options.get('category', 'all')
    if category == 'birds':
        clauses.append("p.category IN ('bird','candidate')")
    elif category != 'all':
        if category not in {'bird', 'candidate', 'nonbird', 'unknown'}:
            raise ValueError('无效照片分类')
        clauses.append('p.category=?'); values.append(category)
    if options.get('date'):
        clauses.append('p.date=?'); values.append('' if options['date'] == 'unknown' else options['date'])
    rating = options.get('rating', 0)
    if not isinstance(rating, int) or not 0 <= rating <= 5:
        raise ValueError('评级必须为 0–5')
    clauses.append('p.rating>=?'); values.append(rating)
    if options.get('favorite'):
        clauses.append('p.favorite=1')
    review = options.get('review', '')
    if review:
        if review not in {'any', 'unlabeled', 'pending', 'disagreement'}:
            raise ValueError('无效复核分类')
        clauses.append("p.review<>''" if review == 'any' else 'instr(p.review,?)>0')
        if review != 'any': values.append(review)
    query = str(options.get('query', '')).strip().casefold()[:300]
    if query:
        confirmed = '' if options.get('include_ai') else ' AND s.confirmed=1'
        exact = db.execute('SELECT 1 FROM search_species s JOIN search_photos p ON p.id=s.id WHERE s.norm=?'+confirmed+
                           (' AND p.folder=?' if options.get('folder') else '')+' LIMIT 1',
                           [query]+([str(Path(options['folder']).resolve())] if options.get('folder') else [])).fetchone()
        species = 'EXISTS(SELECT 1 FROM search_species s WHERE s.id=p.id AND '+('s.norm=?' if exact else 'instr(s.norm,?)>0')+confirmed+')'
        clauses.append(species if exact else '(instr(p.name,?)>0 OR '+species+')')
        values.extend([query] if exact else [query, query])
    return ' AND '.join(clauses) or '1', values


def region(bounds):
    if not isinstance(bounds, (list, tuple)) or len(bounds) != 4:
        raise ValueError('地图范围无效')
    south, west, north, east = map(float, bounds)
    if not all(map(math.isfinite, (south, west, north, east))) or south > north:
        raise ValueError('地图范围无效')
    if east-west >= 360:
        return 'p.lat BETWEEN ? AND ?', [south, north]
    west, east = (v if -180 <= v <= 180 else (v+180)%360-180 for v in (west,east))
    longitude = 'p.lon BETWEEN ? AND ?' if west <= east else '(p.lon>=? OR p.lon<=?)'
    return 'p.lat BETWEEN ? AND ? AND '+longitude, [south, north, west, east]


def query(db, options):
    where, values = conditions(db, options)
    total, located, south, west, north, east = db.execute(
        'SELECT COUNT(*),COUNT(lat),MIN(lat),MIN(lon),MAX(lat),MAX(lon) FROM search_photos p WHERE '+where, values).fetchone()
    dates = [r[0] or 'unknown' for r in db.execute('SELECT DISTINCT date FROM search_photos p WHERE '+where+' ORDER BY date', values)]
    names = [dict(name=r[0], count=r[1]) for r in db.execute(
        'SELECT s.name,COUNT(*) FROM search_species s JOIN search_photos p ON p.id=s.id WHERE '+where+
        ('' if options.get('include_ai') else ' AND s.confirmed=1')+' GROUP BY s.name ORDER BY COUNT(*) DESC,s.name LIMIT 100', values)]
    area, area_values = '', []
    if options.get('bounds'):
        area, area_values = region(options['bounds'])
    viewport = where+(' AND '+area if area else '')
    page_where, page_values = viewport, values+area_values
    if options.get('missing'):
        page_where, page_values = where+' AND p.lat IS NULL', values
    elif options.get('focus'):
        focus, focus_values = region(options['focus'])
        page_where, page_values = where+' AND '+focus, values+focus_values
    elif options.get('mapped_only'):
        page_where += ' AND p.lat IS NOT NULL'
    limit = max(1, min(200, int(options.get('limit', 80))))
    page_total = db.execute('SELECT COUNT(*) FROM search_photos p WHERE '+page_where, page_values).fetchone()[0]
    offset = max(0, int(options.get('offset', 0)))
    offset = min(offset, max(0, (page_total-1)//limit*limit))
    groups = []
    available = {}
    for data, in db.execute('SELECT f.data FROM search_photos p JOIN photos f ON f.id=p.id WHERE '+page_where+
                           ' ORDER BY p.capture,p.id LIMIT ? OFFSET ?', page_values+[limit, offset]):
        group = public_group(json.loads(data)); folder = group['library_folder']
        if folder not in available: available[folder] = Path(folder).is_dir()
        group.update(offline=not available[folder], checked=False)
        groups.append(group)
    markers = []
    limited = False
    if options.get('map') and not options.get('missing'):
        radius = options.get('cluster_radius', 48)
        if radius not in (0, 24, 48, 96):
            raise ValueError("无效的缩略图聚合距离")
        pixel = 360 / (256 * 2**max(1, min(22, float(options.get('zoom', 4)))))
        step = radius * pixel
        bounds = options.get('bounds')
        center = (bounds[0]+bounds[2])/2 if bounds else ((south+north)/2 if located else 0)
        aspect = math.cos(math.radians(min(85, abs(center))))
        for _ in range(24):
            lat_step = step * aspect
            keys = 'CAST((lat+90)/? AS INTEGER),CAST((lon+180)/? AS INTEGER)' if step else 'lat,lon'
            cells = db.execute('SELECT MIN(id),COUNT(*),'+keys+' '
                               'FROM search_photos p WHERE '+viewport+' AND p.lat IS NOT NULL GROUP BY 3,4 LIMIT 321',
                               ([lat_step, step] if step else [])+values+area_values).fetchall()
            if len(cells) <= 320: break
            limited = True
            step = step*2 if step else 24*pixel
        for identity, count, y, x in cells:
            lat, lon, name, category = db.execute('SELECT lat,lon,name,category FROM search_photos WHERE id=?', (identity,)).fetchone()
            markers.append(dict(id=identity, count=count, gps=[lat,lon], name=name, category=category,
                                bounds=([y*lat_step-90, x*step-180, math.nextafter((y+1)*lat_step-90,-math.inf),
                                         math.nextafter((x+1)*step-180,-math.inf)] if step else [lat,lon,lat,lon])))
    return dict(groups=groups, total=total, located=located, missing=total-located, page_total=page_total,
                offset=offset, limit=limit, bounds=[south,west,north,east] if located else None,
                dates=dates, species=names, markers=markers, cluster_limited=limited)


def observations(db, options):
    where, values = conditions(db, options)
    rows = [dict(date=date or '未记录', species=name, route=route or '未关联轨迹', photos=count,
                 located=located) for date, name, route, count, located in db.execute(
        'SELECT p.date,s.name,p.route,COUNT(*),COUNT(p.lat) FROM search_photos p JOIN search_species s ON s.id=p.id '
        'WHERE '+where+" AND p.category<>'nonbird' AND s.confirmed=1 "
        'GROUP BY p.date,s.name,p.route ORDER BY p.date,s.name,p.route', values)]
    return rows
