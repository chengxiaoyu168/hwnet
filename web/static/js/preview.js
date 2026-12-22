// The same four functions as server.js without a server: the Python engine runs in this tab
// through Pyodide. Built by `python -m web.preview`; the served page never loads this file.
import { loadPyodide } from '../pyodide/pyodide.mjs';

// An uncompressed zip of text files, the form in which Python wants its library.
function zip(files) {
  const table = Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xEDB88320 ^ (n >>> 1) : n >>> 1; return n >>> 0; });
  const crc = d => { let c = ~0; for (const b of d) c = table[(c ^ b) & 255] ^ (c >>> 8); return ~c >>> 0; };
  const pack = (...pairs) => { // [bytes, value] pairs, little-endian
    const v = new DataView(new ArrayBuffer(pairs.reduce((n, [size]) => n + size, 0))); let at = 0;
    for (const [size, value] of pairs) { size === 4 ? v.setUint32(at, value, true) : v.setUint16(at, value, true); at += size; }
    return v.buffer;
  };
  const text = new TextEncoder(), body = [], index = []; let at = 0, listed = 0;
  const entries = Object.entries(files);
  for (const [path, source] of entries) {
    const name = text.encode(path), data = text.encode(source);
    const about = [[2, 20], [2, 0x800], [2, 0], [2, 0], [2, 33], [4, crc(data)], [4, data.length], [4, data.length], [2, name.length], [2, 0]];
    body.push(pack([4, 0x04034B50], ...about), name, data);
    index.push(pack([4, 0x02014B50], [2, 20], ...about, [2, 0], [2, 0], [2, 0], [4, 0], [4, at]), name);
    at += 30 + name.length + data.length; listed += 46 + name.length;
  }
  return new Blob([...body, ...index, pack([4, 0x06054B50], [2, 0], [2, 0], [2, entries.length], [2, entries.length], [4, listed], [4, at], [2, 0])]);
}

const blobs = {};
let boot;
async function start(progress) {
  const json = async path => (await fetch(path)).json();
  const [library, files] = await Promise.all([json('pyodide/stdlib.json'), json('python.json')]);
  progress(0.3);
  const py = await loadPyodide({ indexURL: new URL('../pyodide/', import.meta.url).href, stdLibURL: URL.createObjectURL(zip(library)) });
  progress(0.8);
  for (const [path, text] of Object.entries(files)) {
    py.FS.mkdirTree('/app/' + path.split('/').slice(0, -1).join('/'));
    py.FS.writeFile('/app/' + path, text);
  }
  const run = py.runPython(`
import json, sys
sys.path.insert(0, "/app")
from web.api import Api
api = Api()
lambda name, args: json.dumps(api.call(name, json.loads(args)))
`);
  progress(1);
  return (name, args) => JSON.parse(run(name, JSON.stringify(args)));
}
export const ready = progress => (boot = start(progress));
export const call = async (name, args = {}) => (await boot)(name, args);
export const network = async () => ({ ...(await (await fetch('network.json')).json()), live: false });
export const upload = async file => {
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', await file.arrayBuffer()));
  const { id } = await call('file', { name: file.name, kind: file.type, size: file.size, sha256: [...hash].map(b => b.toString(16).padStart(2, '0')).join('') });
  blobs[id] = URL.createObjectURL(file);
  return id;
};
export const fileUrl = id => blobs[id];
