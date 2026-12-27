/* The Calendar page: which days have photos, and which were already posted from. */

import { $, app, call, el, files, handle, on, pages, showPage, thumbnail } from './common.js';
import { setPeriod } from './create.js';
import { drawMonth } from './month.js';
import { label, startOf } from './periods.js';

let month = '';
let day = '';
let latest = 0;

function draw(focus = false) {
    drawMonth($('calendarMonth'), month, {
        posted: true,
        stateOf: value => (value === day ? 'selected' : ''),
        onMonth: handle(value => selectMonth(value)),
        onDay: handle(value => { day = value; draw(true); return showDay(); }),
    });
    if (focus) $('calendarMonth').querySelector('.selected')?.focus();
    $('wholeMonth').disabled = !Object.keys(app.calendar).some(value => value.startsWith(month));
}

function selectMonth(value) {
    month = value;
    day = Object.keys(app.calendar).findLast(item => item.startsWith(month)) || '';
    draw();
    return showDay();
}

async function showDay() {
    const request = ++latest;
    $('calendarDay').hidden = !day;
    if (!day) return;
    $('dayTitle').textContent = label({ kind: 'day', days: [day] });
    $('dayInfo').textContent = files(app.calendar[day]) + (app.postedDays.has(day) ? ', already posted from' : '');
    const samples = await call('pick_media', [day], 'all', 6, [], { include_posted: true, include_queued: true });
    if (request === latest) $('daySamples').replaceChildren(...samples.map(item => el('div', { className: 'tile' }, thumbnail(item, item.name))));
}

async function createFrom(period) {
    if (await showPage('create')) await setPeriod(period);
}

export function startCalendar() {
    on('createFromDay', 'click', () => createFrom({ kind: 'day', days: [day] }));
    on('wholeMonth', 'click', () => createFrom(startOf('month', `${month}-01`)));
}

pages.calendar = {
    async enter() {
        const days = Object.keys(app.calendar);
        $('calendarLayout').hidden = !days.length;
        $('calendarMessage').hidden = days.length > 0;
        if (!days.length) return;
        app.postedDays = new Set(await call('get_posted_days'));
        if (!month || !days.some(value => value.startsWith(month))) month = days.at(-1).slice(0, 7);
        if (app.calendar[day] && day.startsWith(month)) {
            draw();
            await showDay();
        } else await selectMonth(month);
    },
};
