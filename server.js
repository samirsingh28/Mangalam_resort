const http = require('http');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const root = __dirname;
const port = process.env.PORT || 3000;
const dataDir = path.join(root, 'data');
const enquiriesFile = path.join(dataDir, 'enquiries.json');
if (!fs.existsSync(dataDir)) fs.mkdirSync(dataDir, { recursive: true });
if (!fs.existsSync(enquiriesFile)) fs.writeFileSync(enquiriesFile, '[]');

const types = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.json': 'application/json', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.mp4': 'video/mp4', '.svg': 'image/svg+xml' };
function send(res, status, body, type = 'application/json') { res.writeHead(status, { 'Content-Type': type, 'Cache-Control': 'no-store' }); res.end(type.startsWith('application/json') ? JSON.stringify(body) : body); }
function staticFile(req, res) { const requested = decodeURIComponent(req.url.split('?')[0]); const file = path.resolve(root, requested === '/' ? 'index.html' : `.${requested}`); if (!file.startsWith(root) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) return send(res, 404, { error: 'Not found' }); send(res, 200, fs.readFileSync(file), types[path.extname(file).toLowerCase()] || 'application/octet-stream'); }
const server = http.createServer((req, res) => {
  if (req.method === 'GET' && req.url === '/api/health') return send(res, 200, { ok: true, service: 'mangalam-resort' });
  if (req.method === 'POST' && req.url === '/api/enquiries') {
    let raw = ''; req.on('data', chunk => { raw += chunk; if (raw.length > 100000) req.destroy(); });
    req.on('end', () => { try { const input = JSON.parse(raw); if (!input.name || !input.email) return send(res, 400, { error: 'Name and email are required.' }); if (input.guests !== '' && input.guests !== undefined && (!Number.isInteger(Number(input.guests)) || Number(input.guests) < 1 || Number(input.guests) > 2500)) return send(res, 400, { error: 'Our resort has a maximum guest occupancy of 2,500 guests. Please enter a number within this limit.' }); const enquiry = { id: crypto.randomUUID(), receivedAt: new Date().toISOString(), name: String(input.name).slice(0, 120), email: String(input.email).slice(0, 180), arrival: String(input.arrival || '').slice(0, 20), guests: String(input.guests || '').slice(0, 4), message: String(input.message || '').slice(0, 2000) }; const all = JSON.parse(fs.readFileSync(enquiriesFile, 'utf8')); all.push(enquiry); fs.writeFileSync(enquiriesFile, JSON.stringify(all, null, 2)); send(res, 201, { ok: true, id: enquiry.id }); } catch { send(res, 400, { error: 'Invalid request.' }); } }); return;
  }
  if (req.method === 'GET') return staticFile(req, res);
  send(res, 405, { error: 'Method not allowed' });
});
server.listen(port, () => console.log(`Mangalam Resort running at http://localhost:${port}`));
