# Photo map resources

- Leaflet 1.9.4, BSD 2-Clause license: `Leaflet-1.9.4-LICENSE.txt` in this directory.
- Official release: https://leafletjs.com/download.html
- Vendored JavaScript SHA-256: `db49d009c841f5ca34a888c96511ae936fd9f5533e90d8b2c4d57596f4e5641a`.
- Vendored CSS SHA-256: `a7837102824184820dfa198d1ebcd109ff6d0ff9a2672a074b9a1b4d147d04c6`.
- JavaScript/CSS hashes match the official release's published integrity hashes. Supporting PNG assets are from the same release.

Map data: © OpenStreetMap contributors. Attribution remains visible while the online tile layer is enabled.

- Copyright and data license: https://www.openstreetmap.org/copyright
- Tile service usage policy: https://operations.osmfoundation.org/policies/tiles/
- Privacy policy: https://osmfoundation.org/wiki/Privacy_Policy

The application requests only the visible viewport, uses an identifying `ShutterTrail/1.0 (Windows desktop photo map)` User-Agent, observes HTTP cache controls, and sends ETag/Last-Modified validators for expired tiles. It does not download geographic regions or prefetch tile archives. A failed connection triggers a cooldown. The online layer is optional; photo points and GPX geometry remain available without it.

Only tile indexes are sent to the map service. Photos, thumbnails, photo metadata, species names and recognition credentials are never included in these requests. Tile indexes necessarily disclose the viewed geographic area. There is no live external JavaScript or externally hosted font in the application.
