/* Stands in for Reroll's Python side, so the real interface can run in a browser.
   Sample photos only: nothing is uploaded or sent anywhere. Display choices stay in this tab's session
   storage, and site/privacy.html describes them. Update that page if this changes. */
try { localStorage.removeItem('reroll-demo'); } catch { /* Storage is off. */ }  // Left by older versions.
const demoData = fetch('data.json').then(response => response.json());
const demoBatches = [];
const demoPosts = [];
const demoClocks = {};
const demoUpload = { running: false, key: '', message: '', result: '' };
const demoActivity = [];

window.demoFileUrl = (size, item) => `thumbnail/${item.id}.jpg`;

const demoTime = item =>
    new Date(Date.parse(`${item.recorded_at}Z`) + (demoClocks[item.camera] || 0) * 3600000).toISOString().slice(0, 19);
const dayOf = item => demoTime(item).slice(0, 10);
const describeItem = item => ({ id: item.id, name: item.name, kind: item.kind, takenAt: demoTime(item) });
const postedIds = () => new Set(demoPosts.flatMap(post => post.ids));

function noteDemo(message) {
    demoActivity.unshift(`${new Date().toLocaleTimeString()}  ${message}`);
}

function findBatch(key) {
    const batch = demoBatches.find(item => item.key === key);
    if (!batch) throw new Error('That batch no longer exists.');
    return batch;
}

async function fillBatch(batch, ids) {
    const { media } = await demoData;
    const kept = Object.fromEntries((batch.media || []).map(item => [item.id, item.adjust]));
    batch.ids = ids;
    batch.count = ids.length;
    batch.media = ids.map(id => ({ ...describeItem(media.find(item => item.id === id)), adjust: kept[id] || null }));
}

const removeDemoBatch = batch => demoBatches.splice(demoBatches.indexOf(batch), 1);

function finishPost(batch) {
    removeDemoBatch(batch);
    demoPosts.unshift({ ...batch, key: batch.key.replace('STAGED', 'POSTED'), status: 'posted', postedAt: new Date().toISOString() });
}

async function pretendToPost(batch) {
    Object.assign(demoUpload, { running: true, key: batch.key, message: 'Opening Chrome', result: '' });
    const steps = ['Opening Instagram', `Adding ${batch.count} file(s)`, 'Preparing the post', 'Writing the caption', 'Sharing'];
    for (const message of steps) {
        await new Promise(resolve => setTimeout(resolve, 1100));
        demoUpload.message = message;
    }
    await new Promise(resolve => setTimeout(resolve, 1600));
    finishPost(batch);
    noteDemo(`Pretended to post ${batch.key}.`);
    Object.assign(demoUpload, { running: false, message: 'Demo finished. Nothing was really posted.', result: 'posted' });
}

function shuffle(list) {
    for (let last = list.length - 1; last > 0; last--) {
        const other = Math.floor(Math.random() * (last + 1));
        [list[last], list[other]] = [list[other], list[last]];
    }
    return list;
}

/** Take one file from each day in turn, so a busy day doesn't fill the set. */
function spreadOut(list) {
    const days = {};
    for (const item of list) (days[dayOf(item)] ||= []).push(item);
    const result = [];
    while (Object.keys(days).length) {
        for (const day of shuffle(Object.keys(days))) {
            result.push(days[day].pop());
            if (!days[day].length) delete days[day];
        }
    }
    return result;
}

const demoActions = {
    async get_state() {
        const { version, media } = await demoData;
        const scan = { running: false, checked: media.length, error: '', completed: 1, finishedAt: new Date().toISOString() };
        let preferences = {};
        try { preferences = JSON.parse(sessionStorage.getItem('reroll-demo')) || {}; } catch { /* Storage is off. */ }
        return {
            version, scan, preferences, demo: true, canPost: true, configured: true, source: '', destination: '',
            sourceConnected: true, destinationConnected: true, heicSupported: true, maxBatchSize: 20,
        };
    },
    async save_preferences(preferences) {
        try { sessionStorage.setItem('reroll-demo', JSON.stringify(preferences)); } catch { /* Storage is off. */ }
    },
    async get_activity() { return demoActivity; },
    async get_scan_status() { return (await demoActions.get_state()).scan; },
    async start_scan() { noteDemo('Checked the sample photos.'); },
    async get_calendar() {
        const days = {};
        for (const item of (await demoData).media) days[dayOf(item)] = (days[dayOf(item)] || 0) + 1;
        return Object.fromEntries(Object.entries(days).sort());
    },
    async get_day_covers(month) {
        const covers = {};
        for (const item of (await demoData).media) {
            const day = dayOf(item);
            if (day.startsWith(month) && (!covers[day] || demoTime(item) < covers[day].takenAt)) covers[day] = describeItem(item);
        }
        return covers;
    },
    async get_posted_days() {
        const posted = postedIds();
        return [...new Set((await demoData).media.filter(item => posted.has(item.id)).map(dayOf))];
    },
    async pick_media(days, kind, count, excluded, { include_posted, include_queued, spread, editing, avoid_ids = [] } = {}) {
        const posted = include_posted ? new Set() : postedIds();
        const queued = new Set(include_queued ? [] : demoBatches.filter(batch => batch.key !== editing).flatMap(batch => batch.ids));
        const pool = shuffle((await demoData).media.filter(item => (!days || days.includes(dayOf(item)))
            && (kind === 'all' || item.kind === kind)
            && !excluded.includes(item.id) && !posted.has(item.id) && !queued.has(item.id)));
        const order = list => (spread ? spreadOut(list) : list);
        const fresh = order(pool.filter(item => !avoid_ids.includes(item.id)));
        const shown = order(pool.filter(item => avoid_ids.includes(item.id)));
        return shuffle([...fresh, ...shown].slice(0, count)).map(describeItem);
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
    async get_posted() { return demoPosts.map(post => ({ ...post })); },
    async create_batch(ids, caption, period, shape) {
        const batch = { caption, period, shape, status: 'staged', postedAt: '' };
        await fillBatch(batch, ids);
        batch.day = batch.media.map(item => item.takenAt.slice(0, 10)).sort()[0];
        const [year, month, date] = batch.day.split('-');
        const name = `STAGED_${month}-${date}-${year}`;
        batch.key = name;
        for (let number = 1; demoBatches.some(item => item.key === batch.key); number++) batch.key = `${name}_${number}`;
        demoBatches.push(batch);
        noteDemo(`Saved ${batch.count} files to the queue.`);
        return { ...batch };
    },
    async get_batch_contents(key) { return findBatch(key).media.map(item => ({ ...item })); },
    async update_batch(key, ids, period, shape) {
        const batch = findBatch(key);
        await fillBatch(batch, ids);
        Object.assign(batch, { period, shape });
        return { ...batch };
    },
    async save_shape(key, shape) { findBatch(key).shape = shape; },
    async save_adjustment(key, name, adjust) {
        const batch = findBatch(key);
        batch.media = batch.media.map(item => (item.name === name ? { ...item, adjust } : item));
    },
    async get_photo_size() { return null; },
    async save_caption(key, caption) { findBatch(key).caption = caption; },
    async remove_batch(key) { removeDemoBatch(findBatch(key)); },
    async mark_posted(key) { finishPost(findBatch(key)); },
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
