/* The Settings page: folders, theme, camera clocks, activity log and About. */

import { $, app, call, closeOnOutsideClick, el, fileUrl, files, handle, on, pages, remember, toast } from './common.js';
import { openOptions } from './create.js';
import { changeTheme } from './motion.js';

let reload;             // Starts the app again after the folders or clocks change.

// Theme

const systemLight = matchMedia('(prefers-color-scheme: light)');

export function applyTheme() {
    const theme = app.preferences.theme || 'system';
    const light = theme === 'light' || (theme === 'system' && systemLight.matches);
    document.documentElement.dataset.theme = light ? 'light' : 'dark';
    for (const button of document.querySelectorAll('[data-theme-choice]')) {
        button.setAttribute('aria-pressed', button.dataset.themeChoice === theme);
    }
}

export function applyAnimations() {
    const chosen = app.preferences.animations === false ? 'off' : 'on';
    document.documentElement.dataset.motion = chosen;
    for (const button of document.querySelectorAll('[data-animations]')) {
        button.setAttribute('aria-pressed', button.dataset.animations === chosen);
    }
}

// Page

export function renderSettings() {
    const { state, scan } = app;
    $('sourceText').textContent = state.demo ? 'Generated sample photos.' : `${state.source || 'Not chosen'}. Reroll only reads these files.`;
    $('destinationText').textContent = state.demo ? 'A temporary folder.' : `${state.destination || 'Not chosen'}. Copies for posting go here.`;
    for (const button of document.querySelectorAll('[data-change-folders]')) button.hidden = state.demo;
    $('rescanButton').disabled = !state.configured || !state.sourceConnected || scan.running;
    $('libraryText').textContent = $('scanStatus').textContent + (scan.finishedAt && !scan.running
        ? `. Last checked ${new Date(scan.finishedAt).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}.` : '');
    if (document.activeElement !== $('usernameInput')) $('usernameInput').value = app.preferences.username || '';
    $('versionText').textContent = `Version ${state.version}, free and open source.`;
}

let usernameTimer = null;

/** Keep only what Instagram allows in a username, and save shortly after typing stops. */
function changeUsername() {
    const input = $('usernameInput');
    const username = input.value.replace(/[^A-Za-z0-9._]/g, '').slice(0, 30);
    if (input.value !== username) input.value = username;
    app.preferences.username = username;
    clearTimeout(usernameTimer);
    usernameTimer = setTimeout(handle(() => remember({ username })), 400);
}

async function openActivity() {
    const lines = await call('get_activity');
    $('activityLines').textContent = lines.join('\n') || 'Nothing has happened yet.';
    $('activityDialog').showModal();
}

// Folders

export function openFolders() {
    const firstRun = !app.state.configured;
    $('foldersTitle').textContent = firstRun ? 'Welcome to Reroll' : 'Folders';
    $('foldersIntro').textContent = firstRun ? 'Choose two folders to get started. You can change them later.' : '';
    $('foldersSave').textContent = firstRun ? 'Get started' : 'Save folders';
    $('foldersCancel').hidden = firstRun;
    $('foldersError').textContent = '';
    $('sourceInput').value = app.state.source;
    $('destinationInput').value = app.state.destination;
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
    } catch (error) {
        $('foldersError').textContent = error.message;
        return;
    } finally {
        $('foldersSave').disabled = false;
    }
    app.state.configured = true;
    $('foldersDialog').close();
    await reload();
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
        image.src = fileUrl('thumbnail', camera);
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
    $('cameras').replaceChildren(...(cameras.length ? cameras.map(createCamera)
        : [el('p', { className: 'muted' }, 'No cameras with their own clock were found in your photos.')]));
    $('clocksSave').hidden = !cameras.length;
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
    await reload();
    toast('Camera clocks saved.');
}

export function startSettings(reloadApp, rescan) {
    reload = reloadApp;
    systemLight.addEventListener('change', applyTheme);
    for (const button of document.querySelectorAll('[data-theme-choice]')) {
        button.addEventListener('click', handle(async () => {
            const saving = remember({ theme: button.dataset.themeChoice });
            changeTheme(applyTheme);
            await saving;
        }));
    }
    for (const button of document.querySelectorAll('[data-animations]')) {
        button.addEventListener('click', handle(async () => {
            const saving = remember({ animations: button.dataset.animations === 'on' });
            applyAnimations();
            await saving;
        }));
    }
    on('usernameInput', 'input', changeUsername);
    for (const button of document.querySelectorAll('[data-change-folders]')) button.addEventListener('click', openFolders);
    on('foldersCancel', 'click', () => $('foldersDialog').close());
    $('foldersDialog').addEventListener('cancel', event => { if (!app.state.configured) event.preventDefault(); });
    // Browsers can close a dialog on a repeated Escape; setup must stay open until it's done.
    $('foldersDialog').addEventListener('close', () => { if (!app.state.configured) openFolders(); });
    on('foldersForm', 'submit', saveFolders);
    for (const button of document.querySelectorAll('[data-browse]')) button.addEventListener('click', handle(browse));
    on('rescanButton', 'click', rescan);
    on('optionsFromSettings', 'click', openOptions);
    on('clocksButton', 'click', openClocks);
    on('clocksCancel', 'click', () => $('clocksDialog').close());
    on('clocksForm', 'submit', saveClocks);
    on('activityButton', 'click', openActivity);
    on('activityClose', 'click', () => $('activityDialog').close());
    closeOnOutsideClick($('activityDialog'));
}

pages.settings = { enter: renderSettings };
