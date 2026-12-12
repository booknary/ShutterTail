const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');

const source = fs.readFileSync(path.join(__dirname, '../web_ui/terrain_tiles.js'), 'utf8');
const Camera = vm.runInNewContext(source + '\nTerrainCamera');

test('drag and fractional zoom keep an elevated point under the pointer', () => {
  const cam = new Camera(.8, .42, 13);
  cam.yaw = 1.3;
  cam.pitch = 1;
  cam.ground = 320;
  cam.update(1200, 720);
  const anchor = cam.at(130, 210, 650);
  cam.z += .65;
  cam.update(1200, 720);
  cam.pin(anchor, 840, 532);
  cam.update(1200, 720);
  const [x, y] = cam.project(anchor.x, anchor.y, anchor.z);
  assert.ok(Math.abs(x - 840) < .01);
  assert.ok(Math.abs(y - 532) < .01);
});

test('rotated view requests all visible corners across the date line after a long pan', () => {
  const cam = new Camera(.9998, .42, 12);
  cam.pitch = Math.PI / 3;
  cam.yaw = .9;
  cam.update(1300, 820);
  const initial = new Set(cam.tiles(0).map(t => t.key));
  assert.ok(cam.tiles(0).some(t => t.worldX !== t.x));
  cam.x += 5000 / cam.scale;
  const visible = cam.tiles(0);
  assert.ok(visible.every(t => !initial.has(t.key)));
  for (const px of [0, 640, 1299]) {
    for (const py of [0, 410, 819]) {
      const p = cam.at(px, py);
      assert.ok(visible.some(t => t.worldX === Math.floor(p.x * 4096) && t.y === Math.floor(p.y * 4096)));
    }
  }
});
