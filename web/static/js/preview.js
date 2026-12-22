// The same four functions as server.js without a server: the Python engine runs in this tab
// through Pyodide. Built by `python -m web.preview`; the served page never loads this file.
import { loadPyodide } from '../pyodide/pyodide.mjs';

const blobs = {};
let boot;
async function start(progress) {
  const [py, files] = await Promise.all([
    loadPyodide({ indexURL: new URL('../pyodide/', import.meta.url).href }).then(p => { progress(0.7); return p; }),
    fetch('python.json').then(r => r.json()),
  ]);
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
