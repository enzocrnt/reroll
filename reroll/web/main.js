/* Starts the interface, and keeps the photo library up to date. */

import { $, app, call, files, handle, isShowing, on, showPage } from './common.js';
import { startCalendar } from './calendar.js';
import { refreshPeriod, resetCreate, startCreate } from './create.js';
import { startPosted } from './posted.js';
import { loadBatches, startQueue, watchUpload } from './queue.js';
import { applyAnimations, applyTheme, openFolders, renderSettings, startSettings } from './settings.js';

let scanTimer = null;

function renderState() {
    const { state } = app;
    const missing = [];
    if (state.configured && !state.sourceConnected) missing.push('source');
    if (state.configured && !state.destinationConnected) missing.push('destination');
    $('folderWarning').hidden = missing.length === 0;
    $('folderWarningText').textContent =
        `Your ${missing.join(' and ')} ${missing.length > 1 ? "folders aren't" : "folder isn't"} available. Reconnect the drive, or choose another folder in Settings.`;
    $('demoTag').hidden = !state.demo;
}

async function reconnect() {
    app.state = await call('get_state');
    renderState();
    if (app.state.sourceConnected) await rescan();
    if (app.state.destinationConnected) await loadBatches();
}

async function rescan() {
    await call('start_scan');
    watchScan();
}

function showScan() {
    const { state, scan } = app;
    const total = Object.values(app.calendar).reduce((sum, count) => sum + count, 0);
    $('scanStatus').textContent = scan.running ? `Scanning… ${files(scan.checked)} checked`
        : !state.sourceConnected ? '' : scan.error || `${files(total)} ready`
            + (state.heicSupported ? '' : ' · HEIC photos are skipped until pillow-heif is installed');
    if (isShowing('settings')) renderSettings();
}

function watchScan() {
    clearTimeout(scanTimer);
    let checks = 0;
    const check = async () => {
        app.scan = await call('get_scan_status');
        const early = app.scan.running && !Object.keys(app.calendar).length && checks++ % 3 === 2;
        if (!app.scan.running || early) app.calendar = await call('get_calendar');
        showScan();
        if (!app.scan.running || early) await refreshPeriod();
        if (app.scan.running) scanTimer = setTimeout(handle(check), 500);
    };
    handle(check)();
}

/** Python looks for moved files by itself. Show them once it's done. */
async function followScan() {
    if (app.scan.running) return;
    const scan = await call('get_scan_status');
    if (app.scan.running || (!scan.running && scan.completed === app.scan.completed)) return;
    app.scan = scan;
    watchScan();
}

async function load() {
    app.state = await call('get_state');
    app.preferences = app.state.preferences;
    app.calendar = {};
    applyTheme();
    applyAnimations();
    renderState();
    resetCreate();
    document.documentElement.classList.remove('loading');
    if (!app.state.configured) {
        openFolders();
        return;
    }
    await loadBatches();
    watchScan();
    await watchUpload();
}

async function start() {
    startCreate();
    startQueue();
    startPosted();
    startCalendar();
    startSettings(load, rescan);
    document.addEventListener('file-missing', handle(followScan));
    on('reconnectButton', 'click', reconnect);
    for (const button of document.querySelectorAll('[data-go]')) {
        button.addEventListener('click', handle(() => showPage(button.dataset.go)));
    }
    await showPage('create');
    await load();
}

handle(start)().finally(() => document.documentElement.classList.remove('loading'));
