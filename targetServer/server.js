// server.js (patched)
// Adds accepted_conn_per_s, socket_error_per_s, active_sockets, finer logger
const express = require('express');
const fs = require('fs');
const path = require('path');
const http = require('http');

const app = express();
const PORT = 3000;

const TRAFFIC_CSV = path.join(__dirname, 'output', 'traffic.csv');
const ATTACKS_CSV = path.join(__dirname, 'output', 'attacks.csv');

// CSV header (new columns)
if (!fs.existsSync(TRAFFIC_CSV)) {
    fs.writeFileSync(TRAFFIC_CSV,
        'timestamp,requests_per_s,error_rate,avg_latency_ms,unique_src_ips,accepted_conn_per_s,socket_error_per_s,active_sockets\n');
}
if (!fs.existsSync(ATTACKS_CSV)) {
    fs.writeFileSync(ATTACKS_CSV, 'event,timestamp\n');
}

// Counters for 1s window (or smaller)
let finishedReqCount = 0;
let errCount = 0;
let latSum = 0;
let uniqueIps = new Set();

// New counters
let acceptedConnCount = 0;
let socketErrorCount = 0;

// Track active sockets set
const activeSockets = new Set();

// Middleware: measure latency per finished response
app.use((req, res, next) => {
    const start = process.hrtime.bigint();
    const srcIp = req.ip || req.connection.remoteAddress || 'unknown';
    res.on('finish', () => {
        const diffNs = process.hrtime.bigint() - start;
        const latencyMs = Number(diffNs / BigInt(1e6));
        finishedReqCount += 1;
        latSum += latencyMs;
        if (res.statusCode >= 400) errCount += 1;
        uniqueIps.add(srcIp);
    });
    next();
});

// Simple endpoint
app.get('/ping', (req, res) => {
    res.send('pong');
});

// Optional heavy endpoint
app.get('/heavy', (req, res) => {
    const iterations = parseInt(req.query.work || '5000000', 10);
    let acc = 0;
    for (let i = 0; i < iterations; i++) {
        acc += (i % 5 === 0) ? Math.sqrt(i + 1) : Math.log1p(i + 1);
    }
    res.send(`heavy done work=${iterations}`);
});

// Attack markers
app.post('/attack/start', (req, res) => {
    const t = new Date().toISOString();
    fs.appendFileSync(ATTACKS_CSV, `start,${t}\n`);
    res.send(`attack start logged at ${t}`);
});
app.post('/attack/end', (req, res) => {
    const t = new Date().toISOString();
    fs.appendFileSync(ATTACKS_CSV, `end,${t}\n`);
    res.send(`attack end logged at ${t}`);
});

// Create underlying HTTP server to receive 'connection' events
const server = http.createServer(app);

// When a TCP connection is accepted by Node, this event fires
server.on('connection', (socket) => {
    acceptedConnCount += 1;
    // track active sockets
    activeSockets.add(socket);
    // if socket errors or closes, update counters/sets
    socket.on('error', (err) => {
        socketErrorCount += 1;
        // console.log('socket error', err && err.code);
    });
    socket.on('close', () => {
        // remove from active set when closed
        activeSockets.delete(socket);
    });
});

// Logger interval in ms (change if you want finer resolution)
const LOG_INTERVAL_MS = 500; // set to 500 for 0.5s samples if desired

setInterval(() => {
    const timestamp = new Date().toISOString();
    const reqs = finishedReqCount;
    const errRate = reqs ? (errCount / reqs) : 0;
    const avgLatency = reqs ? (latSum / reqs) : 0;
    const uniq = uniqueIps.size;
    const accepted = acceptedConnCount;
    const sockErrs = socketErrorCount;
    const active = activeSockets.size;

    const line = `${timestamp},${reqs},${errRate.toFixed(4)},${avgLatency.toFixed(2)},${uniq},${accepted},${sockErrs},${active}\n`;
    fs.appendFileSync(TRAFFIC_CSV, line);

    console.log(`${timestamp} | req/s=${reqs} | accepted/s=${accepted} | sock_err/s=${sockErrs} | active=${active} | avgLat=${avgLatency.toFixed(2)}ms | uniq=${uniq}`);

    // reset window counters
    finishedReqCount = 0;
    errCount = 0;
    latSum = 0;
    uniqueIps = new Set();
    acceptedConnCount = 0;
    socketErrorCount = 0;
}, LOG_INTERVAL_MS);

// Start server
server.listen(PORT, () => {
    console.log(`Server listening on http://localhost:${PORT}`);
    console.log('Endpoints: GET /ping , GET /heavy?work=NUM , POST /attack/start , POST /attack/end');
});
