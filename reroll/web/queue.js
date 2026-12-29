/* The Queue page: captions, posting, and changes to batches that are waiting. */

import {
    $, app, batchItems, call, confirmAction, el, files, handle, icon, isShowing, pages, shapeName, showPage, toast,
} from './common.js';
import { animateCards } from './motion.js';
import { openAdjust, startAdjust } from './adjust.js';
import { editBatch } from './create.js';
import { croppedThumbnail } from './crop.js';
import { batchName } from './periods.js';
import { createPreview } from './preview.js';

const CAPTION_LIMIT = 2200;
const CAPTION_SAVE_DELAY = 400;
const SHOWN = 5;             // Photos beside each batch's name.

let batches = [];
let openKey = '';
let upload = { running: false, key: '', message: '', result: '' };
let preview;
const captionTimers = new Map();
const typedAt = new Map();      // When each caption was last typed in, to spot words newer than a refresh.

const opened = () => batches.find(batch => batch.key === openKey);
const isUploading = batch => upload.running && upload.key === batch.key;

/** Refresh the queue. It is only redrawn when something changed, so it never interrupts typing. */
export async function loadBatches({ redraw = false } = {}) {
    await Promise.all([...captionTimers.keys()].map(saveCaption));  // Don't reload over words being saved.
    const { configured, destinationConnected } = app.state;
    const started = performance.now();
    const fresh = configured && destinationConnected ? await call('get_batches') : [];
    for (const batch of fresh) {  // Keep words typed while the list was loading.
        const current = batches.find(item => item.key === batch.key);
        if (current && typedAt.get(batch.key) >= started) batch.caption = current.caption;
    }
    if (!redraw && batches.length && JSON.stringify(fresh) === JSON.stringify(batches)) return;
    batches = fresh;
    $('queueCount').textContent = batches.length;
    $('queueCount').hidden = !batches.length;
    render();
}

function render(restart = true) {
    if (!opened()) openKey = batches[0]?.key || '';
    $('queueTotal').textContent = batches.length ? `${batches.length} waiting` : '';
    $('queueMessage').hidden = batches.length > 0;
    animateCards($('queueList'), () => $('queueList').replaceChildren(...batches.map(createCard)));
    showPreview(restart);
}

function showPreview(restart = false) {
    const batch = opened();
    $('queuePreview').hidden = !batch;
    $('queueLayout').classList.toggle('single', !batch);
    if (batch && isShowing('queue')) preview.show(batchItems(batch), batch.caption, batch.shape, { restart });
}

function createCard(batch) {
    const open = batch.key === openKey;
    const active = isUploading(batch);
    const header = el('button', {
        type: 'button', className: 'batch-header', 'aria-expanded': open,
        onclick: () => {
            openKey = batch.key;
            render();
            $('queueList').querySelector('[aria-expanded="true"]').focus();
        },
    }, el('span', { className: 'strip' }, ...batchItems(batch).slice(0, SHOWN).map(item => croppedThumbnail(item, 62 / 76))),
    el('span', {}, el('b', {}, batchName(batch)), el('span', { className: 'muted small' }, `${files(batch.count)}, ${shapeName(batch.shape)}`)));
    const card = el('article', { className: `batch ${open ? 'open' : ''}`, 'data-key': batch.key }, header, el('p', { className: 'notice', role: 'status' }));
    renderNotice(card, batch);
    if (!open) return card;

    const count = el('span', { className: 'muted small' });
    const showCount = (prefix = '') => {
        count.textContent = `${prefix}${batch.caption.length.toLocaleString()} of ${CAPTION_LIMIT.toLocaleString()} characters`;
    };
    const box = el('textarea', { id: 'caption', rows: 5, maxLength: CAPTION_LIMIT, value: batch.caption, disabled: active, placeholder: 'Write a caption' });
    box.addEventListener('input', () => {
        batch.caption = box.value;
        typedAt.set(batch.key, performance.now());
        preview.caption(batch.caption);
        showCount();
        clearTimeout(captionTimers.get(batch.key));
        captionTimers.set(batch.key, setTimeout(handle(async () => {
            await saveCaption(batch.key);
            showCount('Saved. ');
        }), CAPTION_SAVE_DELAY));
    });
    box.addEventListener('blur', handle(() => saveCaption(batch.key)));
    showCount();

    const unconfirmed = batch.status === 'unconfirmed';
    const button = (className, symbol, text, action, disabled = false, title = '') =>
        el('button', { type: 'button', className: `button ${className}`, disabled, title, onclick: handle(() => action(batch)) }, icon(symbol), text);
    const actions = el('div', { className: 'actions' },
        button('primary', 'send', 'Post to Instagram', postBatch, upload.running || !app.state.canPost, app.state.canPost ? '' : 'Posting is off in demo mode'),
        ...(unconfirmed ? [button('', 'check', 'Mark as posted', markPosted, active)] : []),
        button('', 'edit', 'Edit photos', editBatch, active || unconfirmed, unconfirmed ? "This may already be on Instagram, so it can't be edited" : ''),
        button('', 'crop', 'Crop and rotate', item => adjustPhotos(item, preview.position()), active || unconfirmed || !batch.media.some(item => item.kind === 'photo')),
        button('', 'folder', 'Open folder', item => call('open_batch_folder', item.key)),
        button('danger', 'trash', 'Remove', removeBatch, active));
    actions.querySelector('[href="#i-crop"]').closest('button').dataset.crop = '';
    card.append(el('div', { className: 'batch-body' },
        el('label', { htmlFor: 'caption' }, 'Caption'), box, count, actions));
    return card;
}

function renderNotice(card, batch) {
    const notice = card.querySelector('.notice');
    let [type, text] = ['', ''];
    if (isUploading(batch)) [type, text] = ['working', `${upload.message}…`];
    else if (upload.key === batch.key && upload.result === 'failed') [type, text] = ['failed', upload.message];
    else if (batch.status === 'unconfirmed') text = 'This may already be on Instagram. Check your profile before posting it again.';
    notice.className = `notice ${type}`;
    notice.textContent = text;
    notice.hidden = !text;
}

function adjustPhotos(batch, position) {
    if (isUploading(batch)) throw new Error('This batch is uploading.');
    if (batch.status === 'unconfirmed') throw new Error("This may already be on Instagram, so it can't be edited.");
    return openAdjust({
        key: batch.key, shape: batch.shape, items: batchItems(batch),
        onSave(item, adjust) {
            const current = batches.find(other => other.key === batch.key);
            const media = current?.media.find(other => other.name === item.stored);
            if (!media) return;
            media.adjust = adjust;
            render(false);
            if (document.activeElement === document.body) $('queueList').querySelector('[data-crop]')?.focus();  // Its button was redrawn.
        },
    }, position);
}

async function saveCaption(key) {
    if (!captionTimers.has(key)) return;
    clearTimeout(captionTimers.get(key));
    captionTimers.delete(key);
    const batch = batches.find(item => item.key === key);
    if (batch) await call('save_caption', key, batch.caption);
}

async function postBatch(batch) {
    const again = batch.status === 'unconfirmed';
    const confirmed = await confirmAction(
        again ? 'Post this batch again?' : 'Post to Instagram?',
        app.state.demo ? 'This is a demo, so nothing will really be posted.'
            : again ? 'This batch may already be on your profile. Posting again could create a duplicate.'
            : `${files(batch.count)} from “${batchName(batch)}” will be shared on the account signed in to the app's Chrome window.`,
        again ? 'Post again' : 'Post');
    if (!confirmed) return;
    await saveCaption(batch.key);
    await call('start_upload', batch.key);
    await watchUpload();
}

/** Follow a post from any page, until it finishes. */
export async function watchUpload() {
    upload = await call('get_upload_status');
    if (!upload.key) return;
    render();
    while (upload.running) {
        $('uploadBar').hidden = false;
        $('uploadText').textContent = `Posting to Instagram: ${upload.message}…`;
        await new Promise(resolve => setTimeout(resolve, 700));
        upload = await call('get_upload_status');
        const batch = batches.find(item => item.key === upload.key);
        const card = [...$('queueList').children].find(item => item.dataset.key === upload.key);
        if (batch && card) renderNotice(card, batch);
    }
    $('uploadBar').hidden = true;
    if (upload.message) toast(upload.message);
    await loadBatches({ redraw: true });
    app.postedDays = new Set(await call('get_posted_days'));
}

async function markPosted(batch) {
    if (!await confirmAction('Mark as posted?', 'Do this only if you can see the post on your profile. The batch will move to Posted.', 'Mark as posted')) return;
    await saveCaption(batch.key);
    await call('mark_posted', batch.key);
    await loadBatches();
    app.postedDays = new Set(await call('get_posted_days'));
}

async function removeBatch(batch) {
    if (!await confirmAction('Remove this batch?', `The ${files(batch.count)} copied for “${batchName(batch)}” will go to the Recycle Bin or Trash. Your original files are not affected.`, 'Remove')) return;
    clearTimeout(captionTimers.get(batch.key));
    captionTimers.delete(batch.key);
    await call('remove_batch', batch.key);
    await loadBatches();
}

export function startQueue() {
    preview = createPreview($('queuePreview'), handle(async shape => {
        const batch = opened();
        if (isUploading(batch)) throw new Error('This batch is uploading.');
        await call('save_shape', batch.key, shape);
        batch.shape = shape;
        render();
    }), handle(position => adjustPhotos(opened(), position)));
    startAdjust();
    document.addEventListener('batches-changed', handle(() => loadBatches()));
    $('uploadBar').addEventListener('click', handle(() => showPage('queue', upload.key)));
    $('queueCreate').addEventListener('click', handle(() => showPage('create')));
}

pages.queue = {
    async enter(key, highlight = false) {
        if (key) openKey = key;
        render();
        await loadBatches();
        const card = [...$('queueList').children].find(item => item.dataset.key === key);
        if (!card) return;
        card.scrollIntoView({ block: 'nearest' });
        card.querySelector('.batch-header').focus({ preventScroll: true });
        if (highlight) card.classList.add('new');
    },
    leave() { preview.pause(); },
};
