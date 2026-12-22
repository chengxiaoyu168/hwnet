// Talks to web/server.py. preview.js offers the same four functions without a server.
const KEY = 'hwnet-session';
let sid;
function session() {
  try { sid ||= localStorage.getItem(KEY); } catch { /* private mode: the sandbox lasts until the tab closes */ }
  if (!sid) {
    sid = [...crypto.getRandomValues(new Uint8Array(16))].map(b => b.toString(16).padStart(2, '0')).join('');
    try { localStorage.setItem(KEY, sid); } catch { /* same */ }
  }
  return sid;
}
async function read(r) {
  if (r.ok) return r.json();
  let text = '';
  try { text = (await r.json()).detail; } catch { /* not json */ }
  throw new Error(typeof text === 'string' && text ? text : 'The server did not answer. Try again.');
}
export const call = async (name, args = {}) => read(await fetch('api/' + name, { method: 'POST', headers: { 'content-type': 'application/json', 'x-session': session() }, body: JSON.stringify(args) }));
export const network = async () => read(await fetch('api/network'));
export const upload = async file => (await read(await fetch('api/upload?name=' + encodeURIComponent(file.name), { method: 'POST', headers: { 'content-type': file.type || 'application/octet-stream', 'x-session': session() }, body: file }))).id;
export const fileUrl = id => `api/files/${session()}/${id}`;
