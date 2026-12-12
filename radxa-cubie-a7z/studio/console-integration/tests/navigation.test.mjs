import test from 'node:test';
import assert from 'node:assert/strict';
import { PAGES, SEARCH, normalizeRoute, routeInfo, serverRoute } from '../web/console-routes.js';

test('each feature has one location, one search result and a stable hash', () => {
  const entries = Object.entries(PAGES).flatMap(([area, page])=>page.items.map(([path])=>[area,path]));
  const paths = entries.map(([,path])=>path);
  assert.equal(new Set(paths).size, paths.length);
  assert.deepEqual(SEARCH.map(x=>x.path), paths);
  for (const [area,path] of entries) {
    assert.equal(normalizeRoute('#'+path+'/?from=menu'),path);
    assert.equal(routeInfo(path).area,area);
  }
  assert.deepEqual(Object.values(PAGES).filter(p=>p.mobile).map(p=>p.mobile), ['总览','遥控','视觉','语音']);
});

test('moving a panel does not change the server subscription or grant control', () => {
  const contracts = {
    remote: {'/remote/control':'/pad','/remote/recording':'/pad'},
    vision: {'/sensing/camera':'/camera','/sensing/tof':'/tof'},
    speech: {'/sensing/voice':'/voice','/sensing/audio':'/pad'},
    gamepad: {'/remote/gamepad':'/pad','/models/bindings':'/settings'},
    hardware: {'/models/profile':'/settings','/devices/servos':'/servos','/devices/imu':'/imu','/settings/battery':'/settings'},
    models: {'/models/library':'/settings'},
    health: {'/devices/diagnostics':'/logs','/logs':'/logs'},
    settings: {'/settings/network':'/settings','/settings/account':'/settings','/settings/ai':'/settings',
      '/settings/updates':'/settings','/settings/display':'/settings'},
    overview: {'/overview':'/'},
  };
  for (const [area,endpoints] of Object.entries(contracts)) {
    assert.deepEqual(PAGES[area].items.map(([path])=>path), Object.keys(endpoints));
    for (const [path,expected] of Object.entries(endpoints)) assert.equal(serverRoute(path),expected,path);
  }
  assert.equal(normalizeRoute('#/voice'),'/sensing/voice');
  assert.equal(normalizeRoute('#/camera'),'/sensing/camera');
  assert.equal(normalizeRoute('#/pad'),'/remote/control');
  assert.equal(normalizeRoute('#/models'),'/models/library');
  assert.equal(normalizeRoute('#/constructor'),'/overview');
  assert.equal(normalizeRoute('#/devices'),'/devices/servos');
});
