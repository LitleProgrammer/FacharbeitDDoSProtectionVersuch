// attack-undici.js
// Using undici Pool for fast clients
const { Pool } = require('undici');
const TARGET = process.argv[2] || 'http://localhost:3000/ping';
const base = TARGET.replace(/\/[^\/]*$/, '');
const START_MARKER = `${base}/attack/start`;
const END_MARKER = `${base}/attack/end`;

const WARMUP_SEC = 15;
const ATTACK_SEC = 15;
const COOLDOWN_SEC = 15;
const NORMAL_CONC = 5;
const ATTACK_CONC = 1000;

// Pool options: keepAlive true, max concurrent connections
const pool = new Pool(base, { connections: 200, pipelining: 1, keepAliveTimeout: 1000 });

// helper: simple GET
async function doGet(path) {
    try {
        const { body } = await pool.request({ path, method: 'GET' });
        // consume body quickly
        await body.text();
        return true;
    } catch (e) {
        return false;
    }
}

async function postMarker(path) {
    try {
        await pool.request({ path, method: 'POST' });
    } catch (e) {
        // ignore
    }
}

async function workerLoop(durationSec, path) {
    const end = Date.now() + durationSec * 1000;
    let count = 0;
    while (Date.now() < end) {
        const ok = await doGet(path);
        if (ok) count++;
    }
    return count;
}

async function runPhase(concurrency, duration, path, label) {
    console.log(`Phase ${label}: conc=${concurrency}, duration=${duration}s`);
    const workers = [];
    for (let i = 0; i < concurrency; i++) workers.push(workerLoop(duration, path));
    const res = await Promise.all(workers);
    const total = res.reduce((a, b) => a + b, 0);
    console.log(`Phase ${label} done, total requests=${total}`);
    return total;
}

(async () => {
    console.log('Experiment start', TARGET);
    await runPhase(NORMAL_CONC, 48, '/ping', 'warmup');
    console.log('POST start');
    await postMarker('/attack/start');
    await runPhase(ATTACK_CONC, 21, '/ping', 'attack');
    console.log('POST end');
    await postMarker('/attack/end');
    await runPhase(NORMAL_CONC, 14, '/ping', 'cooldown');
    await postMarker('/attack/start');
    await runPhase(ATTACK_CONC, 34, '/ping', 'attack');
    console.log('POST end');
    await postMarker('/attack/end');
    await runPhase(NORMAL_CONC, 7, '/ping', 'cooldown');
    await postMarker('/attack/start');
    await runPhase(ATTACK_CONC, 12, '/ping', 'attack');
    console.log('POST end');
    await postMarker('/attack/end');
    await runPhase(NORMAL_CONC, 6, '/ping', 'cooldown');
    await postMarker('/attack/start');
    await runPhase(ATTACK_CONC, 32, '/ping', 'attack');
    console.log('POST end');
    await postMarker('/attack/end');
    await runPhase(NORMAL_CONC, 26, '/ping', 'cooldown');
    await postMarker('/attack/start');
    await runPhase(ATTACK_CONC, 8, '/ping', 'attack');
    console.log('POST end');
    await postMarker('/attack/end');
    await runPhase(NORMAL_CONC, 19, '/ping', 'cooldown');
    await postMarker('/attack/start');
    await runPhase(ATTACK_CONC, 35, '/ping', 'attack');
    console.log('POST end');
    await postMarker('/attack/end');
    await runPhase(NORMAL_CONC, 11, '/ping', 'cooldown');
    await pool.close();
    console.log('Done');
})();
