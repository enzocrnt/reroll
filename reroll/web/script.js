const $ = id => document.getElementById(id);
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
    'September', 'October', 'November', 'December'];
const CAPTION_SAVE_DELAY = 400;
const thumbnailUrl = id => `thumbnail/${id}`;
const mediaUrl = id => `media/${id}`;

let state = {};
let calendar = {};          // { '2024-01-31': number of files }
let day = '';
let deck = [];              // [{ id, name, kind, locked }]
let batches = [];
let upload = { running: false, key: '', message: '', result: '' };
let latestPick = 0;
let scanTimer = null;
let dragFrom = null;
const captionTimers = new Map();

// Talking to Python

async function call(name, ...args) {
    const response = await eel[name](...args)();
    if (!response.ok) throw new Error(response.error);
    return response.data;
}

function toast(message) {
    const element = $('toast');
    element.textContent = message;
    element.classList.add('visible');
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => element.classList.remove('visible'), 5000);
}

/** Wrap an event handler so failures are always shown to the user. */
const handle = action => async (...args) => {
    try {
        await action(...args);
    } catch (error) {
        toast(error.message || 'The app stopped responding. Restart it and try again.');
    }
};

function confirmAction(title, text, button) {
    const dialog = $('confirmDialog');
    $('confirmTitle').textContent = title;
    $('confirmText').textContent = text;
    $('confirmButton').textContent = button;
    dialog.returnValue = '';
    dialog.showModal();
    return new Promise(resolve =>
        dialog.addEventListener('close', () => resolve(dialog.returnValue === 'confirm'), { once: true }));
}

const files = count => `${count.toLocaleString()} ${count === 1 ? 'file' : 'files'}`;

function longDate(value) {
    const [year, month, date] = value.split('-').map(Number);
    return `${MONTHS[month - 1]} ${date}, ${year}`;
}

// Folders

function openFolders() {
    const firstRun = !state.configured;
    $('foldersTitle').textContent = firstRun ? 'Welcome to Reroll' : 'Settings';
    $('foldersIntro').textContent = firstRun ? 'Choose two folders to get started. You can change them later.' : '';
    $('foldersSave').textContent = firstRun ? 'Get started' : 'Save folders';
    $('foldersCancel').hidden = firstRun;
    $('foldersError').textContent = '';
    $('sourceInput').value = state.source;
    $('destinationInput').value = state.destination;
    $('version').textContent = `Version ${state.version}`;
    $('foldersDialog').showModal();
}

async function browse(event) {
    const input = $(event.currentTarget.dataset.browse);
    const { path, unavailable } = await call('choose_folder', input.value);
    if (path) input.value = path;
    if (unavailable) $('foldersError').textContent = "The folder window isn't available here. Paste the full path instead.";
}

async function saveFolders(event) {
    event.preventDefault();
    $('foldersSave').disabled = true;
    $('foldersError').textContent = '';
    try {
        await call('save_folders', $('sourceInput').value, $('destinationInput').value);
        $('foldersDialog').close();
        day = '';
        deck = [];
        await load();
    } catch (error) {
        $('foldersError').textContent = error.message;
    } finally {
        $('foldersSave').disabled = false;
    }
}

function renderState() {
    const missing = [];
    if (state.configured && !state.sourceConnected) missing.push('source');
    if (state.configured && !state.destinationConnected) missing.push('destination');
    $('folderWarning').hidden = missing.length === 0;
    $('folderWarningText').textContent =
        `Your ${missing.join(' and ')} ${missing.length > 1 ? "folders aren't" : "folder isn't"} available. Reconnect the drive, or choose another folder in Settings.`;
    $('demoTag').hidden = !state.demo;
    $('settingsButton').hidden = state.demo;
    $('rescanButton').disabled = !state.configured || !state.sourceConnected;
}

async function reconnect() {
    state = await call('get_state');
    renderState();
    if (state.sourceConnected) await rescan();
    if (state.destinationConnected) await loadBatches();
}

// Scanning

async function rescan() {
    await call('start_scan');
    watchScan();
}

function watchScan() {
    clearTimeout(scanTimer);
    let checks = 0;
    const check = async () => {
        const scan = await call('get_scan_status');
        if (scan.running) {
            $('scanStatus').textContent = `Scanning… ${files(scan.checked)} checked`;
            if (!Object.keys(calendar).length && checks++ % 3 === 2) await loadCalendar();
            scanTimer = setTimeout(handle(check), 500);
            return;
        }
        await loadCalendar();
        $('clocksButton').hidden = !(await call('get_cameras')).length;
        const total = Object.values(calendar).reduce((sum, count) => sum + count, 0);
        $('scanStatus').textContent = !state.sourceConnected ? '' : scan.error || `${files(total)} ready`
            + (state.heicSupported ? '' : ' · HEIC photos are skipped until pillow-heif is installed');
        renderDeck();
    };
    handle(check)();
}

async function loadCalendar() {
    calendar = await call('get_calendar');
    const days = Object.keys(calendar);
    if (!days.length) {
        renderDate();
        renderDeck();
        return;
    }
    if (!calendar[day]) {
        const remembered = localStorage.getItem('day');
        day = calendar[remembered] ? remembered : days[days.length - 1];
    }
    renderDate();
    if (!deck.length) await pick();
}

// Camera clocks

const HOUR = 60 * 60 * 1000;

/** Recorded times have no time zone, so they are handled as UTC to avoid shifting them. */
function describeTime(recordedAt, hours) {
    return new Date(Date.parse(`${recordedAt}Z`) + hours * HOUR).toLocaleString('en-US', {
        timeZone: 'UTC', month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit',
    });
}

function createCamera(camera) {
    const card = $('cameraTemplate').content.firstElementChild.cloneNode(true);
    const [days, hours] = card.querySelectorAll('input');
    card.dataset.camera = camera.camera;
    card.querySelector('legend').textContent = `${camera.camera} · ${files(camera.total)}`;
    days.value = Math.trunc(camera.hours / 24);
    hours.value = camera.hours % 24;
    if (camera.kind === 'photo') {
        const image = card.querySelector('img');
        image.src = thumbnailUrl(camera.id);
        image.hidden = false;
        image.addEventListener('error', () => { image.hidden = true; });
    }
    const update = () => {
        const correction = readCorrection(card);
        const recorded = describeTime(camera.recorded_at, 0);
        card.querySelector('p').textContent = Number.isInteger(correction)
            ? `${camera.name} was recorded ${recorded}` + (correction ? ` and will count as ${describeTime(camera.recorded_at, correction)}.` : '.')
            : 'Enter whole numbers. Use a minus sign to subtract.';
    };
    card.addEventListener('input', update);
    update();
    return card;
}

function readCorrection(card) {
    const [days, hours] = [...card.querySelectorAll('input')].map(input =>
        input.validity.badInput ? NaN : Number(input.value));
    return days * 24 + hours;
}

async function openClocks() {
    const cameras = await call('get_cameras');
    $('clocksError').textContent = '';
    $('cameras').replaceChildren(...cameras.map(createCamera));
    $('clocksDialog').showModal();
}

async function saveClocks(event) {
    event.preventDefault();
    const corrections = Object.fromEntries(
        [...$('cameras').children].map(card => [card.dataset.camera, readCorrection(card)]));
    if (!Object.values(corrections).every(Number.isInteger)) {
        $('clocksError').textContent = 'Enter whole days and hours.';
        return;
    }
    try {
        await call('save_clock_corrections', corrections);
    } catch (error) {
        $('clocksError').textContent = error.message;
        return;
    }
    $('clocksDialog').close();
    deck = [];
    await loadCalendar();
    toast('Camera clocks saved.');
}

// Date

function fillSelect(select, options, value) {
    select.replaceChildren(...options.map(([optionValue, label]) => new Option(label, optionValue)));
    select.value = value;
}

const pad = value => String(value).padStart(2, '0');

function renderDate() {
    const days = Object.keys(calendar);
    for (const id of ['yearSelect', 'monthSelect', 'daySelect']) $(id).disabled = !day;
    $('previousDay').disabled = !days.some(value => value < day);
    $('nextDay').disabled = !days.some(value => value > day);
    $('dayTotal').textContent = day ? `${files(calendar[day] || 0)} on ${longDate(day)}` : '';
    if (!day) return;

    const [year, month] = day.split('-');
    const years = [...new Set([...days.map(value => value.slice(0, 4)), year])].sort();
    const daysInMonth = new Date(Number(year), Number(month), 0).getDate();
    fillSelect($('yearSelect'), years.map(value => [value, value]), year);
    fillSelect($('monthSelect'), MONTHS.map((name, index) => [pad(index + 1), name]), month);
    fillSelect($('daySelect'), Array.from({ length: daysInMonth }, (_, index) => {
        const count = calendar[`${year}-${month}-${pad(index + 1)}`];
        return [pad(index + 1), count ? `${index + 1} (${count})` : `${index + 1}`];
    }), day.slice(8));
}

async function goTo(newDay) {
    if (!newDay) return;
    day = newDay;
    localStorage.setItem('day', day);
    deck = [];
    renderDate();
    await pick();
}

function dateFromSelects() {
    const [year, month] = [$('yearSelect').value, $('monthSelect').value];
    const last = new Date(Number(year), Number(month), 0).getDate();
    return goTo(`${year}-${month}-${pad(Math.min(Number($('daySelect').value), last))}`);
}

const nextDay = () => Object.keys(calendar).find(value => value > day);
const previousDay = () => Object.keys(calendar).findLast(value => value < day);

// Deck

/** Fill the deck with random files. Locked files keep their place. */
async function pick() {
    if (!day) return;
    const request = ++latestPick;
    const kind = $('kindSelect').value;
    const size = Number($('countSelect').value);
    const kept = deck.map((item, position) => ({ item, position }))
        .filter(({ item }) => item.locked && (kind === 'all' || item.kind === kind))
        .slice(0, size);
    const picked = await call('pick_media', day, kind, size - kept.length,
        kept.map(({ item }) => item.id), $('includePosted').checked);
    if (request !== latestPick) return;  // A newer date or reroll replaced this one.

    const result = picked.map(item => ({ ...item, locked: false }));
    for (const { item, position } of kept) result.splice(Math.min(position, result.length), 0, item);
    deck = result;
    renderDeck();
}

function deckMessage() {
    if (!state.configured) return 'Choose your folders to begin.';
    if (!state.sourceConnected) return 'Reconnect the source folder to choose photos.';
    if (!Object.keys(calendar).length) {
        return $('scanStatus').textContent.startsWith('Scanning')
            ? 'Looking for your photos. The first scan can take a while on a large or external drive.'
            : 'No photos or videos were found in the source folder.';
    }
    if (calendar[day] && !$('includePosted').checked && $('kindSelect').value === 'all') {
        return 'Everything from this day has been posted. Turn on “Include posted” to use it again.';
    }
    return 'No matching files on this day.';
}

function renderDeck(focusPosition = null) {
    const grid = $('grid');
    grid.replaceChildren(...deck.map(createTile));
    $('gridMessage').hidden = deck.length > 0;
    $('gridMessage').textContent = deck.length ? '' : deckMessage();
    $('gridHint').hidden = !deck.length;
    $('rerollButton').disabled = !deck.length;
    $('saveButton').disabled = !deck.length;
    $('saveButton').textContent = deck.length ? `Save ${files(deck.length)} to queue` : 'Save to queue';
    if (focusPosition !== null) grid.children[focusPosition]?.firstChild.focus();
}

function badge(type, text) {
    const element = document.createElement('span');
    element.className = `badge ${type}`;
    element.textContent = text;
    return element;
}

function createTile(item, position) {
    const tile = document.createElement('button');
    tile.type = 'button';
    tile.className = 'tile' + (item.locked ? ' locked' : '');
    tile.draggable = true;
    tile.title = item.name;
    tile.setAttribute('aria-pressed', item.locked);
    tile.setAttribute('aria-label', `${position + 1}. ${item.name}, ${item.kind}`);

    const preview = document.createElement(item.kind === 'video' ? 'video' : 'img');
    if (item.kind === 'video') {
        Object.assign(preview, { muted: true, loop: true, preload: 'metadata', src: mediaUrl(item.id) });
        const play = () => preview.play().catch(() => {});
        const stop = () => { preview.pause(); preview.currentTime = 0; };
        tile.addEventListener('mouseenter', play);
        tile.addEventListener('focus', play);
        tile.addEventListener('mouseleave', stop);
        tile.addEventListener('blur', stop);
    } else {
        Object.assign(preview, { alt: '', src: thumbnailUrl(item.id) });
    }
    preview.addEventListener('error', () => {
        const message = document.createElement('span');
        message.className = 'unavailable';
        message.textContent = `No preview: ${item.name}`;
        preview.replaceWith(message);
    });

    tile.append(preview, badge('position', position + 1));
    if (item.kind === 'video') tile.append(badge('kind', 'Video'));
    if (item.locked) tile.append(badge('lock', 'Locked'));

    tile.addEventListener('click', () => {
        item.locked = !item.locked;
        renderDeck(position);
    });
    tile.addEventListener('keydown', event => {
        const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
        if (!step || !event.altKey) return;
        event.preventDefault();
        move(position, position + step);
    });
    tile.addEventListener('dragstart', event => {
        dragFrom = position;
        event.dataTransfer.effectAllowed = 'move';
        tile.classList.add('dragging');
    });
    tile.addEventListener('dragend', () => { dragFrom = null; tile.classList.remove('dragging'); });
    tile.addEventListener('dragover', event => {
        if (dragFrom === null) return;
        event.preventDefault();
        tile.classList.add('drop-target');
    });
    tile.addEventListener('dragleave', () => tile.classList.remove('drop-target'));
    tile.addEventListener('drop', event => {
        event.preventDefault();
        if (dragFrom !== null) move(dragFrom, position);
    });

    const cell = document.createElement('li');
    cell.append(tile);
    return cell;
}

function move(from, to) {
    if (to < 0 || to >= deck.length) return;
    deck.splice(to, 0, deck.splice(from, 1)[0]);
    renderDeck(to);
}

async function saveBatch() {
    const button = $('saveButton');
    button.disabled = true;
    button.textContent = 'Copying files…';
    try {
        const batch = await call('create_batch', day, deck.map(item => item.id));
        batches.push(batch);
        renderQueue();
        toast(`${longDate(batch.day)} was added to the queue.`);
        const next = nextDay();
        if (next) await goTo(next);
    } finally {
        renderDeck();
    }
}

// Queue

async function loadBatches() {
    batches = state.configured && state.destinationConnected ? await call('get_batches') : [];
    renderQueue();
}

function renderQueue() {
    $('queue').replaceChildren(...batches.map(createBatch));
    $('queueMessage').hidden = batches.length > 0;
    $('queueTotal').textContent = batches.length ? `${batches.length} waiting` : '';
}

function createBatch(batch) {
    const card = $('batchTemplate').content.firstElementChild.cloneNode(true);
    const active = upload.running && upload.key === batch.key;
    card.dataset.key = batch.key;
    card.querySelector('h3').textContent = longDate(batch.day);
    card.querySelector('.batch-info').textContent = files(batch.count);
    card.title = batch.key;

    const caption = card.querySelector('textarea');
    caption.value = batch.caption;
    caption.disabled = active;
    caption.addEventListener('input', () => {
        batch.caption = caption.value;
        clearTimeout(captionTimers.get(batch.key));
        captionTimers.set(batch.key, setTimeout(handle(() => saveCaption(batch)), CAPTION_SAVE_DELAY));
    });
    caption.addEventListener('blur', handle(() => saveCaption(batch)));

    const buttons = Object.fromEntries(
        [...card.querySelectorAll('[data-action]')].map(button => [button.dataset.action, button]));
    buttons.upload.disabled = upload.running || !state.canPost;
    buttons.upload.title = !state.canPost ? 'Posting is off in demo mode' : '';
    buttons.posted.hidden = batch.status !== 'unconfirmed';
    buttons.posted.disabled = buttons.remove.disabled = active;
    buttons.upload.addEventListener('click', handle(() => postBatch(batch)));
    buttons.posted.addEventListener('click', handle(() => markPosted(batch)));
    buttons.open.addEventListener('click', handle(() => call('open_batch_folder', batch.key)));
    buttons.remove.addEventListener('click', handle(() => removeBatch(batch)));
    renderNotice(card, batch);
    return card;
}

function renderNotice(card, batch) {
    const notice = card.querySelector('.notice');
    const mine = upload.key === batch.key;
    let [type, text] = ['', ''];
    if (mine && upload.running) [type, text] = ['working', `${upload.message}…`];
    else if (mine && upload.result === 'failed') [type, text] = ['failed', upload.message];
    else if (batch.status === 'unconfirmed') {
        text = 'This may already be on Instagram. Check your profile before posting it again.';
    }
    notice.className = `notice ${type}`;
    notice.textContent = text;
    notice.hidden = !text;
}

async function saveCaption(batch) {
    if (!captionTimers.has(batch.key)) return;
    clearTimeout(captionTimers.get(batch.key));
    captionTimers.delete(batch.key);
    await call('save_caption', batch.key, batch.caption);
}

async function postBatch(batch) {
    const again = batch.status === 'unconfirmed';
    const confirmed = await confirmAction(
        again ? 'Post this batch again?' : 'Post to Instagram?',
        state.demo ? 'This is a demo, so nothing will really be posted.'
            : again ? 'This batch may already be on your profile. Posting again could create a duplicate.'
            : `${files(batch.count)} from ${longDate(batch.day)} will be shared on the account signed in to the app's Chrome window.`,
        again ? 'Post again' : 'Post');
    if (!confirmed) return;
    await saveCaption(batch);
    await call('start_upload', batch.key);
    await watchUpload();
}

async function watchUpload() {
    upload = await call('get_upload_status');
    if (!upload.key) return;
    renderQueue();
    while (upload.running) {
        await new Promise(resolve => setTimeout(resolve, 700));
        upload = await call('get_upload_status');
        const batch = batches.find(item => item.key === upload.key);
        const card = [...$('queue').children].find(item => item.dataset.key === upload.key);
        if (batch && card) renderNotice(card, batch);
    }
    if (upload.message) toast(upload.message);
    await loadBatches();
}

async function markPosted(batch) {
    if (!await confirmAction('Mark as posted?', 'Do this only if you can see the post on your profile. The batch will leave the queue.', 'Mark as posted')) return;
    await call('mark_posted', batch.key);
    await loadBatches();
}

async function removeBatch(batch) {
    if (!await confirmAction('Remove this batch?', `The ${files(batch.count)} copied for ${longDate(batch.day)} will go to the Recycle Bin or Trash. Your original files are not affected.`, 'Remove')) return;
    clearTimeout(captionTimers.get(batch.key));
    captionTimers.delete(batch.key);
    await call('remove_batch', batch.key);
    await loadBatches();
}

// Start

async function load() {
    state = await call('get_state');
    calendar = {};
    fillSelect($('countSelect'), Array.from({ length: state.maxBatchSize }, (_, index) => [index + 1, index + 1]),
        localStorage.getItem('count') || state.maxBatchSize);
    renderState();
    renderDate();
    renderDeck();
    if (!state.configured) {
        openFolders();
        return;
    }
    await loadBatches();
    watchScan();
    await watchUpload();
}

$('settingsButton').addEventListener('click', openFolders);
$('foldersCancel').addEventListener('click', () => $('foldersDialog').close());
$('foldersDialog').addEventListener('cancel', event => { if (!state.configured) event.preventDefault(); });
$('foldersDialog').addEventListener('close', () => { if (!state.configured) openFoldersIfNeeded(); });
$('foldersForm').addEventListener('submit', saveFolders);
document.querySelectorAll('[data-browse]').forEach(button => button.addEventListener('click', handle(browse)));
$('clocksButton').addEventListener('click', handle(openClocks));
$('clocksCancel').addEventListener('click', () => $('clocksDialog').close());
$('clocksForm').addEventListener('submit', handle(saveClocks));
$('rescanButton').addEventListener('click', handle(rescan));
$('reconnectButton').addEventListener('click', handle(reconnect));
$('previousDay').addEventListener('click', handle(() => goTo(previousDay())));
$('nextDay').addEventListener('click', handle(() => goTo(nextDay())));
for (const id of ['yearSelect', 'monthSelect', 'daySelect']) $(id).addEventListener('change', handle(dateFromSelects));
for (const id of ['kindSelect', 'includePosted']) $(id).addEventListener('change', handle(pick));
$('countSelect').addEventListener('change', handle(() => {
    localStorage.setItem('count', $('countSelect').value);
    return pick();
}));
$('rerollButton').addEventListener('click', handle(pick));
$('saveButton').addEventListener('click', handle(saveBatch));

/** Browsers can close a dialog on a repeated Escape; setup must stay open until it's done. */
async function openFoldersIfNeeded() {
    state = await call('get_state');
    if (!state.configured) openFolders();
}

handle(load)();
