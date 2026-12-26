/* Stands in for Reroll's Python side, so the real interface can run in a browser.
   Sample photos only: nothing is uploaded, saved or sent anywhere. */
const demoData = fetch('data.json').then(response => response.json());
const demoBatches = [];
const demoPosted = new Set();
const demoClocks = {};
const demoUpload = { running: false, key: '', message: '', result: '' };
const demoMonths = 'Jan. Feb. Mar. Apr. May Jun. Jul. Aug. Sept. Oct. Nov. Dec.'.split(' ');

function dayOf(item) {
    const hours = demoClocks[item.camera] || 0;
    return new Date(Date.parse(`${item.recorded_at}Z`) + hours * 3600000).toISOString().slice(0, 10);
}

function findBatch(key) {
    const batch = demoBatches.find(item => item.key === key);
    if (!batch) throw new Error('That batch no longer exists.');
    return batch;
}

function removeBatch(key) {
    demoBatches.splice(demoBatches.indexOf(findBatch(key)), 1);
}

async function pretendToPost(batch) {
    Object.assign(demoUpload, { running: true, key: batch.key, message: 'Opening Chrome', result: '' });
    const steps = ['Opening Instagram', `Adding ${batch.count} file(s)`, 'Preparing the post', 'Writing the caption', 'Sharing'];
    for (const message of steps) {
        await new Promise(resolve => setTimeout(resolve, 1100));
        demoUpload.message = message;
    }
    await new Promise(resolve => setTimeout(resolve, 1600));
    batch.ids.forEach(id => demoPosted.add(id));
    removeBatch(batch.key);
    Object.assign(demoUpload, { running: false, message: 'Demo finished. Nothing was really posted.', result: 'posted' });
}

const demoActions = {
    async get_state() {
        const { version } = await demoData;
        const scan = { running: false, checked: 0, error: '', completed: 1 };
        return {
            version, scan, demo: true, canPost: true, configured: true, source: '', destination: '',
            sourceConnected: true, destinationConnected: true, heicSupported: true, maxBatchSize: 20,
        };
    },
    async get_scan_status() {
        return { running: false, checked: (await demoData).media.length, error: '', completed: 1 };
    },
    async start_scan() {},
    async get_calendar() {
        const days = {};
        for (const item of (await demoData).media) days[dayOf(item)] = (days[dayOf(item)] || 0) + 1;
        return Object.fromEntries(Object.entries(days).sort());
    },
    async pick_media(day, kind, count, excluded, includePosted) {
        const pool = (await demoData).media.filter(item => dayOf(item) === day
            && (kind === 'all' || item.kind === kind)
            && !excluded.includes(item.id)
            && (includePosted || !demoPosted.has(item.id)));
        for (let last = pool.length - 1; last > 0; last--) {
            const other = Math.floor(Math.random() * (last + 1));
            [pool[last], pool[other]] = [pool[other], pool[last]];
        }
        return pool.slice(0, count).map(({ id, name, kind }) => ({ id, name, kind }));
    },
    async get_cameras() {
        const cameras = {};
        for (const item of (await demoData).media.filter(entry => entry.camera)) {
            const total = (cameras[item.camera]?.total || 0) + 1;
            cameras[item.camera] = { ...item, total, hours: demoClocks[item.camera] || 0 };
        }
        return Object.values(cameras);
    },
    async save_clock_corrections(corrections) { Object.assign(demoClocks, corrections); },
    async get_batches() { return demoBatches.map(batch => ({ ...batch })); },
    async create_batch(day, ids) {
        const [year, month, date] = day.split('-');
        let key = `STAGED_${month}-${date}-${year}`;
        for (let number = 1; demoBatches.some(batch => batch.key === key); number++) {
            key = `STAGED_${month}-${date}-${year}_${number}`;
        }
        const caption = `${demoMonths[month - 1]} ${Number(date)}, ${year}`;
        const batch = { key, day, count: ids.length, caption, status: 'staged', ids };
        demoBatches.push(batch);
        return { ...batch };
    },
    async save_caption(key, caption) { findBatch(key).caption = caption; },
    async remove_batch(key) { removeBatch(key); },
    async mark_posted(key) { removeBatch(key); },
    async open_batch_folder() { throw new Error('In the installed app, this opens the folder with your copies.'); },
    async start_upload(key) { pretendToPost(findBatch(key)); },
    async get_upload_status() { return { ...demoUpload }; },
};

window.eel = Object.fromEntries(Object.entries(demoActions).map(([name, action]) =>
    [name, (...args) => async () => {
        try {
            return { ok: true, data: await action(...args) };
        } catch (error) {
            return { ok: false, error: error.message };
        }
    }]));
