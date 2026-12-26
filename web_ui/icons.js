"use strict";
const paths = {
  filter: '<path d="M3 6h18M6 12h12M10 18h4"/>',
  home: '<path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z"/>',
  folder: '<path d="M3 7V5a1 1 0 0 1 1-1h5l2 3h9a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1Z"/>',
  pin: '<path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z"/><circle cx="12" cy="10" r="2.5"/>',
  bird: '<path d="M4 15 2 19l6-1c6 3 12-1 12-7V8l2-1-3-1a4 4 0 0 0-7 1l-1 3Z"/><path d="M13 10c-1 4-4 6-7 6m5 3v3m4-4v4M8 22h9"/><circle cx="17" cy="7" r=".85" fill="currentColor" stroke="none"/>',
  flow: '<path d="M5 4h6v6H5zM13 14h6v6h-6zM8 10v7h5M11 7h5v7"/>',
  arrow: '<path d="M5 12h14m-5-5 5 5-5 5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  heart: '<path d="M20.4 4.9a5.5 5.5 0 0 0-7.8 0L12 5.5l-.6-.6a5.5 5.5 0 0 0-7.8 7.8L12 21l8.4-8.3a5.5 5.5 0 0 0 0-7.8Z"/>',
  scan: '<path d="M8 3H4a1 1 0 0 0-1 1v4m13-5h4a1 1 0 0 1 1 1v4M3 16v4a1 1 0 0 0 1 1h4m13-5v4a1 1 0 0 1-1 1h-4M7 12h10"/>',
  box: '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M9 12h6m-3-3v6"/>',
  hand: '<path d="M8 12V5a2 2 0 0 1 4 0v6-8a2 2 0 0 1 4 0v8-6a2 2 0 0 1 4 0v10c0 8-9 9-13 4L3 13a2 2 0 0 1 3-2l2 2"/>',
  fit: '<path d="M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5"/><rect x="7" y="7" width="10" height="10" rx="1"/>',
  download: '<path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>',
  cloud: '<path d="M7 17H6a5 5 0 1 1 .5-10 6 6 0 0 1 11-1 5.5 5.5 0 0 1 .5 11h-1M12 21V11m-3 3 3-3 3 3"/>',
  settings: '<path d="M3 6h4m4 0h10M3 12h10m4 0h4M3 18h4m4 0h10"/><circle cx="9" cy="6" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="9" cy="18" r="2"/>',
  expand: '<path d="M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5"/>',
  collapse: '<path d="M3 8h5V3m8 0v5h5M8 21v-5H3m18 0h-5v5"/>',
  photo: '<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8" cy="8" r="1.5"/><path d="m3 17 6-6 4 4 3-3 5 5"/>',
  undo: '<path d="m8 5-5 5 5 5M3 10h11a6 6 0 0 1 0 12"/>',
  trash: '<path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7"/>',
  pause: '<path d="M8 4v16M16 4v16"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10v1"/>',
  minimize: '<path d="M6 12h12"/>',
  maximize: '<rect x="5" y="5" width="14" height="14" rx="1"/>',
  restore: '<path d="M8 7V4h12v12h-3"/><rect x="4" y="8" width="12" height="12" rx=".8"/>',
  chevron: '<path d="m9 5 7 7-7 7"/>',
  route: '<circle cx="5" cy="5" r="2"/><circle cx="19" cy="19" r="2"/><path d="M7 5h8a4 4 0 0 1 0 8H9a3 3 0 0 0 0 6h8"/>',
};
function icon(name, size = 20) { return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] || paths.photo}</svg>`; }
document.querySelectorAll('[data-icon]').forEach(el => el.innerHTML = icon(el.dataset.icon));

function glassModule(name, content) {
  return `<svg viewBox="0 0 80 80" fill="none" aria-hidden="true"><defs><linearGradient id="${name}-glass" x1="8" y1="0" x2="70" y2="80" gradientUnits="userSpaceOnUse"><stop stop-color="#fffbea"/><stop offset=".5" stop-color="#f8f7ec"/><stop offset="1" stop-color="#deecec"/></linearGradient><clipPath id="${name}-clip"><rect x="4" y="4" width="72" height="72" rx="17"/></clipPath></defs><g clip-path="url(#${name}-clip)"><rect x="4" y="4" width="72" height="72" fill="url(#${name}-glass)"/><path d="M4 4h33L21 32 4 38Z" fill="#d6e8eb"/><path d="m58 4 18 0v40L57 31Z" fill="#e8edd6"/><path d="M4 57 28 51 49 76H4Z" fill="#e7e7d7"/><path d="m4 38 17-6L37 4M58 4l-1 27 19 13M4 57l24-6 21 25" stroke="#9aaba5" stroke-width="1.1"/>${content}</g><rect x="4" y="4" width="72" height="72" rx="17" stroke="#7c8e87" stroke-width="1.5"/><rect x="6.5" y="6.5" width="67" height="67" rx="15" stroke="white" stroke-opacity=".65"/></svg>`;
}
const moduleIcons = {
  map:glassModule('atlas',`<path d="m13 22 18-7 18 7 18-7v43l-18 7-18-7-18 7Z" fill="#f9efd6" stroke="#657f7b" stroke-width="1.6" stroke-linejoin="round"/><path d="m14 23 17-7v18L14 44Zm35 0 17-7v20l-17 6Z" fill="#c1d5ac"/><path d="m14 51 17-8 18 5 17-6v8l-17 7-18-6-17 8Z" fill="#97c6d6"/><path d="M31 16v42m18-36v42" stroke="#7f9a91" stroke-width="1.2"/><path d="M20 36q11-13 17-2t19-3" stroke="#a56f53" stroke-width="2.6" stroke-linecap="round" stroke-dasharray="3 5"/><circle cx="20" cy="36" r="3.6" fill="#edf4df" stroke="#527d74" stroke-width="2"/><circle cx="57" cy="30" r="4.5" fill="#d68558" stroke="#fbf1d7" stroke-width="2"/>`),
  gps:glassModule('geo',`<path d="m17 57 16-6 16 7 14-6v12l-14 6-16-7-16 6Z" fill="#bad1bc" stroke="#697f72" stroke-width="1.5" stroke-linejoin="round"/><path d="M33 51v12m16-5v12" stroke="#7c9780" stroke-width="1.2"/><path d="M56 29c0 11-16 25-16 25S24 40 24 29a16 16 0 1 1 32 0Z" fill="#91bec0" stroke="#586f75" stroke-width="1.7"/><path d="M40 13c-11 0-16 8-16 16 0 10 16 25 16 25Z" fill="#b0d4ce" fill-opacity=".7"/><circle cx="40" cy="29" r="6" fill="#fff3ce" stroke="#637b78" stroke-width="1.5"/><path d="m24 61 9-4 16 7 8-3" stroke="#f9f9e5" stroke-width="1.7" stroke-linecap="round" stroke-dasharray="3 3"/>`),
  birds:glassModule('bird',`<path d="M11 64c18-8 36-7 59-3" stroke="#7b7461" stroke-width="3.5" stroke-linecap="round"/><path d="m48 56-2 6m7-8 2 7" stroke="#646960" stroke-width="1.6"/><path d="m21 48-9 16 22-10c20 8 29-7 28-20l8-5-11-3c-3-15-22-13-27 1Z" fill="#aac4d0" stroke="#626e75" stroke-width="1.5" stroke-linejoin="round"/><path d="M33 26c3-15 23-15 26 0l-15 1Z" fill="#c38a6c" stroke="#626e75" stroke-width="1.2"/><path d="m32 29 13-8 15 5-14 5Z" fill="#fff6dc"/><path d="m45 30 16-3 1 10-10 5-13-8Z" fill="#929bc4"/><path d="m40 36 22 1c-1 16-10 23-25 18Z" fill="#d8b3cb" stroke="#69737a" stroke-width="1.1"/><path d="M44 31c-13-3-22 9-23 17 11 1 22-6 23-17Z" fill="#89a8be" stroke="#626e75" stroke-width="1.3"/><circle cx="53" cy="28" r="3.2" fill="#dfb565" stroke="#657076" stroke-width="1"/><circle cx="53" cy="28" r="1.9" fill="#34434e"/><circle cx="52.4" cy="27.3" r=".65" fill="#fffce7"/>`),
  combined:glassModule('flow',`<rect x="17" y="18" width="36" height="39" rx="5" transform="rotate(-8 17 18)" fill="#b9cfd4" stroke="#687f83" stroke-width="1.5"/><rect x="25" y="23" width="37" height="39" rx="5" fill="#fff5df" stroke="#73847d" stroke-width="1.5"/><path d="m29 50 9-11 9 8 7-5 4 8" fill="#b5cbb0" stroke="#78917a" stroke-width="1.1" stroke-linejoin="round"/><circle cx="49" cy="33" r="4" fill="#e7c682" stroke="#b49b69" stroke-width="1"/><path d="M15 61h11c7 0 8 7 16 7h9" stroke="#789c91" stroke-width="2" stroke-linecap="round" stroke-dasharray="3 4"/><circle cx="15" cy="61" r="3" fill="#a9c8bb" stroke="#6f9084"/><circle cx="59" cy="61" r="11" fill="#a8c8b2" stroke="#647e6a" stroke-width="1.4"/><path d="m54 61 3 3 6-7" stroke="#fafff1" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>`),
};
document.querySelectorAll('[data-start] .task-icon').forEach(el => {
  el.innerHTML=moduleIcons[el.closest('[data-start]').dataset.start];
});
