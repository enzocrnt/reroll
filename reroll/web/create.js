/* The Create page: choose a period, lock, reroll and reorder photos, and edit queued batches. */

import {
    $, app, batchItems, call, closeOnOutsideClick, confirmAction, el, fileUrl, files, fillSelect, handle, icon, isShowing, on, options, pages, remember,
    showPage, thumbnail, toast, SHORT_MONTHS,
} from './common.js';
import { animateGrid, animateLock, animateReorder, bumpCount, flyToQueue, loaded, nudgeLocks, rollDie, takeTiles } from './motion.js';
import { PERIODS, batchName, caption, daysIn, label, startOf, step, today } from './periods.js';
import { choosePeriod } from './picker.js';
import { createPreview, openViewer } from './preview.js';

let period = null;
let deck = [];            // [{ id, name, kind, takenAt, locked }]
let past = [];            // Earlier decks, for Undo.
let editing = null;       // { batch, original, before } while a queued batch is being changed.
let shape = 'portrait';
let latestPick = 0;
let dragFrom = null;
let anchor = '';          // The last single day, so switching back from a month returns to it.
let preview;
let popupTimer;

const total = days => days.reduce((sum, day) => sum + (app.calendar[day] || 0), 0);

// Period

/** Called after a scan, because the days with photos may have changed. */
export async function refreshPeriod() {
    const available = Object.keys(app.calendar);
    if (available.length && (!period || !daysIn(period, app.calendar).length) && !editing) {
        const saved = app.preferences.period;
        const usable = saved && PERIODS.some(([kind]) => kind === saved.kind) && daysIn(saved, app.calendar).length;
        period = usable ? saved : { kind: 'day', days: [available.at(-1)] };
        deck = [];
    }
    render();
    if (period && !deck.length && !editing) await pick({ type: 'travel' });
}

export async function setPeriod(newPeriod) {
    if (!newPeriod) return;
    const [before] = period?.days || [];
    const [after] = newPeriod.days;
    const direction = !before || !after || before === after ? 0 : after > before ? 1 : -1;
    period = newPeriod;
    if (period.kind === 'day') [anchor] = period.days;
    if (editing) {  // Only changes where the next reroll takes photos from.
        render();
        return;
    }
    deck = [];
    past = [];
    renderPeriod();  // The old photos stay until the new ones are ready.
    remember({ period }).catch(() => {});
    $('grid').inert = $('saveButton').disabled = true;
    const picking = pick({ type: 'travel', direction });
    const request = latestPick;
    try {
        await picking;
    } finally {
        $('grid').inert = false;
        if (request === latestPick && !deck.length) render();  // It failed, so don't leave the old photos.
    }
}

async function changeKind(kind) {
    if (kind === 'all') return setPeriod({ kind, days: [] });
    if (kind === 'anniversary') return setPeriod({ kind, days: [today()] });
    if (kind === 'range' || kind === 'days' || kind === period.kind) return setPeriod(await choosePeriod(kind, period));
    const days = daysIn(period, app.calendar);
    const day = days.includes(anchor) ? anchor : days.at(-1) || Object.keys(app.calendar).at(-1);
    return setPeriod(startOf(kind, day));
}

function renderPeriod() {
    const available = Object.keys(app.calendar).length > 0;
    const kinds = ['day', ...options().periods, period?.kind];
    const shown = PERIODS.filter(([kind]) => kinds.includes(kind));
    $('periods').replaceChildren(...shown.map(([kind, name]) => el('button', {
        type: 'button', className: 'segment', 'aria-pressed': kind === period?.kind, disabled: !available,
        onclick: handle(() => changeKind(kind)),
    }, name)));
    $('periods').hidden = shown.length < 2;
    $('periodLabel').textContent = period ? label(period, app.calendar) : 'No photos yet';
    const steps = period && !['days', 'all', 'anniversary'].includes(period.kind);
    $('previousPeriod').hidden = $('nextPeriod').hidden = !steps;
    $('previousPeriod').disabled = !steps || !step(period, -1, app.calendar);
    $('nextPeriod').disabled = !steps || !step(period, 1, app.calendar);
    $('periodButton').disabled = !available || ['all', 'anniversary'].includes(period?.kind);
}

// Deck

const snapshot = () => ({ deck: deck.map(item => ({ ...item })), count: $('countSelect').value });

function keepForUndo() {
    if (deck.length) past.push(snapshot());
    if (past.length > 30) past.shift();
}

/** Fill the deck with random files. Locked files keep their place. */
async function pick(how = { type: 'swap' }) {
    if (!period) return;
    const request = ++latestPick;
    const kind = $('kindSelect').value;
    const size = Number($('countSelect').value);
    const kept = deck.map((item, position) => ({ item, position }))
        .filter(({ item }) => item.locked && (editing || kind === 'all' || item.kind === kind))
        .slice(0, size);
    const { spread, oldest, includePosted } = options();
    const found = await call('pick_media', period.kind === 'all' ? null : daysIn(period, app.calendar), kind,
        size - kept.length, kept.map(({ item }) => item.id), {
            include_posted: includePosted, spread, editing: editing?.batch.key ?? null,
            avoid_ids: deck.filter(item => !item.locked).map(item => item.id),
        });
    document.dispatchEvent(new CustomEvent('file-missing'));
    await loaded(found.filter(item => item.kind === 'photo').map(item => fileUrl('thumbnail', item)));
    if (request !== latestPick) return;  // A newer date or reroll replaced this one.

    const picked = found.map(item => ({ ...item, locked: false }));
    if (oldest) picked.sort((one, other) => one.takenAt.localeCompare(other.takenAt));
    for (const { item, position } of kept) picked.splice(Math.min(position, picked.length), 0, item);
    if (oldest && !editing) picked.sort((one, other) => one.takenAt.localeCompare(other.takenAt));
    keepForUndo();
    deck = picked;
    render(null, how);
}

async function reroll() {
    const size = Number($('countSelect').value);
    if (deck.length >= size && deck.every(item => item.locked)) {
        nudgeLocks($('grid'));
        toast('Every photo is locked. Tap the ones you want to replace first.');
        return;
    }
    rollDie($('rerollButton'));
    await pick({ type: 'dice' });
}

function undo() {
    const last = past.pop();
    if (!last) return;
    latestPick++;
    deck = last.deck;
    $('countSelect').value = last.count;
    render(null, { type: 'dice' });
}

function move(from, to, dragged = false) {
    if (to < 0 || to >= deck.length || from === to) return;
    keepForUndo();
    deck.splice(to, 0, deck.splice(from, 1)[0]);
    if (dragged) animateReorder($('grid'), deck[to].id, () => render(to));
    else render(to);  // Keyboard moves are instant.
}

function emptyMessage() {
    if (!app.state.configured) return 'Choose your folders to begin.';
    if (!app.state.sourceConnected) return 'Reconnect the source folder to choose photos.';
    if (!Object.keys(app.calendar).length) {
        return app.scan.running
            ? 'Looking for your photos. The first scan can take a while on a large or external drive.'
            : 'No photos or videos were found in the source folder.';
    }
    if (period?.kind === 'anniversary' && !daysIn(period, app.calendar).length) return 'No photos from this date in past years.';
    if ($('kindSelect').value !== 'all') return 'No matching files here. Try “All media”.';
    return options().includePosted
        ? 'Everything here is already in your queue.'
        : 'Everything here is posted or in your queue. To use posted photos again, turn on “Include posted” in Options.';
}

function render(focusPosition = null, how = null) {
    renderPeriod();
    const grid = $('grid');
    const before = how ? takeTiles(grid) : [];
    grid.replaceChildren(...deck.map(createTile));
    renderDetails();
    if (how) animateGrid(grid, before, how);
    if (focusPosition !== null) grid.children[focusPosition]?.firstChild.focus();
}

/** Everything around the photos. */
function renderDetails() {
    $('gridMessage').hidden = deck.length > 0;
    $('gridMessage').textContent = deck.length ? '' : emptyMessage();
    $('gridFooter').hidden = !deck.length;

    const unlocked = deck.filter(item => !item.locked).length;
    const days = period ? daysIn(period, app.calendar) : [];
    $('gridHint').textContent = !editing ? 'Tap to lock. Drag to reorder, or press Alt + arrow keys.'
        : unlocked ? `${unlocked} unlocked. Reroll will replace ${unlocked === 1 ? 'it' : 'them'}.`
        : 'All photos are locked. Tap the ones you want to replace.';
    const available = files(total(days)) + (days.length > 1 ? ` from ${days.length.toLocaleString()} days` : '');
    const short = $('kindSelect').value === 'all' && deck.length < Math.min(Number($('countSelect').value), total(days));
    $('periodTotal').textContent = short && !editing ? `Only ${deck.length} of ${available} left. The rest are posted or in your queue.` : available;

    $('undoButton').disabled = !past.length;
    $('rerollButton').disabled = !period || !Object.keys(app.calendar).length;
    $('rerollButton').classList.toggle('primary', !editing);
    $('saveButton').classList.toggle('primary', Boolean(editing));
    $('saveButton').disabled = !deck.length;
    $('saveButton').textContent = editing ? 'Save changes' : deck.length ? `Save ${deck.length} to queue` : 'Save to queue';
    $('cancelEdit').hidden = !editing;
    $('editBanner').hidden = !editing;
    if (editing) $('editTitle').textContent = `Editing “${batchName(editing.batch)}” from your queue`;
    renderPreview();
    fitGrid();
}

function renderPreview() {
    const visible = options().preview;
    $('createPreview').hidden = !visible;
    $('createLayout').classList.toggle('single', !visible);
    if (visible) preview.show(deck, editing ? editing.batch.caption : period ? caption(period, app.calendar) : '', shape);
}

const badge = (type, ...content) => el('span', { className: `badge ${type}` }, ...content);

function shortDate(takenAt) {
    const [year, month, day] = takenAt.slice(0, 10).split('-').map(Number);
    return `${SHORT_MONTHS[month - 1]} ${day}` + (['all', 'anniversary'].includes(period?.kind) ? `, ${year}` : '');
}

/** In large windows, choose the columns and tile size that fill the card with this many photos. */
function fitGrid() {
    const grid = $('grid');
    const { clientWidth: width, clientHeight: height } = grid;
    if (!deck.length || !width || !height) return;
    const gap = parseFloat(getComputedStyle(grid).columnGap);
    let best = { area: 0 };
    for (let columns = 1; columns <= deck.length; columns++) {
        const rows = Math.ceil(deck.length / columns);
        const across = (width - gap * (columns - 1)) / columns;
        const down = (height - gap * (rows - 1)) / rows;
        const tileWidth = Math.floor(Math.min(across, down * 1.3));  // Close to square, so little is cropped.
        const tileHeight = Math.floor(Math.min(down, across * 1.3));
        if (tileWidth * tileHeight > best.area) best = { area: tileWidth * tileHeight, columns, tileWidth, tileHeight };
    }
    grid.style.setProperty('--columns', best.columns);
    grid.style.setProperty('--tile-width', `${best.tileWidth}px`);
    grid.style.setProperty('--tile-height', `${best.tileHeight}px`);
}
new ResizeObserver(fitGrid).observe($('grid'));

function createTile(item, position) {
    const media = thumbnail(item);
    const date = item.takenAt && options().dates ? shortDate(item.takenAt) : '';
    // The words shown on the tile come first, so speech control can find it by them.
    const shown = [position + 1, date, item.locked && 'Locked'].filter(Boolean).join(' ');
    const tile = el('button', {
        'data-id': item.id, type: 'button', className: 'tile' + (item.locked ? ' locked' : ''), draggable: true, title: item.name,
        'aria-pressed': item.locked, 'aria-label': `${shown}, ${item.name}, ${item.kind}. Lock`,
    }, media, badge('position', String(position + 1)), ' ');
    if (date) tile.append(badge('date', date), ' ');
    if (item.kind === 'video') {
        tile.append(badge('kind', icon('play')));
        const play = () => media.play().catch(() => {});
        const stop = () => { media.pause(); media.currentTime = 0; };
        tile.addEventListener('mouseenter', play);
        tile.addEventListener('mouseleave', stop);
        tile.addEventListener('focus', play);
        tile.addEventListener('blur', stop);
    }
    if (item.locked) tile.append(badge('lock', icon('lock'), 'Locked'));

    tile.addEventListener('click', () => {
        item.locked = !item.locked;
        // Only this tile is redrawn, so the others finish moving.
        const fresh = createTile(item, position);
        tile.closest('li').replaceWith(fresh);
        renderDetails();
        fresh.firstChild.focus();
        if (item.locked) animateLock(fresh.firstChild);
    });
    tile.addEventListener('keydown', event => {
        const direction = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
        if (!direction || !event.altKey) return;
        event.preventDefault();
        move(position, position + direction);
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
        if (dragFrom !== null) move(dragFrom, position, true);
    });
    const enlarge = el('button', { type: 'button', className: 'enlarge-tile', 'aria-label': `View photo ${position + 1} large`,
        title: 'View large', onclick: () => openViewer(deck, position, move) }, icon('expand'));
    return el('li', {}, tile, enlarge);
}

// Saving

async function save() {
    const button = $('saveButton');
    const ids = deck.map(item => item.id);
    button.disabled = true;
    button.textContent = 'Copying files…';
    try {
        if (editing) {
            const { batch } = editing;
            await call('update_batch', batch.key, ids, batch.period, shape);
            stopEditing();
            await showPage('queue', batch.key);
            toast('Batch updated. Your caption was kept.');
            return;
        }
        const batch = await call('create_batch', ids, caption(period, app.calendar), period, shape);
        flyToQueue($('grid')).then(() => {
            document.dispatchEvent(new CustomEvent('batches-changed'));
            setTimeout(bumpCount, 30);  // After the new count is shown.
        });
        showSaved(batch);
        const next = period.kind === 'day' && step(period, 1, app.calendar);
        await setPeriod(next || period);
    } finally {
        renderDetails();
    }
}

function showSaved(batch) {
    $('savedTitle').textContent = `${files(batch.count)} saved to your queue`;
    $('savedPopup').hidden = false;
    $('viewQueue').onclick = handle(async () => {
        hideSaved();
        await showPage('queue', batch.key, true);
    });
    waitThenHide();
}

function hideSaved() {
    clearTimeout(popupTimer);
    $('savedPopup').hidden = true;
}

function waitThenHide() {
    clearTimeout(popupTimer);
    popupTimer = setTimeout(() => {
        const popup = $('savedPopup');
        if (popup.matches(':hover') || popup.contains(document.activeElement)) waitThenHide();
        else hideSaved();
    }, 10000);
}

// Editing a queued batch

const signature = () => JSON.stringify([deck.map(item => item.id), shape]);

export async function editBatch(batch) {
    const contents = await call('get_batch_contents', batch.key);
    const copies = Object.fromEntries(batchItems(batch).map(item => [`copy:${item.stored}`, item]));
    const before = { period, deck, past, shape, count: $('countSelect').value, kind: $('kindSelect').value };
    if (!await showPage('create')) return;
    latestPick++;
    hideSaved();
    deck = contents.map(item => ({ ...copies[item.id], ...item, locked: true }));
    past = [];
    period = batch.period || { kind: 'day', days: [batch.day] };
    shape = batch.shape;
    $('countSelect').value = deck.length;
    $('kindSelect').value = 'all';
    editing = { batch, before, original: signature() };
    render();
    $('editTitle').focus({ preventScroll: true });
}

function stopEditing() {
    ({ period, deck, past, shape } = editing.before);
    $('countSelect').value = editing.before.count;
    $('kindSelect').value = editing.before.kind;
    editing = null;
    latestPick++;
    render();
}

async function canStopEditing() {
    if (!editing || signature() === editing.original) return true;
    return confirmAction('Discard your changes?', 'The batch in your queue will stay as it was.', 'Discard changes');
}

async function cancelEdit() {
    const { key } = editing.batch;
    if (await showPage('queue', key)) toast('No changes were made to the batch.');
}

// Options

export function openOptions() {
    const current = options();
    for (const input of $('optionsForm').querySelectorAll('input')) {
        input.checked = input.name === 'periods' ? current.periods.includes(input.value) : current[input.name];
    }
    $('optionsDialog').showModal();
}

async function confirmOptions(event) {
    event.preventDefault();
    const before = options();
    const inputs = [...$('optionsForm').querySelectorAll('input')];
    const chosen = Object.fromEntries(inputs.filter(input => input.name !== 'periods').map(input => [input.name, input.checked]));
    chosen.periods = inputs.filter(input => input.name === 'periods' && input.checked).map(input => input.value);
    $('optionsDialog').close();
    await remember({ options: chosen });
    const changed = ['spread', 'oldest', 'includePosted'].some(name => chosen[name] !== before[name]);
    if (period && !editing && !['day', ...chosen.periods].includes(period.kind)) await changeKind('day');
    else if (changed && !editing) await pick();
    else render();
}

// Start

export function startCreate() {
    preview = createPreview($('createPreview'), chosen => {
        shape = chosen;
        renderPreview();
        if (!editing) remember({ shape }).catch(() => {});
    });
    on('previousPeriod', 'click', () => setPeriod(step(period, -1, app.calendar)));
    on('nextPeriod', 'click', () => setPeriod(step(period, 1, app.calendar)));
    on('periodButton', 'click', async () => setPeriod(await choosePeriod(period.kind, period)));
    on('kindSelect', 'change', () => (editing ? render() : pick()));
    on('countSelect', 'change', () => {
        if (!editing) remember({ count: Number($('countSelect').value) }).catch(() => {});
        return pick();
    });
    on('rerollButton', 'click', reroll);
    on('undoButton', 'click', undo);
    on('saveButton', 'click', save);
    on('cancelEdit', 'click', cancelEdit);
    on('keepCreating', 'click', hideSaved);
    on('closeSaved', 'click', hideSaved);
    on('optionsButton', 'click', openOptions);
    on('optionsCancel', 'click', () => $('optionsDialog').close());
    on('optionsForm', 'submit', confirmOptions);
    closeOnOutsideClick($('optionsDialog'));
}

export function resetCreate() {
    ({ shape = 'portrait' } = app.preferences);
    period = null;
    deck = [];
    past = [];
    fillSelect($('countSelect'), Array.from({ length: app.state.maxBatchSize }, (_, index) => [index + 1, files(index + 1)]),
        app.preferences.count || app.state.maxBatchSize);
    render();
}

pages.create = {
    async enter() {
        if (!editing && period && isShowing('create')) render();
    },
    async leave(next) {
        if (next === 'create') return editing ? false : true;
        if (!await canStopEditing()) return false;
        if (editing) stopEditing();
        preview.pause();
        return true;
    },
};
